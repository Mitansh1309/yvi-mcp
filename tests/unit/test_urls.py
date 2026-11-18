"""Reference parsing coverage for FR-8.1 through FR-8.3."""

import pytest

from yvi_mcp.errors import ErrorCode, YviError
from yvi_mcp.parsing.urls import ParsedRef, parse_channel_ref, parse_ref, parse_video_ref

VIDEO = "aB3_dE-fG90"
CHANNEL = "UCabcdefghijklmnopqrstuv"
ERROR_HINT = "Paste a YouTube video or channel URL, @handle or ID"


@pytest.mark.req("FR-8.1")
@pytest.mark.parametrize(
    "ref",
    [
        VIDEO,
        f"  {VIDEO}\n",
        f"youtube.com/watch?v={VIDEO}",
        f"https://www.youtube.com/watch?v={VIDEO}",
        f"http://youtube.com/watch?v={VIDEO}",
        f"HTTPS://WWW.YOUTUBE.COM/watch?v={VIDEO}",
        f"https://m.youtube.com/watch?v={VIDEO}",
        f"https://music.youtube.com/watch?v={VIDEO}",
        f"https://youtube.com/watch/?list=PLtest&v={VIDEO}&t=45&feature=share",
        f"https://youtube.com/shorts/{VIDEO}",
        f"https://youtube.com/embed/{VIDEO}?autoplay=1",
        f"https://youtube.com/live/{VIDEO}/?t=90",
        f"https://youtu.be/{VIDEO}",
        f"https://youtu.be/{VIDEO}?si=synthetic&t=60#fragment",
        f"youtu.be/{VIDEO}/",
        f"https://youtu.be/{VIDEO}?notes=".ljust(500, "x"),
    ],
)
def test_video_references(ref):
    assert parse_ref(ref) == ParsedRef("video", VIDEO, "video_id")


@pytest.mark.req("FR-8.2")
@pytest.mark.parametrize(
    ("ref", "value", "form"),
    [
        (CHANNEL, CHANNEL, "channel_id"),
        (f"https://youtube.com/channel/{CHANNEL}/", CHANNEL, "channel_id"),
        (f"https://m.youtube.com/channel/{CHANNEL}?feature=share", CHANNEL, "channel_id"),
        ("@Ada.Lab", "@Ada.Lab", "handle"),
        ("@lab_name-2", "@lab_name-2", "handle"),
        ("@abc", "@abc", "handle"),
        ("@" + "a" * 30, "@" + "a" * 30, "handle"),
        ("https://www.youtube.com/@Ada.Lab/?sub_confirmation=1", "@Ada.Lab", "handle"),
        ("youtube.com/%40Ada.Lab", "@Ada.Lab", "handle"),
        ("https://youtube.com/user/TestUser", "TestUser", "username"),
        ("https://youtube.com/c/Test-Course/", "Test-Course", "custom"),
        ("https://youtube.com/c/Caf%C3%A9", "Café", "custom"),
    ],
)
def test_channel_references(ref, value, form):
    assert parse_ref(ref) == ParsedRef("channel", value, form)


@pytest.mark.req("FR-8.1", "FR-8.2")
def test_wrappers_enforce_their_reference_kind():
    assert parse_video_ref(VIDEO) == ParsedRef("video", VIDEO, "video_id")
    assert parse_channel_ref(CHANNEL) == ParsedRef("channel", CHANNEL, "channel_id")


@pytest.mark.req("FR-8.3")
@pytest.mark.parametrize(
    "ref",
    [
        "",
        " \n\t ",
        "x" * 2000,
        f"{' ' * (501 - len(VIDEO))}{VIDEO}",
        f"{VIDEO[:5]}\t{VIDEO[5:]}",
        f"https://you\ntube.com/watch?v={VIDEO}",
        f"https://example.invalid/watch?v={VIDEO}",
        f"https://youtube.com.example.invalid/watch?v={VIDEO}",
        f"https://notyoutube.com/watch?v={VIDEO}",
        f"https://www.youtu.be/{VIDEO}",
        f"https://studio.youtube.com/watch?v={VIDEO}",
        f"https://youtu.be.example.invalid/{VIDEO}",
        f"https://youtube.com@example.invalid/watch?v={VIDEO}",
        f"https://user@youtube.com/watch?v={VIDEO}",
        f"https://[youtube.com/watch?v={VIDEO}",
        f"ftp://youtube.com/watch?v={VIDEO}",
        "https://youtube.com/",
        "https://youtube.com/watch?list=PLtest",
        "https://youtube.com/watch?v=",
        "https://youtube.com/watch?v=too-short",
        f"https://youtube.com/watch?v={VIDEO}&v={VIDEO}",
        f"https://youtube.com/shorts%2F{VIDEO}",
        f"https://youtube.com/shorts/{VIDEO}/extra",
        f"https://youtu.be/{VIDEO}/extra",
        f"https://youtu.be/watch?v={VIDEO}",
        "https://youtube.com/channel/UCshort",
        "https://youtube.com/channel/PLabcdefghijklmnopqrstuv",
        "https://youtube.com/user/",
        "https://youtube.com/c/..",
        "https://youtube.com/c/name%2Fextra",
        "https://youtube.com/@Ada.Lab/videos",
        "@ab",
        "@" + "a" * 31,
        "@bad!handle",
        VIDEO[:-1],
        VIDEO[:-1] + "!",
    ],
)
def test_rejects_malformed_references_before_lookup(ref):
    with pytest.raises(YviError) as raised:
        parse_ref(ref)

    assert raised.value.code is ErrorCode.INVALID_INPUT
    assert "ref" in raised.value.message
    assert raised.value.hint == ERROR_HINT


@pytest.mark.req("FR-8.3")
@pytest.mark.parametrize(
    ("ref", "expect"),
    [
        (VIDEO, "channel"),
        (f"https://youtube.com/watch?v={VIDEO}", "channel"),
        (CHANNEL, "video"),
        ("@Ada.Lab", "video"),
    ],
)
def test_rejects_a_valid_reference_of_the_wrong_kind(ref, expect):
    with pytest.raises(YviError) as raised:
        parse_ref(ref, expect=expect)

    assert raised.value.code is ErrorCode.INVALID_INPUT
    assert raised.value.hint == ERROR_HINT
