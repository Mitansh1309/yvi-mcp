"""Parse a plain-language playlist request and merge it with structured inputs (FR-5.1, FR-5.2).

``parse_playlist_request("2 hours of linear algebra in Hindi, no video over 20 minutes")`` gives
topic ``"linear algebra"``, total 120 min, max 20 min per video, language ``"hi"``.
``merge_constraints`` then lets structured tool arguments win over parsed values and fills defaults.
"""

# Owner: SH, Day 2

import re
from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, Field

from yvi_mcp.errors import ErrorCode, YviError
from yvi_mcp.parsing.languages import LANGUAGE_NAMES, normalize_language, supported_languages

type Source = Literal["parsed", "structured", "default"]

_WORD_NUMBERS = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
}
_NUM = r"\d+(?:\.\d+)?|" + "|".join(_WORD_NUMBERS)
_HOUR = r"(?:hours?|hrs?|h)(?![a-z])"
_MIN = r"(?:minutes?|mins?|m)(?![a-z])"
# One duration expression: "half an hour", "2 hours", "1.5h", "1h30", "1 hour 30 minutes", "90 min".
_DURATION = (
    rf"(?<![\w.])(?:half\s+an?\s+hour"
    rf"|(?:{_NUM}|an?)\s*{_HOUR}(?:\s*(?:and\s+)?(?:{_NUM})\s*{_MIN}|\d{{1,2}}(?![\d.]))?"
    rf"|(?:{_NUM})\s*{_MIN})"
)
_DURATION_PARTS = re.compile(
    rf"(?:(?P<h>{_NUM}|an?)\s*{_HOUR}(?:\s*(?:and\s+)?(?P<m>{_NUM})\s*{_MIN}|(?P<m2>\d{{1,2}}))?"
    rf"|(?P<mo>{_NUM})\s*{_MIN})",
    re.IGNORECASE,
)

_LANG_NAMES = "|".join(sorted(LANGUAGE_NAMES, key=len, reverse=True))
_D = rf"(?P<d>{_DURATION})"

_MAX_PATTERNS = [
    rf"\bno\s+videos?\s+(?:over|longer\s+than|more\s+than|above|exceeding)\s+{_D}",
    rf"\beach\s+(?:video\s+)?(?:under|below|less\s+than|shorter\s+than|at\s+most)\s+{_D}",
    rf"\bmax(?:imum)?\s+{_D}\s+(?:per|each|a)\s+video\b",
    rf"\bvideos?\s+(?:shorter\s+than|under|less\s+than|below|no\s+longer\s+than)\s+{_D}(?:\s+each)?",
]
_MIN_PATTERNS = [
    rf"\bat\s+least\s+{_D}\s+(?:each|per\s+video)",
    rf"\b(?:each|videos?)\s+(?:at\s+least|longer\s+than|over)\s+{_D}",
    rf"\bmin(?:imum)?\s+{_D}\s+(?:per|each|a)\s+video\b",
]
_NO_SHORTS = r"\bno\s+shorts\b"
_AT_MOST = r"(?:at\s+most|up\s+to|max(?:imum)?|no\s+more\s+than)\s+"
_COUNT = rf"\b(?:{_AT_MOST})?(?P<n>\d+|{'|'.join(_WORD_NUMBERS)})\s+videos?\b"
_LANGUAGE_PATTERNS = [
    r"\blanguage\s*[:=]\s*(?P<l>[a-z]+(?:[-_][a-z]+)?)",
    rf"\bin\s+(?P<l>{_LANG_NAMES})\b",
    rf"\b(?P<l>{_LANG_NAMES})\s+(?:language\s+)?(?:videos?|content|only)\b",
    rf"\b(?P<l>{_LANG_NAMES})\s+language\b",
]
_FILLER_PATTERNS = [
    r"\b(?:build|make|create|generate|give)\s+(?:me\s+)?(?:a\s+)?(?:new\s+)?playlist\b",
    r"\bplease\b",
    r"\bplaylist\b",
]
_EDGE_WORDS = frozenset(
    {
        "a",
        "an",
        "the",
        "of",
        "on",
        "about",
        "for",
        "with",
        "and",
        "in",
        "me",
        "videos",
        "video",
        "total",
        "long",
    }
)
_PUNCTUATION = ",.;:!?"


@dataclass
class ParsedConstraints:
    """What the parser recognised in the request text.

    Constraint-like phrases it could not use (an unknown language, a second duration) go to ``unparsed``.
    """

    topic: str | None = None
    total_duration_minutes: float | None = None
    max_video_minutes: float | None = None
    min_video_minutes: float | None = None
    language: str | None = None
    max_videos: int | None = None
    unparsed: list[str] = field(default_factory=list)


class InterpretedConstraints(BaseModel):
    """Final constraints for the planner, with where each value came from (FR-5.2)."""

    topic: str
    total_duration_minutes: float
    max_video_minutes: float | None = None
    min_video_minutes: float | None = None
    language: str | None = None
    max_videos: int = 50
    tolerance_percent: float = 10
    allow_unknown_language: bool = False
    title: str | None = None
    sources: dict[str, Source] = Field(default_factory=dict)


_DEFAULTS: dict[str, object] = {
    "topic": None,
    "total_duration_minutes": None,
    "max_video_minutes": None,
    "min_video_minutes": None,
    "language": None,
    "max_videos": 50,
    "tolerance_percent": 10,
    "allow_unknown_language": False,
    "title": None,
}
_PARSED_FIELDS = (
    "topic",
    "total_duration_minutes",
    "max_video_minutes",
    "min_video_minutes",
    "language",
    "max_videos",
)


def _number(text: str) -> float:
    text = text.lower()
    if text in ("a", "an"):
        return 1.0
    if text in _WORD_NUMBERS:
        return float(_WORD_NUMBERS[text])
    return float(text)


def duration_to_minutes(text: str) -> float:
    """Convert one duration expression ("1h30", "two hours", "half an hour", "90 min") to minutes."""
    text = " ".join(text.lower().split())
    if re.fullmatch(r"half\s+an?\s+hour", text):
        return 30.0
    match = _DURATION_PARTS.fullmatch(text)
    if match is None:
        raise ValueError(f"not a duration: {text!r}")
    if match["mo"] is not None:
        return _number(match["mo"])
    minutes = _number(match["h"]) * 60
    extra = match["m"] or match["m2"]
    return minutes + (_number(extra) if extra else 0)


class _Scanner:
    """Holds the request text and blanks out each span once a pattern has consumed it."""

    def __init__(self, text: str) -> None:
        self.text = text

    def take(self, pattern: str) -> re.Match[str] | None:
        match = re.search(pattern, self.text, re.IGNORECASE)
        if match is not None:
            self.text = self.text[: match.start()] + " " + self.text[match.end() :]
        return match

    def take_all(self, pattern: str) -> list[re.Match[str]]:
        found = []
        while (match := self.take(pattern)) is not None:
            found.append(match)
        return found


def _topic(text: str) -> str | None:
    tokens = [token.strip(_PUNCTUATION) for token in text.split()]
    tokens = [token for token in tokens if token]
    while tokens and tokens[0].lower() in _EDGE_WORDS:
        tokens.pop(0)
    while tokens and tokens[-1].lower() in _EDGE_WORDS:
        tokens.pop()
    return " ".join(tokens) or None


def parse_playlist_request(text: str) -> ParsedConstraints:
    """Extract topic, total duration, per-video limits, language and video count from a request (FR-5.1)."""
    result = ParsedConstraints()
    scanner = _Scanner(text or "")

    for pattern in _MAX_PATTERNS:
        if result.max_video_minutes is None and (match := scanner.take(pattern)):
            result.max_video_minutes = duration_to_minutes(match["d"])
    for pattern in _MIN_PATTERNS:
        if result.min_video_minutes is None and (match := scanner.take(pattern)):
            result.min_video_minutes = duration_to_minutes(match["d"])
    if scanner.take(_NO_SHORTS) and result.min_video_minutes is None:
        result.min_video_minutes = 1.0

    if match := scanner.take(_COUNT):
        result.max_videos = int(_number(match["n"]))

    for pattern in _LANGUAGE_PATTERNS:
        if match := scanner.take(pattern):
            code = normalize_language(match["l"])
            if code is None:
                result.unparsed.append(match.group(0).strip())
            else:
                result.language = code
            break

    durations = scanner.take_all(_DURATION)
    if durations:
        result.total_duration_minutes = duration_to_minutes(durations[0].group(0))
        result.unparsed.extend(match.group(0).strip() for match in durations[1:])

    for pattern in _FILLER_PATTERNS:
        scanner.take_all(pattern)
    result.topic = _topic(scanner.text)
    return result


def merge_constraints(parsed: ParsedConstraints, structured: dict) -> InterpretedConstraints:
    """Combine parsed and structured constraints; structured wins, then parsed, then defaults (FR-5.2).

    A missing ``topic`` or ``total_duration_minutes`` raises ``INVALID_INPUT`` naming the field.
    """
    unknown = sorted(set(structured) - set(_DEFAULTS))
    if unknown:
        raise YviError(
            ErrorCode.INVALID_INPUT,
            f"unknown constraint field: {', '.join(unknown)}",
            hint=f"Use only these fields: {', '.join(_DEFAULTS)}",
        )

    values: dict[str, object] = {}
    sources: dict[str, Source] = {}
    for name, default in _DEFAULTS.items():
        given = structured.get(name)
        parsed_value = getattr(parsed, name) if name in _PARSED_FIELDS else None
        if given is not None:
            values[name], sources[name] = given, "structured"
        elif parsed_value is not None:
            values[name], sources[name] = parsed_value, "parsed"
        else:
            values[name], sources[name] = default, "default"

    if values["language"] is not None and sources["language"] == "structured":
        code = normalize_language(str(values["language"]))
        if code is None:
            raise YviError(
                ErrorCode.INVALID_INPUT,
                f"language: unknown language {values['language']!r}",
                hint=f"Use one of: {supported_languages()}, or its two-letter code such as hi",
            )
        values["language"] = code

    low, high = values["min_video_minutes"], values["max_video_minutes"]
    if low is not None and high is not None and high < low:
        raise YviError(
            ErrorCode.INVALID_INPUT,
            f"max_video_minutes ({high:g}) is less than min_video_minutes ({low:g})",
            hint="Make max_video_minutes at least min_video_minutes, or leave one of them out",
        )

    if not values["topic"]:
        raise YviError(
            ErrorCode.INVALID_INPUT,
            "topic is missing",
            hint="Say what the playlist is about, for example 'linear algebra', or pass topic",
        )
    if values["total_duration_minutes"] is None:
        raise YviError(
            ErrorCode.INVALID_INPUT,
            "total_duration_minutes is missing",
            hint="Say how long the playlist should be, for example '2 hours', or pass total_duration_minutes",
        )
    return InterpretedConstraints(**values, sources=sources)
