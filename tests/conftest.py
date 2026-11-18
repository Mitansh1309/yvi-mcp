"""Shared pytest configuration and fixtures (docs/contracts.md B11).

More fixtures (settings_fixture, fixed_clock, fake_provider, fixture_ctx, mcp_client, ledger_spy)
are added by their owners from Day 2 onward.
"""

# Owner: MS, Day 1


def pytest_configure(config):
    # Also declared in pyproject.toml; registering here keeps `--strict-markers` safe if run standalone.
    config.addinivalue_line("markers", "req(*ids): SRS requirement IDs verified by this test")
    config.addinivalue_line("markers", "live: calls the real YouTube API; excluded by default")
