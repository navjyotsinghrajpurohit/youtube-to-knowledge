import datetime
import json
import os

from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

import settings
from retry_utils import with_retry


class DocsError(Exception):
    pass


def utf16_length(text):
    return len(text.encode("utf-16-le")) // 2


def document_url(document_id):
    return f"https://docs.google.com/document/d/{document_id}/edit"


def service_account_email():
    try:
        with open(settings.GOOGLE_CREDENTIALS_FILE, encoding="utf-8") as f:
            return json.load(f).get("client_email")
    except Exception:
        return None


def service_account_credentials():
    from google.oauth2 import service_account

    if not os.path.exists(settings.GOOGLE_CREDENTIALS_FILE):
        raise DocsError(
            f"Service account key file '{settings.GOOGLE_CREDENTIALS_FILE}' was not found. "
            "Download the JSON key from Google Cloud and save it in the project folder."
        )
    return service_account.Credentials.from_service_account_file(
        settings.GOOGLE_CREDENTIALS_FILE, scopes=settings.DOCS_SCOPES
    )


def oauth_credentials():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow

    creds = None
    if os.path.exists(settings.OAUTH_TOKEN_FILE):
        creds = Credentials.from_authorized_user_file(settings.OAUTH_TOKEN_FILE, settings.DOCS_SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not os.path.exists(settings.OAUTH_CLIENT_FILE):
                raise DocsError(f"OAuth client file '{settings.OAUTH_CLIENT_FILE}' was not found.")
            flow = InstalledAppFlow.from_client_secrets_file(settings.OAUTH_CLIENT_FILE, settings.DOCS_SCOPES)
            creds = flow.run_local_server(port=0)
        with open(settings.OAUTH_TOKEN_FILE, "w", encoding="utf-8") as f:
            f.write(creds.to_json())
    return creds


def get_credentials():
    if settings.GOOGLE_AUTH == "oauth":
        return oauth_credentials()
    return service_account_credentials()


def build_paragraphs(title, source_url, takeaways, quiz, model_name, generated_on):
    paragraphs = [
        (f"Summary: {title}", "heading"),
        (f"Source: {source_url}", "normal"),
        (f"Generated: {generated_on}  |  Model: {model_name}", "normal"),
    ]
    paragraphs += [(point, "takeaway") for point in takeaways]
    paragraphs.append(("Quiz", "heading"))
    for number, q in enumerate(quiz.questions, 1):
        paragraphs.append((f"Q{number}. {q.question}", "quiz"))
        for letter, option in zip("ABCD", q.options):
            paragraphs.append((f"\t{letter}) {option}", "quiz"))
        paragraphs.append((f"\tCorrect answer: {q.correct_option}) {q.correct_text}. Rationale: {q.rationale}", "quiz"))
    return paragraphs


def build_requests(insert_at, paragraphs, spacer):
    lines = ([("", "normal")] if spacer else []) + list(paragraphs)
    spans, cursor = [], insert_at
    for text, kind in lines:
        length = utf16_length(text) + 1
        spans.append((cursor, cursor + length, kind))
        cursor += length

    requests = [
        {"insertText": {"location": {"index": insert_at}, "text": "".join(text + "\n" for text, _ in lines)}},
        {"updateParagraphStyle": {
            "range": {"startIndex": insert_at, "endIndex": cursor},
            "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
            "fields": "namedStyleType",
        }},
    ]
    for start, end, kind in spans:
        if kind == "heading":
            requests.append({"updateParagraphStyle": {
                "range": {"startIndex": start, "endIndex": end},
                "paragraphStyle": {"namedStyleType": "HEADING_1"},
                "fields": "namedStyleType",
            }})

    groups = []
    for wanted in ("takeaway", "quiz"):
        chosen = [(s, e) for s, e, kind in spans if kind == wanted]
        if chosen:
            groups.append((chosen[0][0], chosen[-1][1]))
    for start, end in sorted(groups, reverse=True):
        requests.append({"createParagraphBullets": {
            "range": {"startIndex": start, "endIndex": end},
            "bulletPreset": "BULLET_DISC_CIRCLE_SQUARE",
        }})
    return requests


def friendly_http_error(err):
    status = getattr(getattr(err, "resp", None), "status", None)
    try:
        details = (err.content or b"").decode("utf-8", errors="ignore").lower()
    except Exception:
        details = ""
    if "accessnotconfigured" in details or "has not been used" in details or "api is disabled" in details:
        return DocsError(
            "The Google Docs API is not switched on for your Google Cloud project. In Google Cloud Console go to "
            "APIs & Services, then Library, search for 'Google Docs API' and click Enable. Wait a minute, then run again."
        )
    if status in (403, 404):
        email = service_account_email() if settings.GOOGLE_AUTH != "oauth" else None
        hint = (f" Open the Google Doc, click Share, and add {email} as an Editor."
                if email else " Check the document ID and that your Google account can edit it.")
        return DocsError("Google cannot open that document." + hint)
    return DocsError(f"Google Docs returned an error: {err}")


def append_to_document(document_id, title, source_url, takeaways, quiz):
    try:
        service = build("docs", "v1", credentials=get_credentials(), cache_discovery=False)
        document = with_retry(lambda: service.documents().get(documentId=document_id).execute(), "read document")
        end_index = document["body"]["content"][-1]["endIndex"]
        paragraphs = build_paragraphs(
            title, source_url, takeaways, quiz, settings.MODEL_NAME,
            datetime.date.today().strftime("%d %b %Y"),
        )
        requests = build_requests(end_index - 1, paragraphs, spacer=end_index > 2)
        with_retry(
            lambda: service.documents().batchUpdate(documentId=document_id, body={"requests": requests}).execute(),
            "write to document",
        )
    except HttpError as err:
        raise friendly_http_error(err) from err
    return document_url(document_id)
