import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _load_day_gate():
    spec = importlib.util.spec_from_file_location("day_gate", ROOT / "scripts" / "day_gate.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["day_gate"] = module
    spec.loader.exec_module(module)
    return module


day_gate = _load_day_gate()


def ok_runner(command, cwd):
    return 0, "ok"


@pytest.mark.req("SE-4")
def test_missing_scripts_are_skipped(tmp_path):
    results = day_gate.run_checks(day_gate.build_checks(day=1), root=tmp_path, runner=ok_runner)
    by_name = {r.name: r.status for r in results}
    assert by_name["validate_brain.py"] == "SKIP"
    assert by_name["make_corpus.py"] == "SKIP"
    assert by_name["pytest"] == "PASS"


@pytest.mark.req("SE-4")
def test_existing_script_is_run(tmp_path):
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "validate_adrs.py").write_text("")
    seen = []

    def runner(command, cwd):
        seen.append(command)
        return 0, ""

    results = day_gate.run_checks(day_gate.build_checks(day=1), root=tmp_path, runner=runner)
    assert {r.name: r.status for r in results}["validate_adrs.py"] == "PASS"
    assert ["uv", "run", "python", "scripts/validate_adrs.py"] in seen


@pytest.mark.req("SE-4")
def test_failing_command_gives_exit_1(tmp_path, capsys):
    def runner(command, cwd):
        return (1, "boom") if command[:3] == ["uv", "run", "pytest"] else (0, "")

    code = day_gate.main(["--day", "1"], root=tmp_path, runner=runner)
    out = capsys.readouterr().out
    assert code == 1
    assert "| pytest" in out and "FAIL" in out
    assert "boom" in out


@pytest.mark.req("SE-4")
def test_all_pass_gives_exit_0_and_table(tmp_path, capsys):
    code = day_gate.main(["--day", "1"], root=tmp_path, runner=ok_runner)
    out = capsys.readouterr().out
    assert code == 0
    assert "| check" in out and "| result | seconds |" in out
    assert "PASS: 0 failed" in out


@pytest.mark.req("SE-4")
def test_missing_executable_counts_as_fail(tmp_path):
    def runner(command, cwd):
        raise FileNotFoundError("uv not found")

    results = day_gate.run_checks([day_gate.Check("x", ["uv"])], root=tmp_path, runner=runner)
    assert results[0].status == "FAIL"


@pytest.mark.req("SE-4", "NFR-QUAL-2")
def test_checks_depend_on_day_and_release():
    names = lambda day, release=False: [c.name for c in day_gate.build_checks(day, release)]  # noqa: E731
    assert "check_coverage.py" not in names(7)
    assert "check_coverage.py" in names(8)
    assert "gen_tool_reference.py" not in names(6)
    assert "gen_tool_reference.py" in names(7)
    assert "gen_traceability.py" not in names(8)
    assert "gen_traceability.py" in names(9)
    assert "pip-audit" not in names(11)
    assert {"pip-audit", "package_skills.py"} <= set(names(11, release=True))
    assert names(1)[:4] == ["uv lock --check", "ruff check", "ruff format --check", "pytest"]


def _release_audit():
    [check] = [c for c in day_gate.build_checks(11, release=True) if c.name == "pip-audit"]
    return check


@pytest.mark.req("NFR-SEC-7", "SE-4")
def test_release_audit_reads_the_locked_dependencies():
    """Without input, pip-audit audits its own uvx environment, so the gate passed whatever uv.lock held."""
    check = _release_audit()
    assert check.prepare[:3] == ["uv", "export", "--locked"] and "--no-hashes" in check.prepare
    output_file = check.prepare[check.prepare.index("--output-file") + 1]
    assert check.command[:2] == ["uvx", "pip-audit"]
    assert check.command[check.command.index("-r") + 1] == output_file
    assert output_file.startswith("build/")  # git-ignored


@pytest.mark.req("NFR-SEC-7")
def test_release_audit_runs_the_same_commands_as_ci():
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    check = _release_audit()
    export = check.prepare[: check.prepare.index("--output-file")]
    assert " ".join(export) in ci
    audit_flags = [a for a in check.command[2:] if a.startswith("--")]
    assert f"uvx pip-audit -r requirements-audit.txt {' '.join(audit_flags)}" in ci


@pytest.mark.req("SE-4")
def test_prepare_runs_first_and_its_failure_fails_the_check(tmp_path):
    seen = []

    def runner(command, cwd):
        seen.append(command[0])
        return (1, "lock is stale") if command[0] == "prep" else (0, "")

    check = day_gate.Check("x", ["main"], prepare=["prep"])
    [result] = day_gate.run_checks([check], root=tmp_path, runner=runner)
    assert result.status == "FAIL" and result.output == "lock is stale"
    assert seen == ["prep"]  # the command itself never ran

    passing = day_gate.Check("y", ["main"], prepare=["ok"])
    [result] = day_gate.run_checks([passing], root=tmp_path, runner=runner)
    assert result.status == "PASS" and seen[-2:] == ["ok", "main"]
