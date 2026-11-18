"""Domain models for YouTube data (docs/contracts.md B5, IR-10).

Providers map YouTube API JSON into these models; services and tools work only with them.
"""

# Owner: PK, Day 1

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

VIDEO_ID_RE = r"^[A-Za-z0-9_-]{11}$"
CHANNEL_ID_RE = r"^UC[A-Za-z0-9_-]{22}$"


def normalise_language(code: str | None) -> str | None:
    """Return the two-letter lowercase language code (``en-US`` -> ``en``), or None if unknown."""
    if not code:
        return None
    code = code.strip()
    if len(code) < 2 or not code[:2].isalpha():
        return None
    return code[:2].lower()


class Video(BaseModel):
    id: str = Field(pattern=VIDEO_ID_RE)
    title: str
    channel_id: str
    channel_title: str
    published_at: datetime
    duration_s: int | None
    category_id: str | None
    tags: list[str] = []
    description: str = ""
    default_language: str | None = None
    default_audio_language: str | None = None
    topic_categories: list[str] = []
    view_count: int | None = None
    like_count: int | None = None
    comment_count: int | None = None
    privacy_status: str = "public"
    embeddable: bool = True
    live_broadcast_content: str = "none"  # none | live | upcoming

    @property
    def url(self) -> str:
        return f"https://www.youtube.com/watch?v={self.id}"

    @property
    def language(self) -> str | None:
        """Audio language if known, else the metadata language (FR-5.4), as a two-letter code."""
        return normalise_language(self.default_audio_language) or normalise_language(self.default_language)


class Channel(BaseModel):
    id: str = Field(pattern=CHANNEL_ID_RE)
    title: str
    description: str = ""
    handle: str | None = None
    custom_url: str | None = None
    keywords: list[str] = []
    topic_categories: list[str] = []
    country: str | None = None
    default_language: str | None = None
    subscriber_count: int | None = None
    hidden_subscriber_count: bool = False
    video_count: int | None = None
    uploads_playlist_id: str | None = None
    published_at: datetime | None = None

    @property
    def url(self) -> str:
        return f"https://www.youtube.com/channel/{self.id}"


class Playlist(BaseModel):
    id: str
    title: str
    description: str = ""
    item_count: int | None
    privacy_status: str


class PlaylistItem(BaseModel):
    playlist_id: str
    video_id: str
    position: int
    added_at: datetime | None
    title: str = ""
    description: str = ""


class Subscription(BaseModel):
    channel_id: str
    title: str
    description: str = ""
    subscribed_at: datetime | None


class Category(BaseModel):
    id: str
    title: str


class SearchHit(BaseModel):
    kind: Literal["video", "channel"]
    id: str
    title: str
    channel_id: str
    rank: int


class Chapter(BaseModel):
    start_s: int
    title: str
