"""Presentation only; all source checking and export logic lives in source_check."""
from html import escape
import logging
import streamlit as st
from source_check import (CheckError, ERRORS, EXAMPLES, VERDICTS, check_answer,
                          contains_instructions, report_csv, report_html)

logging.basicConfig(level=logging.INFO)
LOG = logging.getLogger(__name__)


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
        st.markdown("""**How to read these results**

- ✅ Supported: an official Fed announcement backs this fact.
- ⚠️ Needs source: we could not find this in the announcements we checked. It may still be true. Check it yourself before sending.
- ❌ Unsupported: an official announcement contradicts this fact.
- 🧑‍💼 Needs human review: the checker could not give a reliable answer.
- Confidence: how sure the checker is about its own verdict, not how likely the fact is to be true.
- Note: Source Check only sees the 20 most recent Federal Reserve announcements (titles and summaries), so older facts may show as Needs source even if they are true.
""")
    for column, verdict in zip(st.columns(4), VERDICTS):
        column.metric(verdict, sum(r["verdict"] == verdict for r in results))
    st.caption("Confidence describes the checker’s assessment, not a guarantee. Approval requires support, at least 60% confidence, and an attached official source.")
    for number, row in enumerate(results, 1):
        with st.container(border=True):
            st.caption(f"FACT {number:02d} · {'Auto-approved' if row['approved'] else 'Send to a person'}")
            st.markdown(f"<blockquote style='margin:0 0 1rem;white-space:pre-wrap'>“{escape(row['claim'])}”</blockquote>", unsafe_allow_html=True)
            label = {"Supported": "✅ Supported", "Needs source": "⚠️ Needs source", "Unsupported": "❌ Unsupported", "Needs human review": "🧑‍💼 Needs human review"}[row["verdict"]]
            renderer = st.success if row["verdict"] == "Supported" else st.error if row["verdict"] == "Unsupported" else st.warning
            renderer(label)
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
    left.download_button("Download report (CSV)", report_csv(report), "source-check-report.csv", "text/csv", use_container_width=True)
    right.download_button("Download report (HTML)", report_html(report), "source-check-report.html", "text/html", use_container_width=True)


def main():
    st.set_page_config(page_title="Source Check", page_icon="✓", layout="centered")
    st.caption("COMPLIANCE REVIEW / FEDERAL RESERVE")
    st.title("Source Check")
    st.write("Every fact in your chatbot's answer, checked against the Federal Reserve before your customer sees it.")
    with st.container(border=True):
        st.markdown("**How to use**\n\n1. Paste the chatbot’s answer, or choose an example.\n2. Select **Check this answer** to compare its facts with official announcements.\n3. Review the flagged facts and download a report before sending the answer.")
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
    st.caption("Source Check flags facts for review. A person makes the final decision.")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        LOG.exception("Unexpected page error")
        st.error(ERRORS["other"])
