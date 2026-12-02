"""Every service that returns a ranked result gives at least one explanation."""

from datetime import UTC, datetime

import pytest

from yvi_mcp.models import Channel, SearchHit, Video
from yvi_mcp.providers.fake import FakeYouTubeProvider
from yvi_mcp.server.context import build_context
from yvi_mcp.services.lookup import search_videos
from yvi_mcp.services.recommendations import recommend_videos
from yvi_mcp.services.similar_channels import find_similar_channels
from yvi_mcp.services.similar_videos import find_similar_videos

_SEED_CHANNEL = f"UCLA{1:020d}"
_RELATED_CHANNEL = f"UCLA{2:020d}"
_SEED_VIDEO = "LA000000001"
_RELATED_VIDEO = "LA000000002"
_QUERY = "matrix proof"


@pytest.fixture
def ranking_context(settings_fixture):
    seed = Video(
        id=_SEED_VIDEO,
        title="Matrix proof",
        channel_id=_SEED_CHANNEL,
        channel_title="Matrix proof",
        published_at=datetime(2026, 1, 1, tzinfo=UTC),
        category_id="27",
        duration_s=600,
    )
    related = seed.model_copy(
        update={"id": _RELATED_VIDEO, "channel_id": _RELATED_CHANNEL, "channel_title": "Matrix proof labs"}
    )
    liked = [seed.model_copy(update={"id": f"LA{number:09d}"}) for number in range(11, 16)]
    ctx = build_context(settings_fixture)
    ctx.provider = FakeYouTubeProvider(
        videos=[seed, related],
        channels=[
            Channel(id=_SEED_CHANNEL, title="Matrix proof"),
            Channel(id=_RELATED_CHANNEL, title="Matrix proof labs"),
        ],
        liked=liked,
        search_results={
            _QUERY: [
                SearchHit(
                    kind="video", id=related.id, title=related.title, channel_id=_RELATED_CHANNEL, rank=1
                ),
                SearchHit(
                    kind="channel",
                    id=_RELATED_CHANNEL,
                    title=related.channel_title,
                    channel_id=_RELATED_CHANNEL,
                    rank=1,
                ),
            ],
        },
    )
    try:
        yield ctx
    finally:
        ctx.ledger.close()


@pytest.mark.req("NFR-QUAL-8", "FR-1.6", "FR-2.6", "FR-3.6")
@pytest.mark.parametrize(
    ("ranker", "args"),
    [
        (find_similar_videos, (_SEED_VIDEO,)),
        (find_similar_channels, (_SEED_CHANNEL,)),
        (recommend_videos, ()),
        (search_videos, (_QUERY,)),
    ],
    ids=["similar-videos", "similar-channels", "recommendations", "search"],
)
def test_each_ranked_result_has_a_nonempty_explanation(ranking_context, ranker, args):
    rows = ranker(ranking_context, *args).items
    assert rows
    assert all(any(reason.strip() for reason in row.reasons) for row in rows)


@pytest.mark.req("FR-3.6", "NFR-QUAL-8")
def test_recommendation_from_category_affinity_explains_the_match(ranking_context):
    provider = ranking_context.provider
    unrelated_title = provider.videos_by_id[_RELATED_VIDEO].model_copy(update={"title": "Aviary"})
    provider.videos_by_id[_RELATED_VIDEO] = unrelated_title

    (row,) = recommend_videos(ranking_context, include_sources=("likes",)).items
    assert row.video.id == _RELATED_VIDEO
    assert row.reasons == ["in the same category as 'Matrix proof' you liked"]
