# YouTube-to-Knowledge Pipeline

Paste a public YouTube link and this tool will:

1. Fetch the video transcript and clean it into one block of text
2. Ask Gemini for Key Takeaways (a bulleted summary)
3. Ask Gemini for exactly 5 multiple-choice questions as structured JSON (question, 4 options, correct answer, rationale)
4. Append the summary (Heading 1 and bullets) and the quiz (nested list) to a Google Doc
5. Print the link of the updated document

## Setup

```
python -m pip install -r requirements.txt
```

Copy `.env.example` to `.env` and fill in:

- `GEMINI_API_KEY`: from Google AI Studio
- `GOOGLE_DOC_ID`: the long ID in your Google Doc's URL (`docs.google.com/document/d/<ID>/edit`)

### Google Docs access (service account)

1. In Google Cloud Console, create a project and enable the **Google Docs API**.
2. Create a **service account**, then add a **JSON key** and save it as `service_account.json` in this folder.
3. Create a blank Google Doc and **share it with the service account's email** (the `client_email` in the JSON) as **Editor**.

To use OAuth2 instead, set `GOOGLE_AUTH=oauth` in `.env` and place your OAuth client file as `credentials.json`.

## Run

```
python main.py "https://www.youtube.com/watch?v=VIDEO_ID"
```

Any public video with captions works. Supported link styles include `watch?v=`, `youtu.be/`, `/shorts/`, `/embed/` and `/live/`.

## How it handles failures

Transcript downloads, Gemini calls and Google Docs calls retry up to 4 times with exponential backoff on rate limits (429), server errors (5xx) and connection drops. If the model returns a quiz that is not exactly 5 valid questions, it asks again.

## Files

| File | Job |
|---|---|
| `main.py` | Runs the pipeline and prints the document URL |
| `ingest.py` | URL parsing, transcript download and cleaning |
| `llm_engine.py` | Senior Educator prompt, summary, JSON quiz with Pydantic |
| `docs_writer.py` | Google authentication and Docs formatting |
| `retry_utils.py` | Retry with backoff |
| `settings.py` | Configuration from `.env` |

Never commit `.env`, `service_account.json`, `credentials.json` or `token.json`. They are listed in `.gitignore`.
