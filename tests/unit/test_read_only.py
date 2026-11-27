import pytest

from yvi_mcp.config import Settings
from yvi_mcp.errors import ErrorCode, YviError
from yvi_mcp.providers.api_provider import ApiYouTubeProvider
from yvi_mcp.server.context import build_context


class Recorder:
    def __init__(self):
        self.calls = []

    def send(self, call):
        self.calls.append(call)
        return {"id": "PLX", "snippet": {"title": "t"}, "status": {"privacyStatus": "private"}}


INSERTS = [
    lambda p: p.insert_playlist("Title", "Description", "private"),
    lambda p: p.insert_playlist_item("PLX", "LA000000001", 0),
]


@pytest.mark.req("NFR-SAFE-5")
@pytest.mark.parametrize("insert", INSERTS, ids=["insert_playlist", "insert_playlist_item"])
def test_read_only_blocks_inserts_before_any_transport_call(tmp_path, insert):
    recorder = Recorder()
    provider = ApiYouTubeProvider(recorder, Settings(_env_file=None, data_dir=tmp_path, read_only=True))
    with pytest.raises(YviError) as raised:
        insert(provider)
    assert raised.value.code is ErrorCode.INSUFFICIENT_SCOPE and "read-only" in raised.value.message
    assert recorder.calls == []


@pytest.mark.req("NFR-SAFE-5")
def test_read_only_is_on_by_default_in_fixture_mode(tmp_path, monkeypatch):
    monkeypatch.delenv("YVI_READ_ONLY", raising=False)
    settings = Settings(_env_file=None, mode="fixture", data_dir=tmp_path)
    assert settings.read_only is True
    ctx = build_context(settings)
    with pytest.raises(YviError) as raised:
        ctx.provider.insert_playlist("Title", "Description", "private")
    assert raised.value.code is ErrorCode.INSUFFICIENT_SCOPE
    assert ctx.ledger.usage() == {"units": 0, "search": 0}  # nothing reached the (simulated) API


@pytest.mark.req("NFR-SAFE-5")
def test_writes_allowed_only_when_switched_off(tmp_path):
    recorder = Recorder()
    provider = ApiYouTubeProvider(recorder, Settings(_env_file=None, data_dir=tmp_path, read_only=False))
    provider.insert_playlist("Title", "Description", "private")
    assert [c.http_method for c in recorder.calls] == ["POST"]
