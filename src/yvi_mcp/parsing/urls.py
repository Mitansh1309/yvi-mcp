"""Parse YouTube references locally before looking up metadata (FR-8.1–FR-8.3)."""

# Owner: SS, Day 1

import re
from dataclasses import dataclass
from typing import Literal
from urllib.parse import parse_qs, unquote, urlsplit

from yvi_mcp.errors import ErrorCode, YviError
from yvi_mcp.models import CHANNEL_ID_RE, VIDEO_ID_RE

type RefKind = Literal["video", "channel"]
type RefForm = Literal["video_id", "channel_id", "handle", "username", "custom"]

_VIDEO_ID = re.compile(VIDEO_ID_RE)
_CHANNEL_ID = re.compile(CHANNEL_ID_RE)
_HANDLE = re.compile(r"@[A-Za-z0-9._-]{3,30}")
_CHANNEL_NAME = re.compile(r"[\w.-]+")
_URL_SCHEME = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*://")
_CONTROL_CHAR = re.compile(r"[\x00-\x1f\x7f]")
_YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"}
_HINT = "Paste a YouTube video or channel URL, @handle or ID"


@dataclass(frozen=True)
class ParsedRef:
    """A video ID or one of the supported channel identifiers."""

    kind: RefKind
    value: str
    form: RefForm


def parse_ref(ref: str, expect: RefKind | None = None) -> ParsedRef:
    """Recognize a YouTube URL, bare ID, or handle and enforce the expected kind."""
    if len(ref) > 500:
        raise YviError(ErrorCode.INVALID_INPUT, "ref must be at most 500 characters", hint=_HINT)

    ref = ref.strip()
    if not ref or _CONTROL_CHAR.search(ref):
        raise YviError(ErrorCode.INVALID_INPUT, "ref must be a valid YouTube reference", hint=_HINT)

    if _VIDEO_ID.fullmatch(ref):
        result = ParsedRef("video", ref, "video_id")
    elif _CHANNEL_ID.fullmatch(ref):
        result = ParsedRef("channel", ref, "channel_id")
    elif _HANDLE.fullmatch(ref):
        result = ParsedRef("channel", ref, "handle")
    else:
        result = _parse_url(ref)

    if result is None:
        raise YviError(ErrorCode.INVALID_INPUT, "ref must be a valid YouTube reference", hint=_HINT)
    if expect is not None and result.kind != expect:
        raise YviError(ErrorCode.INVALID_INPUT, f"ref must identify a YouTube {expect}", hint=_HINT)
    return result


def parse_video_ref(ref: str) -> ParsedRef:
    """Parse a reference that must identify a video."""
    return parse_ref(ref, expect="video")


def parse_channel_ref(ref: str) -> ParsedRef:
    """Parse a reference that must identify a channel."""
    return parse_ref(ref, expect="channel")


def _parse_url(ref: str) -> ParsedRef | None:
    try:
        url = urlsplit(ref if _URL_SCHEME.match(ref) else f"https://{ref}")
    except ValueError:
        return None

    if url.scheme not in {"http", "https"}:
        return None

    host = url.netloc.lower()
    path = url.path.removesuffix("/")
    if host == "youtu.be":
        return _video_ref(unquote(path.removeprefix("/")))
    if host not in _YOUTUBE_HOSTS:
        return None

    if path == "/watch":
        values = parse_qs(url.query, keep_blank_values=True).get("v", [])
        return _video_ref(values[0]) if len(values) == 1 else None

    route, separator, value = path.removeprefix("/").partition("/")
    if not separator:
        handle = unquote(route)
        return ParsedRef("channel", handle, "handle") if _HANDLE.fullmatch(handle) else None

    value = unquote(value)
    if route in {"shorts", "embed", "live"}:
        return _video_ref(value)
    if route == "channel" and _CHANNEL_ID.fullmatch(value):
        return ParsedRef("channel", value, "channel_id")
    if route in {"user", "c"} and _CHANNEL_NAME.fullmatch(value) and value not in {".", ".."}:
        return ParsedRef("channel", value, "username" if route == "user" else "custom")
    return None


def _video_ref(value: str) -> ParsedRef | None:
    if _VIDEO_ID.fullmatch(value):
        return ParsedRef("video", value, "video_id")
    return None
