import json
import os
import stat

import pytest

from yvi_mcp.auth.token_store import (
    KEY_FILE,
    SERVICE,
    TOKEN_FILE,
    USER,
    FileTokenStore,
    KeyringTokenStore,
    select_token_store,
)
from yvi_mcp.config import Settings

DATA = {"token": "TEST-access", "refresh_token": "TEST-refresh", "scopes": ["s"]}


class FakeKeyring:
    def __init__(self, broken=False):
        self.data = {}
        self.broken = broken

    def set_password(self, service, user, value):
        if self.broken:
            raise RuntimeError("no backend")
        self.data[(service, user)] = value

    def get_password(self, service, user):
        return self.data.get((service, user))

    def delete_password(self, service, user):
        if (service, user) not in self.data:
            raise KeyError(user)
        del self.data[(service, user)]


@pytest.mark.req("IR-15")
def test_keyring_round_trip():
    kr = FakeKeyring()
    store = KeyringTokenStore(kr)
    assert store.backend == "keyring" and store.load() is None
    store.save(DATA)
    assert json.loads(kr.data[(SERVICE, USER)]) == DATA
    assert store.load() == DATA
    store.delete()
    store.delete()  # deleting twice is fine
    assert store.load() is None


@pytest.mark.req("IR-15", "NFR-SEC-1")
def test_file_store_is_encrypted(tmp_path):
    store = FileTokenStore(tmp_path)
    assert store.backend == "file" and store.load() is None
    store.save(DATA)
    raw = (tmp_path / TOKEN_FILE).read_bytes()
    assert b"TEST-access" not in raw and b"TEST-refresh" not in raw
    assert (tmp_path / KEY_FILE).exists()
    assert FileTokenStore(tmp_path).load() == DATA  # a new instance can read it back
    store.delete()
    assert not (tmp_path / TOKEN_FILE).exists() and not (tmp_path / KEY_FILE).exists()


@pytest.mark.skipif(os.name != "posix", reason="chmod 0600 has no effect on Windows (ADR-0002)")
@pytest.mark.req("IR-15")
def test_file_store_permissions(tmp_path):
    FileTokenStore(tmp_path).save(DATA)
    for name in (TOKEN_FILE, KEY_FILE):
        assert stat.S_IMODE((tmp_path / name).stat().st_mode) == 0o600


@pytest.mark.req("IR-15")
def test_corrupt_or_rekeyed_file_reads_as_signed_out(tmp_path):
    store = FileTokenStore(tmp_path)
    store.save(DATA)
    (tmp_path / TOKEN_FILE).write_bytes(b"garbage")
    assert store.load() is None
    store.save(DATA)
    (tmp_path / KEY_FILE).unlink()
    assert store.load() is None


@pytest.mark.req("IR-15")
def test_select_prefers_working_keyring_and_cleans_probe(tmp_path):
    settings = Settings(_env_file=None, mode="live", data_dir=tmp_path)
    kr = FakeKeyring()
    store = select_token_store(settings, kr)
    assert isinstance(store, KeyringTokenStore)
    assert kr.data == {}  # the probe value was removed


@pytest.mark.req("IR-15")
def test_select_falls_back_to_file_without_keyring(tmp_path):
    settings = Settings(_env_file=None, mode="live", data_dir=tmp_path)
    store = select_token_store(settings, FakeKeyring(broken=True))
    assert isinstance(store, FileTokenStore) and store.dir == tmp_path
