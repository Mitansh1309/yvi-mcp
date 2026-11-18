"""Convert YouTube ISO 8601 durations to seconds and display strings (FR-5.3)."""

# Owner: SS, Day 1

import logging
import re

_LOGGER = logging.getLogger(__name__)
_DURATION = re.compile(r"P(?=[0-9T])(?:([0-9]+)D)?(?:T(?=[0-9])(?:([0-9]+)H)?(?:([0-9]+)M)?(?:([0-9]+)S)?)?")


def parse_iso8601_duration(s: str | None) -> int | None:
    """Return whole seconds, or None for a missing or malformed duration."""
    if s is None:
        return None

    match = _DURATION.fullmatch(s)
    if match is None:
        _LOGGER.debug("Ignoring malformed YouTube duration")
        return None

    try:
        days, hours, minutes, seconds = (int(part or "0") for part in match.groups())
    except ValueError:
        _LOGGER.debug("Ignoring YouTube duration with an oversized component")
        return None
    return ((days * 24 + hours) * 60 + minutes) * 60 + seconds


def format_hms(seconds: int) -> str:
    """Format non-negative seconds as m:ss or h:mm:ss."""
    if seconds < 0:
        raise ValueError("seconds must be non-negative")

    hours, remainder = divmod(seconds, 3600)
    minutes, remaining_seconds = divmod(remainder, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{remaining_seconds:02d}"
    return f"{minutes}:{remaining_seconds:02d}"
