import os

from dotenv import load_dotenv

load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
MODEL_NAME = os.getenv("MODEL_NAME", "gemini-3.5-flash-lite")

GOOGLE_DOC_ID = os.getenv("GOOGLE_DOC_ID")
GOOGLE_AUTH = os.getenv("GOOGLE_AUTH", "service_account").strip().lower()
GOOGLE_CREDENTIALS_FILE = os.getenv("GOOGLE_CREDENTIALS_FILE", "service_account.json")
OAUTH_CLIENT_FILE = os.getenv("OAUTH_CLIENT_FILE", "credentials.json")
OAUTH_TOKEN_FILE = os.getenv("OAUTH_TOKEN_FILE", "token.json")
DOCS_SCOPES = ["https://www.googleapis.com/auth/documents"]

PREFERRED_LANGUAGES = ["en", "en-US", "en-GB", "en-IN", "hi"]
MAX_TRANSCRIPT_CHARS = 400000
MIN_TRANSCRIPT_CHARS = 200
