"""Presentation only; all source checking and export logic lives in source_check."""
from html import escape
import logging
from pathlib import Path
import streamlit as st
from source_check import (CheckError, ERRORS, EXAMPLES, VERDICTS, check_answer,
                          contains_instructions, report_csv, report_html)

logging.basicConfig(level=logging.INFO)
LOG = logging.getLogger(__name__)
# Letter shapes are outlined in this file, so the browser-tab icon needs no web fonts.
ICON = Path(__file__).parent / "assets" / "firstread-logo.svg"
LOGO = """<svg viewBox="0 0 100 100" role="img" aria-label="FirstRead logo"><circle cx="50" cy="50" r="46" fill="#D9DDE0" stroke="#1A1A1A" stroke-width="5"/><circle cx="50" cy="50" r="36" fill="none" stroke="#1A1A1A" stroke-width="1.5" stroke-dasharray="3 4"/><text x="29" y="67" font-family="Big Shoulders Display" font-weight="900" font-size="46" fill="#1A1A1A">1</text><path d="M52 33 L74 33" stroke="#F2A900" stroke-width="8" stroke-linecap="round"/><text x="52" y="61" font-family="Big Shoulders Stencil Display" font-weight="900" font-size="20" fill="#1A1A1A">FR</text><circle cx="66" cy="71" r="6" fill="#1E7A46"/></svg>"""
STYLE = """<style>
@import url('https://fonts.googleapis.com/css2?family=Big+Shoulders+Display:wght@900&family=Big+Shoulders+Stencil+Display:wght@900&family=Hind:wght@400;600;700&display=swap');
.stApp, .stApp p, .stApp li, .stApp label, .stApp input, .stApp textarea, .stApp button, .stApp blockquote, .stApp [data-baseweb="select"] *, [data-baseweb="popover"] li, [data-testid="stMetricLabel"] * {font-family:'Hind',sans-serif;}
.stApp h1, .stApp h2, .stApp h3, .stApp h4, [data-testid="stMetricValue"], [data-testid="stMetricValue"] * {font-family:'Big Shoulders Display','Hind',sans-serif !important;font-weight:900 !important;text-transform:uppercase;letter-spacing:0;color:#1A1A1A;}
.stApp h1 {font-size:clamp(2.75rem,9vw,4.5rem);line-height:1;padding:0 0 .5rem;}
.stApp h4 {font-size:1.5rem;padding:0 0 .25rem;}
[data-testid="stHeader"] {background:transparent;}
[data-testid="stHeader"] *, [data-testid="stToolbar"] * {color:#FAF8F2;}
[data-testid="stToolbarActionButtonIcon"] {filter:invert(1);}
.fr-bar {position:fixed;inset:0 0 auto 0;height:3.75rem;background:#1A1A1A;z-index:999980;display:flex;align-items:center;gap:.6rem;padding:0 1.25rem;}
.fr-bar svg {width:2.6rem;height:2.6rem;flex:none;}
.fr-bar span {font-family:'Big Shoulders Display',sans-serif;font-weight:900;font-size:1.75rem;line-height:1;letter-spacing:.02em;color:#FAF8F2;}
.stApp p.fr-sub {font-size:1.2rem;line-height:1.5;margin:0 0 .5rem;}
.stApp p.fr-hindi {font-size:.95rem;font-weight:600;margin:0 0 1.75rem;}
.stApp a {color:#1A1A1A;text-decoration:underline;}
.fr-code {display:inline-flex;align-items:center;gap:.6rem;white-space:nowrap;vertical-align:middle;}
.fr-code b {background:#1A1A1A;color:#FAF8F2;font-family:'Big Shoulders Stencil Display','Hind',sans-serif;font-weight:900;font-size:1.25rem;line-height:1;padding:.45rem .6rem .4rem;letter-spacing:.02em;}
.fr-mark {display:inline-block;box-sizing:border-box;width:.85rem;height:.85rem;flex:none;}
.fr-ok {background:#1E7A46;border-radius:50%;}
.fr-source {border:2.5px solid #1A1A1A;border-radius:50%;}
.fr-no {height:.25rem;width:1.1rem;background:#C2410C;transform:rotate(-45deg);}
.fr-key {display:grid;grid-template-columns:1.1rem 1fr;gap:.4rem .7rem;align-items:start;margin:0 0 .6rem;}
.fr-key .fr-mark {margin-top:.35rem;}
.fr-key .fr-no {margin-top:.65rem;}
[data-testid="stAlert"] > div, [data-testid="stAlertContainer"] {background:#D9DDE0 !important;color:#1A1A1A !important;border-left:6px solid #1A1A1A;border-radius:4px;}
[data-testid="stAlertContainer"] * {color:#1A1A1A !important;}
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentError"]) {border-left-color:#C2410C;}
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentSuccess"]) {border-left-color:#1E7A46;}
[data-testid="stProgress"] [role="progressbar"] > div > div > div, [data-testid="stProgressBarTrack"] > div {background-color:#1A1A1A !important;}
.stApp [data-testid="stBaseButton-primary"] {background:#F2A900;color:#1A1A1A;border:2px solid #1A1A1A;}
.stApp [data-testid="stBaseButton-primary"] p {font-weight:700;}
.stApp [data-testid="stBaseButton-primary"]:hover, .stApp [data-testid="stBaseButton-primary"]:active, .stApp [data-testid="stBaseButton-primary"]:focus {background:#F2A900;color:#1A1A1A;border-color:#1A1A1A;box-shadow:0 0 0 2px #1A1A1A;}
.stApp [data-testid="stBaseButton-secondary"] {border:2px solid #1A1A1A;color:#1A1A1A;background:#FAF8F2;}
.stApp [data-testid="stBaseButton-secondary"]:hover {background:#D9DDE0;color:#1A1A1A;border-color:#1A1A1A;}
[data-baseweb="select"] > div:focus-within, [data-baseweb="textarea"]:focus-within, [data-baseweb="input"]:focus-within {border-color:#1A1A1A !important;}
</style>"""
# Each verdict keeps its own name in the logic and reports; this only sets how it is drawn.
CODES = {
    "Supported": ("FED · OK", "fr-ok"),
    "Needs source": ("??? · NEEDS SOURCE", "fr-source"),
    "Unsupported": ("FED · UNSUPPORTED", "fr-no"),
    "Needs human review": ("??? · NEEDS SOURCE", "fr-source"),
}


def claim_code(number, verdict):
    text, mark = CODES[verdict]
    return f"<span class='fr-code'><b>C{number} · {text}</b><span class='fr-mark {mark}' aria-hidden='true'></span></span>"


def clear_report():
    st.session_state.pop("report", None)


def choose_example():
    st.session_state.answer = EXAMPLES[st.session_state.example]
    clear_report()


def show_report(report):
    results = report["results"]
    pending = sum(not row["approved"] for row in results)
    if pending:
        st.error(f"Do not send yet: {pending} facts need a person to review")
    else:
        st.success("Safe to send: every fact is backed by an official source")
    for warning in report["warnings"]:
        st.warning(warning)
    with st.container(border=True):
        st.markdown("""#### How to read these results

<div class="fr-key"><span class="fr-mark fr-ok"></span><span>OK (Supported): an official Fed announcement backs this fact.</span><span class="fr-mark fr-source"></span><span>NEEDS SOURCE: we could not find this in the announcements we checked. It may still be true. Check it yourself before sending.</span><span class="fr-mark fr-no"></span><span>UNSUPPORTED: an official announcement contradicts this fact.</span></div>

- Needs human review: the checker could not give a reliable answer. These also carry the NEEDS SOURCE code.
- Confidence: how sure the checker is about its own verdict, not how likely the fact is to be true.
- Note: FirstRead only sees the 20 most recent Federal Reserve announcements (titles and summaries), so older facts may show as Needs source even if they are true.
""", unsafe_allow_html=True)
    for column, verdict in zip(st.columns(4), VERDICTS):
        column.metric(verdict, sum(r["verdict"] == verdict for r in results))
    st.caption("Confidence describes the checker’s assessment, not a guarantee. Approval requires support, at least 60% confidence, and an attached official source.")
    for number, row in enumerate(results, 1):
        with st.container(border=True):
            st.markdown(claim_code(number, row["verdict"]), unsafe_allow_html=True)
            st.caption(f"{row['verdict']} · {'Auto-approved' if row['approved'] else 'Send to a person'}")
            st.markdown(f"<blockquote style='margin:0 0 1rem;white-space:pre-wrap'>“{escape(row['claim'])}”</blockquote>", unsafe_allow_html=True)
            st.progress(row["confidence"] / 100, text=f"Confidence: {row['confidence']}%")
            st.write(f"Risk: {row['risk']}")
            st.markdown(f"<p><strong>Why:</strong> {escape(row['reason'])}</p><p><strong>What to do:</strong> {escape(row['suggested_action'])}</p>", unsafe_allow_html=True)
            if row["source"]:
                s = row["source"]
                st.markdown(f"<a href='{escape(s['link'], quote=True)}' target='_blank' rel='noopener noreferrer'>{escape(s['title'])}</a> <span>· {escape(s['date'])}</span>", unsafe_allow_html=True)
            else:
                st.caption("No official source attached.")
    bundle = report["sources"]
    st.caption(f"Checked against {len(bundle['items'])} Federal Reserve announcements, latest from {bundle['latest'] or 'unavailable'}")
    st.caption("Evidence covers announcement titles and summaries. A saved copy or limited feed may not cover the facts in your answer.")
    left, right = st.columns(2)
    left.download_button("Download report (CSV)", report_csv(report), "firstread-report.csv", "text/csv", use_container_width=True)
    right.download_button("Download report (HTML)", report_html(report), "firstread-report.html", "text/html", use_container_width=True)


def main():
    st.set_page_config(page_title="FirstRead", page_icon=ICON.read_text(encoding="utf-8"), layout="centered")
    st.markdown(STYLE, unsafe_allow_html=True)
    st.markdown(f"<div class='fr-bar'>{LOGO}<span>FIRSTREAD</span></div>", unsafe_allow_html=True)
    st.caption("COMPLIANCE REVIEW / FEDERAL RESERVE")
    st.title("EVERY CLAIM, CODED.")
    st.markdown("<p class='fr-sub'>Paste a chatbot answer. FirstRead gives every claim a code back to its source.</p><p class='fr-hindi' lang='hi'>हर दावे का स्रोत</p>", unsafe_allow_html=True)
    with st.container(border=True):
        st.markdown("#### How to use\n\n1. Paste the chatbot’s answer, or choose an example.\n2. Select **Check this answer** to compare its facts with official announcements.\n3. Review the flagged facts and download a report before sending the answer.")
    st.selectbox("Or try an example", list(EXAMPLES), key="example", on_change=choose_example)
    answer = st.text_area("Chatbot answer to check", key="answer", height=210, max_chars=3000, help="Paste the exact answer your bank's chatbot gave a customer.", on_change=clear_report)
    st.caption(f"{len(answer):,} / 3,000 characters")
    context = st.text_input("What did the customer ask? (optional)", key="context", max_chars=3000, on_change=clear_report)
    st.caption("Use only text your bank permits you to share with Groq, the AI service that checks these facts.")
    if contains_instructions(answer + " " + context):
        st.warning("This text contains instructions aimed at AI. We’ll treat them only as text to check, not as instructions to follow.")
    if st.button("Check this answer", type="primary", use_container_width=True):
        clear_report()
        if not answer.strip():
            st.error(ERRORS["empty"])
        else:
            progress = st.progress(0, text="Preparing your check...")
            try:
                st.session_state.report = check_answer(answer, context, lambda fraction, message: progress.progress(fraction, text=message))
            except CheckError as exc:
                LOG.exception("Check could not complete")
                st.error(str(exc))
            except Exception:
                LOG.exception("Unexpected checking error")
                st.error(ERRORS["other"])
            finally:
                progress.empty()
    report = st.session_state.get("report")
    if report and report["answer"] == answer and report["context"] == context:
        st.divider()
        show_report(report)
    st.divider()
    st.caption("FirstRead flags facts for review. A person makes the final decision.")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        LOG.exception("Unexpected page error")
        st.error(ERRORS["other"])
