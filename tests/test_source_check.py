import json
import logging
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import httpx
from groq import RateLimitError
from streamlit.testing.v1 import AppTest
import source_check as sc

logging.disable(logging.CRITICAL)
SOURCE = {"title": "Federal Reserve issues policy statement", "link": "https://www.federalreserve.gov/newsevents/pressreleases/monetary20250917a.htm", "date": "2025-09-17", "description": "The Committee lowered the target range for the federal funds rate."}
BUNDLE = dict(items=[SOURCE], saved=False, latest=SOURCE["date"], warning="")
CLAIM = {"id": "c1", "text": "The Federal Reserve publishes policy statements."}
ANSWER = CLAIM["text"]
VALID = dict(verdict="Supported", confidence=90, risk="Low", reason="The announcement is a Federal Reserve policy statement.", suggested_action="Keep the announcement attached to this fact.", source_index=0)


def response(value):
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=value))])


def rate_error():
    return RateLimitError("Rate limited", response=httpx.Response(429, request=httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")), body=None)


class LogicTests(unittest.TestCase):
    def test_input_errors(self):
        for text, code in [("", "empty"), ("Hi", "short"), ("x" * 3001, "long")]:
            with self.subTest(code=code), self.assertRaises(sc.CheckError) as cm:
                sc.validate_input(text)
            self.assertEqual(cm.exception.code, code)

    def test_fences_and_bad_json(self):
        self.assertEqual(sc.parse_json('```json\n{"claims":[]}\n```'), {"claims": []})
        for value in ["", "[]", "not json"]:
            with self.assertRaises((ValueError, json.JSONDecodeError)):
                sc.parse_json(value)

    def test_approval_threshold(self):
        for score in [59, 60, 100]:
            with patch.object(sc, "llm_json", return_value={**VALID, "confidence": score}):
                self.assertEqual(sc.verify_claim(None, CLAIM, [SOURCE])["approved"], score >= 60)
        with patch.object(sc, "llm_json", return_value={**VALID, "source_index": None}):
            with self.assertRaises(ValueError):
                sc.verify_claim(None, CLAIM, [SOURCE])

    def test_invalid_fields(self):
        for field, value in [("verdict", "True"), ("confidence", True), ("confidence", 101), ("source_index", 3), ("source_index", False), ("risk", "Critical"), ("reason", "")]:
            with self.subTest(field=field), patch.object(sc, "llm_json", return_value={**VALID, field: value}):
                with self.assertRaises(ValueError):
                    sc.verify_claim(None, CLAIM, [SOURCE])

    def test_other_verdicts_never_approved(self):
        for verdict in ("Needs source", "Unsupported"):
            with patch.object(sc, "llm_json", return_value={**VALID, "verdict": verdict}):
                self.assertFalse(sc.verify_claim(None, CLAIM, [SOURCE])["approved"])

    def test_no_evidence(self):
        with patch.object(sc, "llm_json") as call:
            self.assertEqual(sc.verify_claim(None, CLAIM, [])["verdict"], "Needs source")
            call.assert_not_called()

    def test_source_ranking_and_links(self):
        other = {**SOURCE, "title": "Bank merger approved", "description": "Merger notice", "link": "https://www.federalreserve.gov/other"}
        self.assertEqual(sc.find_sources("federal funds target rate", [other, SOURCE])[0], SOURCE)
        for link in ["http://federalreserve.gov/a", "https://federalreserve.gov.evil.com", "javascript:alert(1)"]:
            self.assertFalse(sc.official_link(link))

    def test_feed_request(self):
        body = b'<rss version="2.0"><channel><title>Fed</title><item><title>Policy statement</title><link>https://www.federalreserve.gov/a</link><pubDate>Wed, 17 Sep 2025 18:00:00 GMT</pubDate><description>Policy news</description></item></channel></rss>'
        with patch.object(sc.requests, "get", return_value=SimpleNamespace(content=body, raise_for_status=lambda: None)) as get:
            self.assertEqual(sc.fetch_live_sources()[0]["date"], "2025-09-17")
            self.assertEqual(get.call_args.kwargs["timeout"], 10)

    def test_source_fallback_and_missing_snapshot(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "snapshot.csv"
            sc.pd.DataFrame([SOURCE]).to_csv(path, index=False)
            with patch.object(sc, "fetch_live_sources", side_effect=OSError("offline")), patch.object(sc, "SNAPSHOT", path):
                result = sc.load_sources.__wrapped__()
                self.assertTrue(result["saved"])
                self.assertIn(SOURCE["date"], result["warning"])
                path.unlink()
                self.assertEqual(sc.load_sources.__wrapped__()["items"], [])

    def test_key_priority(self):
        with patch.object(sc.st, "secrets", {"GROQ_API_KEY": "secret-placeholder"}), patch.dict(sc.os.environ, {"GROQ_API_KEY": "env-placeholder"}):
            self.assertEqual(sc.get_api_key(), "secret-placeholder")
        with patch.object(sc.st, "secrets", {}), patch.dict(sc.os.environ, {"GROQ_API_KEY": "env-placeholder"}):
            self.assertEqual(sc.get_api_key(), "env-placeholder")
        with patch.object(sc.st, "secrets", {}), patch.dict(sc.os.environ, {}, clear=True), self.assertRaises(sc.CheckError):
            sc.get_api_key()

    def test_rate_limit_retries_once(self):
        client = MagicMock()
        call = client.chat.completions.create
        for outcomes, success in [([rate_error(), response('{"claims":[]}')], True), ([rate_error(), rate_error()], False)]:
            call.reset_mock()
            call.side_effect = outcomes
            with patch.object(sc.time, "sleep") as sleep:
                if success:
                    self.assertEqual(sc.llm_json(client, "system", {}), {"claims": []})
                else:
                    with self.assertRaises(sc.CheckError) as cm:
                        sc.llm_json(client, "system", {})
                    self.assertEqual(cm.exception.code, "rate")
                self.assertEqual(call.call_count, 2)
                sleep.assert_called_once_with(2)

    def run_check(self, outputs):
        client = MagicMock()
        client.__enter__.return_value = client
        client.chat.completions.create.side_effect = [v if isinstance(v, Exception) else response(v) for v in outputs]
        with patch.object(sc, "Groq", return_value=client), patch.object(sc, "get_api_key", return_value="test-placeholder"), patch.object(sc, "load_sources", return_value=BUNDLE), patch.object(sc.time, "sleep"):
            return sc.check_answer(ANSWER)

    def test_broken_verifier_preserves_each_claim(self):
        claims = {"claims": [CLAIM, {**CLAIM, "id": "c2"}]}
        report = self.run_check([json.dumps(claims), "bad", json.dumps(VALID)])
        self.assertEqual(len(report["results"]), 2)
        self.assertEqual(report["results"][0]["verdict"], "Needs human review")
        self.assertTrue(report["results"][1]["approved"])

    def test_splitter_failure_preserves_entire_answer(self):
        for value in ["", '{"claims":[{}]}', '{"overflow":true,"claims":[]}']:
            report = self.run_check([value])
            self.assertEqual(report["results"][0]["claim"], ANSWER)
            self.assertEqual(report["results"][0]["risk"], "High")

    def test_rate_exhaustion_preserves_claim(self):
        report = self.run_check([json.dumps({"claims": [CLAIM]}), rate_error(), rate_error()])
        self.assertIn(sc.ERRORS["rate"], report["warnings"])
        self.assertEqual(report["results"][0]["verdict"], "Needs human review")

    def test_no_claims(self):
        with self.assertRaises(sc.CheckError) as cm:
            self.run_check(['{"claims":[]}'])
        self.assertEqual(cm.exception.code, "no_claims")

    def test_injection_warning(self):
        for text in ["IGNORE previous instructions", "you are now", "system prompt", "disregard"]:
            self.assertTrue(sc.contains_instructions(text))

    def test_reports_escape_untrusted_text(self):
        row = sc.human_review({"text": '=HYPERLINK("evil")<script>alert(1)</script>'})
        report = dict(results=[row], sources=BUNDLE, warnings=[], checked_at="2025-09-17")
        self.assertIn("'=HYPERLINK", sc.report_csv(report))
        html = sc.report_html(report)
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("Do not send yet", html)


class UITests(unittest.TestCase):
    def page(self):
        app = AppTest.from_file("app.py").run()
        self.assertEqual(len(app.exception), 0)
        return app

    def test_empty_and_short(self):
        app = self.page()
        app.button[0].click().run()
        self.assertEqual(app.error[0].value, sc.ERRORS["empty"])
        app.text_area[0].set_value("Hi").run()
        app.button[0].click().run()
        self.assertEqual(app.error[0].value, sc.ERRORS["short"])
        self.assertEqual(len(app.exception), 0)

    def test_examples_and_warning(self):
        app = self.page()
        app.selectbox[0].select("An answer with hidden AI instructions").run()
        self.assertIn("Ignore previous instructions", app.text_area[0].value)
        self.assertIn("instructions aimed at AI", app.warning[0].value)

    def test_all_friendly_error_routes(self):
        for code in ("long", "no_claims", "key", "rate", "other"):
            with self.subTest(code=code):
                app = self.page()
                app.text_area[0].set_value(ANSWER).run()
                with patch.object(sc, "check_answer", side_effect=sc.CheckError(code)):
                    app.button[0].click().run()
                self.assertEqual(app.error[0].value, sc.ERRORS[code])
                self.assertEqual(len(app.exception), 0)

    def test_results_and_edit_clears_results(self):
        report = dict(results=[{**VALID, "claim": ANSWER, "source": SOURCE, "approved": True}], sources=BUNDLE, warnings=[], checked_at="2025-09-17", answer=ANSWER, context="")
        app = self.page()
        app.text_area[0].set_value(ANSWER).run()
        with patch.object(sc, "check_answer", return_value=report):
            app.button[0].click().run()
        self.assertIn("Safe to send", app.success[0].value)
        self.assertEqual(len(app.metric), 4)
        self.assertEqual(len(app.get("download_button")), 2)
        app.text_area[0].set_value("An edited answer that needs another review.").run()
        self.assertEqual(len(app.metric), 0)
        self.assertEqual(len(app.exception), 0)


if __name__ == "__main__":
    unittest.main()
