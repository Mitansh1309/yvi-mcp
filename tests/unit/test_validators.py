"""Tests for scripts/validate_brain.py, validate_skills.py and validate_adrs.py (B12 rules)."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SCRIPTS = REPO / "scripts"
DATA = REPO / "tests" / "data" / "validators"
GOOD = DATA / "good"
BAD = DATA / "bad"

if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

validate_brain = importlib.import_module("validate_brain")
validate_skills = importlib.import_module("validate_skills")
validate_adrs = importlib.import_module("validate_adrs")

CASES = [
    pytest.param(
        validate_brain,
        "brain/resources/missing-key.md:1: missing frontmatter key 'author'",
        marks=pytest.mark.req("SB-3"),
        id="missing-frontmatter-key",
    ),
    pytest.param(
        validate_brain,
        "brain/resources/bad-type.md:1: type 'essay' is not allowed",
        marks=pytest.mark.req("SB-3"),
        id="bad-type",
    ),
    pytest.param(
        validate_brain,
        "brain/resources/unresolved-link.md:14: unresolved link [[ghost-note]]",
        marks=pytest.mark.req("SB-3"),
        id="unresolved-link",
    ),
    pytest.param(
        validate_skills,
        "skills/Bad_Name/SKILL.md:1: name 'Bad_Name' must match ^[a-z0-9-]{1,64}$",
        marks=pytest.mark.req("SK-6"),
        id="bad-skill-name",
    ),
    pytest.param(
        validate_skills,
        "skills/long-description/SKILL.md:1: description is 1025 characters (max 1024)",
        marks=pytest.mark.req("SK-6"),
        id="long-description",
    ),
    pytest.param(
        validate_skills,
        "skills/no-brain-sources/SKILL.md:1: missing '## Brain sources' section",
        marks=pytest.mark.req("SK-6", "SB-3"),
        id="missing-brain-sources",
    ),
    pytest.param(
        validate_adrs,
        "docs/adr/0002-missing-consequences.md:1: missing heading '## Consequences'",
        marks=pytest.mark.req("SE-3"),
        id="adr-missing-heading",
    ),
]


@pytest.mark.parametrize(("module", "expected"), CASES)
def test_passes_on_good_samples(module, expected, capsys):
    assert module.main([str(GOOD)]) == 0
    assert "OK" in capsys.readouterr().out


@pytest.mark.parametrize(("module", "expected"), CASES)
def test_fails_on_bad_samples_with_expected_message(module, expected, capsys):
    assert module.main([str(BAD)]) == 1
    lines = capsys.readouterr().out.splitlines()
    assert any(line.startswith(expected) for line in lines), lines
