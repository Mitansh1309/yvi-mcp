"""Dependencies are pinned and scanned; release tags are blocked on findings (NFR-SEC-7)."""

# Owner: PK, Day 8

from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]


def _workflow(name: str) -> dict:
    return yaml.safe_load((ROOT / ".github" / "workflows" / name).read_text(encoding="utf-8"))


def _runs(job: dict) -> list[str]:
    return [step.get("run", "") for step in job.get("steps", [])]


@pytest.mark.req("NFR-SEC-7")
def test_every_job_installs_from_the_lockfile():
    assert (ROOT / "uv.lock").is_file()
    for name in ("ci.yml", "live.yml"):
        for job_name, job in _workflow(name)["jobs"].items():
            syncs = [run for run in _runs(job) if "uv sync" in run]
            assert all("--locked" in run for run in syncs), f"{name}:{job_name}"


@pytest.mark.req("NFR-SEC-7")
def test_vulnerability_scan_blocks_release_tags():
    audit = _workflow("ci.yml")["jobs"]["audit"]
    runs = "\n".join(_runs(audit))
    assert "uv export --locked" in runs and "pip-audit" in runs
    # Advisory on PRs and main, blocking on tags: continue-on-error is false exactly for refs/tags/.
    assert audit["continue-on-error"] == "${{ !startsWith(github.ref, 'refs/tags/') }}"


@pytest.mark.req("NFR-SEC-2")
def test_secret_scanning_runs_on_every_pr():
    ci = _workflow("ci.yml")
    triggers = ci.get("on") or ci.get(True)  # YAML 1.1 reads the key `on` as True
    assert "pull_request" in triggers
    steps = ci["jobs"]["secrets"]["steps"]
    assert any(str(step.get("uses", "")).startswith("gitleaks/gitleaks-action@") for step in steps)
