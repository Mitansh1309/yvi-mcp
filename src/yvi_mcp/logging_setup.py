"""JSON logging to stderr with secret redaction (IR-19, NFR-QUAL-7, NFR-SEC-1, NFR-SEC-5).

stdout belongs to the MCP protocol, so logs go to stderr and, if ``YVI_LOG_FILE`` is set, to that file.
Every line is one JSON object. ``RedactFilter`` masks access tokens, API keys, refresh tokens, bearer headers
and ``key=`` parameters wherever they appear.
"""

# Owner: MS, Day 3

from __future__ import annotations

import hashlib
import json
import logging
import re
import sys
from datetime import UTC, datetime

from yvi_mcp.config import Settings

LOGGER_NAME = "yvi_mcp"
FIELDS = (
    "tool",
    "call_id",
    "duration_ms",
    "cache_hit",
    "quota_units",
    "quota_search",
    "error_code",
)
REDACTED = "[REDACTED]"

_PATTERNS = [
    (re.compile(r"ya29\.[\w.-]+"), REDACTED),  # OAuth access token
    (re.compile(r"AIza[\w-]{35}"), REDACTED),  # Google API key
    (re.compile(r"1//[\w-]+"), REDACTED),  # OAuth refresh token
    (re.compile(r"Bearer\s+\S+", re.IGNORECASE), f"Bearer {REDACTED}"),
    (re.compile(r"key=[^&\s\"']+"), f"key={REDACTED}"),
]


def redact(text: str) -> str:
    for pattern, replacement in _PATTERNS:
        text = pattern.sub(replacement, text)
    return text


def hash_id(value: str) -> str:
    """Stable 12-character hash for the authorised user's channel id (NFR-SEC-5)."""
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:12]


_REDACTING = "_yvi_redacting"


def install_record_redaction() -> None:
    """Redact secrets in every log record as it is created, from any logger in the process (NFR-SEC-1).

    A filter on a logger does not see records from its child loggers (``httpcore.http11``,
    ``urllib3.connectionpool``), and the MCP SDK adds its stderr handler after start-up. Redacting at record
    creation covers every logger and every handler, including ones added later. Idempotent.
    """
    previous = logging.getLogRecordFactory()
    if getattr(previous, _REDACTING, False):
        return

    def factory(*args, **kwargs) -> logging.LogRecord:
        record = previous(*args, **kwargs)
        try:
            message = record.getMessage()
        except Exception:  # noqa: BLE001 - malformed args: logging reports those itself when it emits
            return record
        redacted = redact(message)
        if redacted != message:  # touch only records that held a secret
            record.msg = redacted
            record.args = None
        return record

    setattr(factory, _REDACTING, True)
    logging.setLogRecordFactory(factory)


class RedactFilter(logging.Filter):
    """Masks secrets in the message, its arguments and the structured fields."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = redact(record.getMessage())
        record.args = None
        for name in FIELDS + ("detail",):
            value = getattr(record, name, None)
            if isinstance(value, str):
                setattr(record, name, redact(value))
        return True


class StderrHandler(logging.StreamHandler):
    """Writes to whatever ``sys.stderr`` is at emit time (never stdout, IR-19)."""

    def __init__(self) -> None:
        super().__init__(sys.stderr)

    @property
    def stream(self):  # type: ignore[override]
        return sys.stderr

    @stream.setter
    def stream(self, value) -> None:  # StreamHandler.__init__ assigns it; ignore
        pass


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        data: dict = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "event": getattr(record, "event", None) or record.getMessage(),
        }
        for name in FIELDS:
            if hasattr(record, name):
                data[name] = getattr(record, name)
        message = record.getMessage()
        if message and message != data["event"]:
            data["message"] = message
        if record.exc_info:
            data["exception"] = redact(self.formatException(record.exc_info))
        return json.dumps(data, default=str, ensure_ascii=False)


def configure_logging(settings: Settings) -> logging.Logger:
    """Set up the ``yvi_mcp`` logger and redaction for every logger. Safe to call more than once."""
    install_record_redaction()
    logger = logging.getLogger(LOGGER_NAME)
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()
    handlers: list[logging.Handler] = [StderrHandler()]
    if settings.log_file:
        settings.log_file.parent.mkdir(parents=True, exist_ok=True)
        handlers.append(logging.FileHandler(settings.log_file, encoding="utf-8"))
    for handler in handlers:
        handler.addFilter(RedactFilter())
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)
    logger.setLevel(settings.log_level)
    logger.propagate = False
    return logger


def log_event(logger: logging.Logger, event: str, level: int = logging.INFO, **fields) -> None:
    """Log one structured event; ``fields`` become top-level JSON keys."""
    logger.log(level, event, extra={"event": event, **fields})
