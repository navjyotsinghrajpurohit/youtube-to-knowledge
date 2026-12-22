import html
import json
import re
from urllib import parse, request

from youtube_transcript_api import YouTubeTranscriptApi
from youtube_transcript_api._errors import (
    AgeRestricted,
    IpBlocked,
    NoTranscriptFound,
    RequestBlocked,
    TranscriptsDisabled,
    VideoUnavailable,
)

import settings
from retry_utils import with_retry

VIDEO_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{11}$")
YOUTUBE_HOSTS = {
    "youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com",
    "youtube-nocookie.com", "www.youtube-nocookie.com",
}
SHORT_HOSTS = {"youtu.be", "www.youtu.be"}
PATH_PREFIXES = ("embed", "shorts", "live", "v", "e")


class IngestError(Exception):
    pass


def parse_video_id(url_or_id):
    value = (url_or_id or "").strip()
    if VIDEO_ID_PATTERN.match(value):
        return value
    if "://" not in value:
        value = "https://" + value
    parsed = parse.urlparse(value)
    host = (parsed.hostname or "").lower()
    candidate = None
    if host in SHORT_HOSTS:
        candidate = parsed.path.strip("/").split("/")[0]
    elif host in YOUTUBE_HOSTS:
        query = parse.parse_qs(parsed.query)
        if "v" in query:
            candidate = query["v"][0]
        else:
            parts = [p for p in parsed.path.split("/") if p]
            if len(parts) >= 2 and parts[0] in PATH_PREFIXES:
                candidate = parts[1]
    if candidate and VIDEO_ID_PATTERN.match(candidate):
        return candidate
    raise IngestError(f"Could not find a YouTube video ID in: {url_or_id}")


def _fetch_once(video_id):
    api = YouTubeTranscriptApi()
    try:
        return api.fetch(video_id, languages=settings.PREFERRED_LANGUAGES)
    except NoTranscriptFound:
        available = list(api.list(video_id))
        if not available:
            raise
        chosen = available[0]
        if chosen.is_translatable and not chosen.language_code.lower().startswith("en"):
            try:
                chosen = chosen.translate("en")
            except Exception:
                pass
        return chosen.fetch()


def fetch_transcript(video_id):
    try:
        fetched = with_retry(lambda: _fetch_once(video_id), "transcript download")
    except TranscriptsDisabled as err:
        raise IngestError("This video has subtitles turned off, so there is no transcript to read.") from err
    except NoTranscriptFound as err:
        raise IngestError("No transcript is available for this video.") from err
    except VideoUnavailable as err:
        raise IngestError("This video is unavailable (private, deleted or region-locked).") from err
    except AgeRestricted as err:
        raise IngestError("This video is age-restricted, so its transcript cannot be read without signing in.") from err
    except (RequestBlocked, IpBlocked) as err:
        raise IngestError("YouTube is blocking transcript requests from this network. Try again later or from another network.") from err
    return [snippet.text for snippet in fetched.snippets]


def clean_transcript(parts):
    text = " ".join(parts)
    text = html.unescape(text)
    text = re.sub(r"\[[^\]]{0,40}\]", " ", text)
    text = re.sub(r"\(\s*(?:music|applause|laughter)[^)]*\)", " ", text, flags=re.IGNORECASE)
    text = text.replace(">>", " ")
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def truncate_text(text, limit):
    if len(text) <= limit:
        return text
    cut = text[:limit]
    last_stop = max(cut.rfind(". "), cut.rfind("? "), cut.rfind("! "))
    return cut[: last_stop + 1] if last_stop > limit * 0.8 else cut


def fetch_title(video_id):
    fallback = f"YouTube video {video_id}"
    url = "https://www.youtube.com/oembed?" + parse.urlencode(
        {"url": f"https://www.youtube.com/watch?v={video_id}", "format": "json"}
    )
    try:
        with request.urlopen(url, timeout=10) as response:
            return json.loads(response.read().decode("utf-8")).get("title") or fallback
    except Exception:
        return fallback
