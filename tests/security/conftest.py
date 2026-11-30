"""Fixtures for the security suite; shared helpers live in ``security_support.py``."""

# Owner: PK, Day 8

import os

import pytest


@pytest.fixture
def isolated_env(monkeypatch):
    """No YVI_* settings from the developer's machine."""
    for name in list(os.environ):
        if name.startswith("YVI_"):
            monkeypatch.delenv(name)
