import sys

import settings
from docs_writer import DocsError, append_to_document
from ingest import IngestError, clean_transcript, fetch_title, fetch_transcript, parse_video_id, truncate_text
from llm_engine import generate_quiz, summarize
from retry_utils import BadModelOutput


def explain(err):
    text = str(err).lower()
    if any(k in text for k in ("api key not valid", "api_key_invalid", "unauthenticated", "401")):
        return "Gemini rejected the API key. Check GEMINI_API_KEY in your .env file."
    if any(k in text for k in ("429", "quota", "resource_exhausted")):
        return "The Gemini quota or rate limit was still hit after retrying. Wait a minute and run again."
    if "404" in text and "model" in text:
        return "The Gemini model name was not found. Set MODEL_NAME in your .env file to a current model."
    return f"Unexpected error: {err}"


def run(url):
    video_id = parse_video_id(url)
    source_url = f"https://www.youtube.com/watch?v={video_id}"
    print(f"[1/4] Video ID: {video_id}")
    title = fetch_title(video_id)
    print(f"      Title: {title}")

    print("[1/4] Fetching and cleaning the transcript...")
    transcript = clean_transcript(fetch_transcript(video_id))
    if len(transcript) < settings.MIN_TRANSCRIPT_CHARS:
        raise IngestError("The transcript is too short to summarize.")
    transcript = truncate_text(transcript, settings.MAX_TRANSCRIPT_CHARS)
    print(f"      {len(transcript.split()):,} words ready for the model")

    print(f"[2/4] Writing the summary with {settings.MODEL_NAME}...")
    takeaways = summarize(transcript)
    print(f"      {len(takeaways)} key takeaways")

    print("[3/4] Generating the 5-question quiz...")
    quiz = generate_quiz(transcript)
    print(f"      {len(quiz.questions)} questions")

    print("[4/4] Saving to Google Docs...")
    doc_url = append_to_document(settings.GOOGLE_DOC_ID, title, source_url, takeaways, quiz)
    print("\nDone. Updated document:")
    print(doc_url)
    return doc_url


def main():
    if not settings.GEMINI_API_KEY:
        sys.exit("Error: GEMINI_API_KEY not found. Add it to your .env file.")
    if not settings.GOOGLE_DOC_ID:
        sys.exit("Error: GOOGLE_DOC_ID not found. Add the ID of your Google Doc to your .env file.")

    url = sys.argv[1] if len(sys.argv) > 1 else input("Paste a YouTube URL: ").strip()
    try:
        run(url)
    except (IngestError, DocsError) as err:
        sys.exit(f"Error: {err}")
    except BadModelOutput as err:
        sys.exit(f"Error: the model kept returning unusable output ({err}). Try again.")
    except Exception as err:
        sys.exit(f"Error: {explain(err)}")


if __name__ == "__main__":
    main()
