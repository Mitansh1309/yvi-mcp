from datetime import UTC, datetime

import pytest
from typer.testing import CliRunner

import yvi_mcp.auth.cli as auth_cli
from yvi_mcp.cli import app
from yvi_mcp.errors import ErrorCode, YviError
from yvi_mcp.server.schemas import AuthStatus

READ = "https://www.googleapis.com/auth/youtube.readonly"


class FakeManager:
    def __init__(self, signed_in=True, login_error=None, had_token=True):
        self.signed_in = signed_in
        self.login_error = login_error
        self.had_token = had_token
        self.has_channel = None
        self.logged_out = False
        self.write = None

    def status(self):
        if not self.signed_in:
            return AuthStatus(mode="live", authorised=False)
        return AuthStatus(
            mode="live",
            authorised=True,
            scopes=[READ],
            has_channel=self.has_channel,
            token_expiry=datetime(2026, 11, 21, 10, 30, tzinfo=UTC),
            storage="keyring",
        )

    def login(self, write=False):
        self.write = write
        if self.login_error:
            raise self.login_error
        self.signed_in = True

    def set_has_channel(self, value):
        self.has_channel = value

    def logout(self, purge=None):
        self.logged_out = True
        return {"had_token": self.had_token, "revoked": True, "purged": purge() if purge else 0}


@pytest.fixture
def fake(monkeypatch):
    m = FakeManager()
    monkeypatch.setenv("YVI_MODE", "live")
    monkeypatch.setattr(auth_cli, "get_manager", lambda settings: m)
    monkeypatch.setattr(auth_cli, "check_channel", lambda settings, manager: True)
    monkeypatch.setattr(auth_cli, "purge_user_cache", lambda settings: 4)
    return m


runner = CliRunner()


@pytest.mark.req("IR-5", "FR-6.1")
def test_login(fake):
    result = runner.invoke(app, ["auth", "login"])
    assert result.exit_code == 0, result.output
    assert "Opening your browser" in result.output
    assert "Signed in             yes" in result.output and "youtube.readonly" in result.output
    assert "YouTube channel       yes" in result.output
    assert fake.write is False


@pytest.mark.req("IR-5", "FR-6.2")
def test_login_write(fake):
    assert runner.invoke(app, ["auth", "login", "--write"]).exit_code == 0
    assert fake.write is True


@pytest.mark.req("IR-5", "IR-4")
def test_login_failure_exits_1(fake):
    fake.login_error = YviError(
        ErrorCode.AUTH_REQUIRED, "The OAuth client file is not configured.", hint="Set it"
    )
    result = runner.invoke(app, ["auth", "login"])
    assert result.exit_code == 1
    assert "AUTH_REQUIRED: The OAuth client file is not configured. Next step: Set it" in result.output


@pytest.mark.req("IR-5")
def test_login_channel_check_failure_is_a_warning(fake, monkeypatch):
    def boom(settings, manager):
        raise YviError(ErrorCode.UPSTREAM_ERROR, "down", hint="retry")

    monkeypatch.setattr(auth_cli, "check_channel", boom)
    result = runner.invoke(app, ["auth", "login"])
    assert result.exit_code == 0 and "could not check for a YouTube channel" in result.output
    assert "YouTube channel       unknown" in result.output


@pytest.mark.req("IR-5", "FR-6.4", "NFR-SEC-1")
def test_status(fake):
    result = runner.invoke(app, ["auth", "status"])
    assert result.exit_code == 0
    assert "Token storage         keyring" in result.output
    assert "Access token expires  2026-11-21 10:30 UTC" in result.output
    assert "TEST" not in result.output
    fake.signed_in = False
    assert "Signed in             no" in runner.invoke(app, ["auth", "status"]).output


@pytest.mark.req("IR-5", "FR-6.5")
def test_logout(fake):
    result = runner.invoke(app, ["auth", "logout"])
    assert result.exit_code == 0 and fake.logged_out
    assert "revoked with Google" in result.output and "4 cached personal items purged" in result.output
    fake.had_token = False
    assert "You were not signed in" in runner.invoke(app, ["auth", "logout"]).output


@pytest.mark.req("IR-5", "FR-6.3")
def test_fixture_mode_status_without_mocks(monkeypatch, tmp_path):
    monkeypatch.setenv("YVI_MODE", "fixture")
    monkeypatch.setenv("YVI_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("YVI_FIXTURE_AUTH", "readonly")
    result = runner.invoke(app, ["auth", "status"])
    assert result.exit_code == 0
    assert "Mode                  fixture" in result.output and "youtube.readonly" in result.output
