"""Google OAuth 2.0 for installed apps: PKCE + loopback redirect (IR-13, IR-14, FR-6.1).

The user's password never reaches us: Google's consent page runs in the browser and redirects to a
temporary ``http://localhost:<random port>`` listener with an authorisation code, which is exchanged
for tokens using the PKCE code verifier.
"""

# Owner: PK, Day 4

from __future__ import annotations

from pathlib import Path

from yvi_mcp.errors import ErrorCode, YviError

SCOPE_READ = "https://www.googleapis.com/auth/youtube.readonly"
SCOPE_WRITE = "https://www.googleapis.com/auth/youtube"

SECRETS_HINT = "Set YVI_CLIENT_SECRETS to your client_secret JSON path (see README)"
URL_MESSAGE = "If no browser opened, visit this URL to sign in: {url}"


def require_client_secrets(path: Path | None) -> Path:
    if path is None or not Path(path).is_file():
        raise YviError(ErrorCode.AUTH_REQUIRED, "The OAuth client file is not configured.", hint=SECRETS_HINT)
    return Path(path)


def run_consent(
    client_secrets: Path | None,
    scopes: list[str],
    timeout_s: int = 120,
    *,
    show_url: bool = False,
):
    """Run the browser consent and return ``google.oauth2.credentials.Credentials``.

    ``show_url`` prints the fallback URL (CLI only). The MCP server must pass False: stdout is the
    protocol channel (IR-19).
    """
    from google_auth_oauthlib.flow import InstalledAppFlow  # heavy import, only when signing in

    path = require_client_secrets(client_secrets)
    flow = InstalledAppFlow.from_client_secrets_file(
        str(path), scopes=scopes, autogenerate_code_verifier=True
    )
    try:
        return flow.run_local_server(
            host="localhost",
            port=0,
            open_browser=True,
            timeout_seconds=timeout_s,
            authorization_prompt_message=URL_MESSAGE if show_url else "",
            success_message="YVI-MCP is signed in. You can close this window.",
            access_type="offline",
            prompt="consent",
            include_granted_scopes="true",
        )
    except Exception as exc:  # timeout, denied consent, closed browser: all surface as "not signed in"
        raise YviError(
            ErrorCode.AUTH_REQUIRED,
            "Google sign-in did not complete.",
            hint="Run: uv run yvi-mcp auth login, and approve access in the browser within 2 minutes.",
            details={"reason": type(exc).__name__},
        ) from None
