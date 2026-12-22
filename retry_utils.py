import random
import time

TRANSIENT_STATUS = {429, 500, 502, 503, 504}
TRANSIENT_WORDS = (
    "429", "500", "502", "503", "504", "rate limit", "quota", "resource_exhausted",
    "unavailable", "timeout", "timed out", "connection", "temporarily", "overloaded",
    "reset by peer", "remote end closed", "try again",
)
PERMANENT_WORDS = ("api key not valid", "invalid api key", "permission_denied", "unauthenticated", "invalid_argument")
TRANSIENT_TYPES = (
    "ConnectionError", "Timeout", "ReadTimeout", "ConnectTimeout", "ConnectionResetError",
    "TimeoutError", "RemoteDisconnected", "ServerNotFoundError", "ChunkedEncodingError",
)


class BadModelOutput(Exception):
    pass


def is_transient(err):
    status = getattr(getattr(err, "resp", None), "status", None)
    if status is None:
        status = getattr(err, "code", None)
    if status is None:
        status = getattr(err, "status_code", None)
    if isinstance(status, int):
        return status in TRANSIENT_STATUS
    if type(err).__name__ in TRANSIENT_TYPES or isinstance(err, (ConnectionError, TimeoutError)):
        return True
    text = str(err).lower()
    if any(word in text for word in PERMANENT_WORDS):
        return False
    return any(word in text for word in TRANSIENT_WORDS)


def with_retry(func, label, attempts=4, base_delay=2.0):
    for attempt in range(1, attempts + 1):
        try:
            return func()
        except Exception as err:
            retryable = isinstance(err, BadModelOutput) or is_transient(err)
            if attempt == attempts or not retryable:
                raise
            delay = base_delay * (2 ** (attempt - 1)) + random.uniform(0, 1)
            reason = str(err).replace("\n", " ")[:90]
            print(f"  [retry] {label}: attempt {attempt}/{attempts} failed ({reason}). Waiting {delay:.1f}s...", flush=True)
            time.sleep(delay)
