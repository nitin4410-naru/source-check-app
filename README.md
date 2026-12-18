<img src="assets/firstread-logo.svg" alt="FirstRead logo" width="96">

# FirstRead

**Every claim, coded.** Website: [firstread-ten.vercel.app](https://firstread-ten.vercel.app) · Live app: [source-check-nitin.streamlit.app](https://source-check-nitin.streamlit.app)

FirstRead helps bank compliance officers review factual statements in a chatbot answer against official Federal Reserve announcements. Paste an answer, select **Check this answer**, review the individual facts, and download a CSV or readable HTML report. No technical knowledge is needed to use the app.

A fact is auto-approved only when the checker returns **Supported**, confidence is at least **60%**, and an official source is attached. Every other fact is marked **Send to a person**. An answer receives the green decision only when every extracted fact passes that rule.

## Run locally

Open `/Users/nitin/Documents/Playground/source-check-app` in VS Code using **File > Open Folder**. Use Python **3.11**. From the project terminal:

```sh
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .streamlit/secrets.toml.example .streamlit/secrets.toml
```

Edit `.streamlit/secrets.toml` and replace the placeholder with your Groq API key:

```toml
GROQ_API_KEY = "replace-with-your-groq-api-key"
```

Then run:

```sh
streamlit run app.py
```

Open the local address printed in the terminal. The app reads the key from Streamlit secrets first, then the `GROQ_API_KEY` environment variable. Never commit the real key. The secrets file is ignored by Git.

## Deploy on Streamlit Community Cloud

1. Push this project to `https://github.com/nitin4410-naru/source-check-app` on branch `main`.
2. In Streamlit Community Cloud, choose **Create app** and select that repository, `main`, and `app.py` as the entry point. Select Python **3.11** in advanced settings.
3. Add `GROQ_API_KEY` under **App settings > Secrets**, using the TOML format above (or add it in the deployment's advanced settings). Save and deploy.

No database or additional services need setup. Groq account access to `openai/gpt-oss-20b` is required. Community Cloud installs the exact direct dependency versions in `requirements.txt`.

## Sources and limitations

The app fetches [the Federal Reserve press release RSS feed](https://www.federalreserve.gov/feeds/press_all.xml) with a 10-second request timeout and caches the result for one hour. It matches claims against announcement **titles and summaries**, not full press release pages or all Federal Reserve publications. A missing match does not mean a fact is false. Historical announcements cannot establish today's interest rate.

If the feed fails, the app uses `data/fed_snapshot.csv` and displays the date of the newest saved announcement. If both are unavailable, the app still opens and routes extracted facts for review without auto-approval. Refresh the saved copy with:

```sh
python scripts/build_snapshot.py
```

The script only replaces the snapshot after a successful live fetch. The CSV contains real feed records with title, link, date, and description.

The claim splitter accepts up to eight factual claims. When extraction is malformed or reports more than eight facts, the entire answer is preserved as **Needs human review**; split it into smaller parts and retry. Invalid verifier output also becomes **Needs human review**, with High risk. A rate limit is retried once after a two-second backoff; verifier calls are separated by one second. SDK automatic retries are disabled so this retry policy is explicit.

The model is `openai/gpt-oss-20b` with temperature 0. This reduces variation but hosted model outputs are not guaranteed to be identical. Prompt injection phrases trigger a warning without stopping the check; system prompts treat all submitted content and evidence as data. This is a defense, not a guarantee against adversarial content or mistaken model judgments. **FirstRead flags facts for review. A person makes the final decision.**

Answers, optional customer context, and candidate evidence are sent to Groq. Use only text your bank permits you to share with that service. Answers and results are kept in the user's Streamlit session, not saved to project files or shared caches. Only public source records are cached. Exceptions are logged to the server console; the UI displays friendly errors. Keep server logs appropriately restricted.

Reports escape HTML and neutralize spreadsheet formula prefixes in CSV text. Source links must use HTTPS on the Federal Reserve domain. The report includes source dates and the per-fact routing decision.

## Verification

```sh
python -m compileall -q app.py source_check.py scripts tests
python -m unittest discover -s tests -v
```

Tests use mock LLM responses and Streamlit's AppTest to cover safe approval, malformed responses, rate-limit recovery and exhaustion, input errors, missing keys, source outages, prompt-injection warnings, report escaping, and stale-result clearing. A real model check additionally needs a valid Groq key.

This project lives in its own `source-check-app` folder. Its `.gitignore` excludes local secrets, the Python environment, and generated Python cache files.
