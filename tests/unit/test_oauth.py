import google_auth_oauthlib.flow as flow_module
import pytest

from yvi_mcp.auth.oauth import SCOPE_READ, SCOPE_WRITE, URL_MESSAGE, run_consent
from yvi_mcp.errors import ErrorCode, YviError


class FakeFlow:
    created = []

    def __init__(self, error=None):
        self.error = error
        self.kwargs = None

    @classmethod
    def factory(cls, error=None):
        def from_client_secrets_file(path, scopes, autogenerate_code_verifier):
            flow = cls(error)
            cls.created.append(
                {"path": path, "scopes": scopes, "pkce": autogenerate_code_verifier, "flow": flow}
            )
            return flow

        return from_client_secrets_file

    def run_local_server(self, **kwargs):
        self.kwargs = kwargs
        if self.error:
            raise self.error
        return "CREDS"


@pytest.fixture
def secrets(tmp_path):
    path = tmp_path / "client_secret.json"
    path.write_text('{"installed": {}}')
    return path


@pytest.mark.req("IR-13", "IR-14")
def test_scopes_are_the_documented_ones():
    assert SCOPE_READ == "https://www.googleapis.com/auth/youtube.readonly"
    assert SCOPE_WRITE == "https://www.googleapis.com/auth/youtube"


@pytest.mark.req("IR-13")
def test_missing_client_secrets(tmp_path):
    for path in (None, tmp_path / "nope.json"):
        with pytest.raises(YviError) as info:
            run_consent(path, [SCOPE_READ])
        assert info.value.code is ErrorCode.AUTH_REQUIRED and "YVI_CLIENT_SECRETS" in info.value.hint


@pytest.mark.req("IR-13", "IR-19")
def test_pkce_loopback_and_quiet_by_default(secrets, monkeypatch):
    FakeFlow.created.clear()
    monkeypatch.setattr(flow_module.InstalledAppFlow, "from_client_secrets_file", FakeFlow.factory())
    assert run_consent(secrets, [SCOPE_READ], timeout_s=5) == "CREDS"
    created = FakeFlow.created[-1]
    assert created["pkce"] is True and created["scopes"] == [SCOPE_READ]
    kwargs = created["flow"].kwargs
    assert kwargs["host"] == "localhost" and kwargs["port"] == 0  # loopback, random port
    assert kwargs["access_type"] == "offline" and kwargs["include_granted_scopes"] == "true"
    assert kwargs["timeout_seconds"] == 5
    assert kwargs["authorization_prompt_message"] == ""  # nothing printed to stdout in server mode

    run_consent(secrets, [SCOPE_READ], show_url=True)
    assert FakeFlow.created[-1]["flow"].kwargs["authorization_prompt_message"] == URL_MESSAGE


@pytest.mark.req("IR-13", "IR-4")
def test_flow_failure_becomes_auth_required(secrets, monkeypatch):
    monkeypatch.setattr(
        flow_module.InstalledAppFlow, "from_client_secrets_file", FakeFlow.factory(AttributeError("timeout"))
    )
    with pytest.raises(YviError) as info:
        run_consent(secrets, [SCOPE_READ])
    assert info.value.code is ErrorCode.AUTH_REQUIRED and info.value.hint
