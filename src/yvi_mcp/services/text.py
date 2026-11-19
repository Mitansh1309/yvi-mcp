"""Tokenization and weighted metadata documents for similarity scoring (B9)."""

# Owner: SS, Day 2

import math
import re
import unicodedata
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from functools import cache
from importlib.resources import files
from typing import Self

from yvi_mcp.models import Channel, Chapter, Video

_URL = re.compile(r"https?://\S+")
_TIMESTAMP = re.compile(r"\d{1,2}:\d{2}(:\d{2})?")


@cache
def load_stopwords() -> frozenset[str]:
    """Load the project's English stopwords and YouTube filler words."""
    words = files("yvi_mcp").joinpath("data", "stopwords.txt").read_text(encoding="utf-8")
    return frozenset(word.strip() for word in words.splitlines() if word.strip())


def tokenize(text: str) -> list[str]:
    """Normalize metadata and keep searchable terms in their original order."""
    text = unicodedata.normalize("NFKC", text).lower()
    text = _TIMESTAMP.sub(" ", _URL.sub(" ", text))
    # Keep combining marks with their letters so Hindi words remain intact.
    words = "".join(
        char if char.isalnum() or char == "_" or unicodedata.category(char).startswith("M") else " "
        for char in text
    ).split()
    stopwords = load_stopwords()
    tokens = []
    for word in words:
        if len(word) < 2 or word.isdigit() or word in stopwords:
            continue
        if len(word) > 4 and word.endswith("s") and not word.endswith("ss") and word != "matrices":
            word = word[:-1]
        tokens.append(word)
    return tokens


@dataclass(frozen=True)
class TfidfIndex:
    """Term weights shared by the seed and candidates of one request."""

    idf: dict[str, float]

    @classmethod
    def fit(cls, docs: list[list[str]]) -> Self:
        frequencies: Counter[str] = Counter()
        for doc in docs:
            frequencies.update(dict.fromkeys(doc, 1))
        return cls({term: math.log((1 + len(docs)) / (1 + count)) + 1 for term, count in frequencies.items()})

    def vector(self, doc: Iterable[str]) -> dict[str, float]:
        """Build a sparse, L2-normalized vector using terms seen during fit."""
        weights = {term: count * self.idf[term] for term, count in Counter(doc).items() if term in self.idf}
        if not weights:
            return {}
        norm = math.sqrt(math.fsum(weight * weight for weight in weights.values()))
        return {term: weight / norm for term, weight in weights.items()}


def cosine(a: dict[str, float], b: dict[str, float]) -> float:
    """Return the dot product of two normalized sparse vectors."""
    return math.fsum(weight * b.get(term, 0.0) for term, weight in a.items())


def top_terms(vec: dict[str, float], k: int) -> list[str]:
    """Return the highest-weighted terms, breaking ties alphabetically."""
    return sorted(vec, key=lambda term: (-vec[term], term))[: max(0, k)]


def video_document(video: Video, chapters: Iterable[Chapter] = ()) -> list[str]:
    """Build a weighted document from video metadata and pre-parsed chapters."""
    tokens = tokenize(video.title) * 3
    tokens.extend(tokenize(" ".join(video.tags)) * 2)
    tokens.extend(tokenize(video.description[:1000]))
    for chapter in chapters:
        tokens.extend(tokenize(chapter.title))
    return tokens


def channel_document(channel: Channel, uploads: Iterable[Video] = ()) -> list[str]:
    """Build a weighted document from channel metadata and recent uploads."""
    tokens = tokenize(channel.title) * 3
    tokens.extend(tokenize(" ".join(channel.keywords)) * 2)
    tokens.extend(tokenize(channel.description))
    for upload in uploads:
        tokens.extend(tokenize(upload.title))
        tokens.extend(tokenize(" ".join(upload.tags)))
    return tokens
