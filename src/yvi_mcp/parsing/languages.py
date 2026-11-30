"""English language names and common aliases mapped to ISO 639-1 codes (FR-5.1)."""

# Owner: SH, Day 2

LANGUAGE_NAMES: dict[str, str] = {
    "english": "en",
    "hindi": "hi",
    "tamil": "ta",
    "telugu": "te",
    "kannada": "kn",
    "malayalam": "ml",
    "marathi": "mr",
    "bengali": "bn",
    "bangla": "bn",
    "gujarati": "gu",
    "punjabi": "pa",
    "panjabi": "pa",
    "urdu": "ur",
    "spanish": "es",
    "castilian": "es",
    "french": "fr",
    "german": "de",
    "japanese": "ja",
    "korean": "ko",
    "chinese": "zh",
    "mandarin": "zh",
}

LANGUAGE_CODES: frozenset[str] = frozenset(LANGUAGE_NAMES.values())


def supported_languages() -> str:
    """The supported language names, one per code, for error hints: ``"Bengali, Chinese, English, ..."``."""
    first_name: dict[str, str] = {}
    for name, code in LANGUAGE_NAMES.items():
        first_name.setdefault(code, name)
    return ", ".join(sorted(name.title() for name in first_name.values()))


def normalize_language(value: str | None) -> str | None:
    """Return the ISO 639-1 code for a language name, alias or code, or None if it is not known.

    ``"Hindi"`` → ``"hi"``, ``"ta"`` → ``"ta"``, ``"en-US"`` → ``"en"``.
    """
    if value is None:
        return None
    text = value.strip().lower()
    if text in LANGUAGE_NAMES:
        return LANGUAGE_NAMES[text]
    code = text.replace("_", "-").split("-", 1)[0]
    return code if code in LANGUAGE_CODES else None
