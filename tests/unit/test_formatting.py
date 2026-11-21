from datetime import UTC, datetime

import pytest

from yvi_mcp.errors import ErrorCode, YviError
from yvi_mcp.models import Channel, Video
from yvi_mcp.server.formatting import (
    ATTRIBUTION,
    attribution_line,
    channel_table,
    error_text,
    escape_cell,
    hms,
    video_table,
    with_attribution,
)
from yvi_mcp.server.schemas import ChannelView, RankedChannel, RankedVideo, VideoView


def ranked_video(rank=1, title="Eigenvalues", **kw) -> RankedVideo:
    video = Video(
        id=kw.pop("id", "LA000000001"),
        title=title,
        channel_id="UCLA00000000000000000001",
        channel_title=kw.pop("channel_title", "LA Channel 1"),
        published_at=datetime(2024, 5, 1, tzinfo=UTC),
        duration_s=kw.pop("duration_s", 723),
        category_id="27",
        description="SECRET DESCRIPTION TEXT",
    )
    return RankedVideo(
        rank=rank, video=VideoView.from_video(video), score=0.9, reasons=kw.pop("reasons", ["same"])
    )


@pytest.mark.req("IR-2")
@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("a | b", "a / b"),
        ("line1\nline2\r\nline3", "line1 line2 line3"),
        ("  lots   of   space ", "lots of space"),
        (None, ""),
        ("x" * 90, "x" * 90),
    ],
)
def test_escape_cell(raw, expected):
    assert escape_cell(raw) == expected


@pytest.mark.req("IR-2")
def test_escape_cell_cuts_to_90_chars():
    cut = escape_cell("y" * 200)
    assert len(cut) == 90 and cut.endswith("…")
    assert len(escape_cell("z" * 50, limit=10)) == 10


@pytest.mark.req("IR-2")
@pytest.mark.parametrize(
    ("seconds", "text"), [(None, "?"), (0, "0:00"), (59, "0:59"), (3600, "1:00:00"), (-5, "0:00")]
)
def test_hms(seconds, text):
    assert hms(seconds) == text


@pytest.mark.req("IR-2", "IR-6")
def test_video_table_rows_have_links_and_reasons():
    table = video_table(
        [
            ranked_video(
                1, title="Eigen | values\nexplained", reasons=["shares terms: matrix", "same category"]
            ),
            ranked_video(2, id="LA000000002", duration_s=None, reasons=[]),
        ]
    )
    lines = table.splitlines()
    assert lines[0] == "| # | Title | Channel | Length | Published | Link | Why |"
    assert len(lines) == 4
    assert "Eigen / values explained" in lines[2]
    assert "| 12:03 |" in lines[2] and "| 2024-05-01 |" in lines[2]
    assert "[watch](https://www.youtube.com/watch?v=LA000000001)" in lines[2]
    assert "shares terms: matrix; same category" in lines[2]
    assert "| ? |" in lines[3] and lines[3].endswith("| - |")
    assert all("youtube.com" in row for row in lines[2:])
    assert "SECRET DESCRIPTION" not in table  # descriptions never in summaries


@pytest.mark.req("IR-2", "IR-6", "FR-2.5")
def test_channel_table():
    shown = ChannelView.from_channel(
        Channel(id="UCLA00000000000000000001", title="LA 1", subscriber_count=4200, video_count=30)
    )
    hidden = ChannelView.from_channel(
        Channel(id="UCLA00000000000000000002", title="LA 2", subscriber_count=9, hidden_subscriber_count=True)
    )
    table = channel_table(
        [
            RankedChannel(rank=1, channel=shown, score=0.8, reasons=["shared topics"]),
            RankedChannel(rank=2, channel=hidden),
        ]
    )
    lines = table.splitlines()
    assert "| 4,200 | 30 |" in lines[2] and "[channel](https://www.youtube.com/channel/" in lines[2]
    assert "| hidden | hidden |" in lines[3]


@pytest.mark.req("IR-2")
def test_empty_tables():
    assert video_table([]) == "_No videos._"
    assert channel_table([]) == "_No channels._"


@pytest.mark.req("IR-6")
def test_attribution_and_error_text():
    assert attribution_line() == ATTRIBUTION == "Data from YouTube; links open youtube.com."
    assert with_attribution("body", "", "tail") == f"{ATTRIBUTION}\n\nbody\n\ntail"
    err = YviError(ErrorCode.NOT_FOUND, "gone", hint="check")
    assert error_text(err) == "NOT_FOUND: gone Next step: check"
