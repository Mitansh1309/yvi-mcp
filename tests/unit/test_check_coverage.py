"""scripts/check_coverage.py: B11 gates by day (NFR-QUAL-2)."""

# Owner: MS, Day 8

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _load():
    spec = importlib.util.spec_from_file_location("check_coverage", ROOT / "scripts" / "check_coverage.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["check_coverage"] = module
    spec.loader.exec_module(module)
    return module


cc = _load()


def report(overall: float, modules: dict[str, float] | None = None, windows: bool = False) -> dict:
    sep = "\\" if windows else "/"
    files = {
        sep.join(["src", "yvi_mcp", *path.split("/")]): {"summary": {"percent_covered": pct}}
        for path, pct in (modules or {}).items()
    }
    return {"totals": {"percent_covered": overall}, "files": files}


ALL_CRITICAL_OK = dict.fromkeys(cc.CRITICAL, 95.0)


def _write(tmp_path, data) -> Path:
    path = tmp_path / "coverage.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


@pytest.mark.req("NFR-QUAL-2")
@pytest.mark.parametrize(("day", "overall", "ok"), [(7, 10.0, True), (8, 70.0, True), (8, 69.9, False)])
def test_day_8_gate_is_70_percent_overall(tmp_path, day, overall, ok):
    assert cc.main(["--day", str(day), "--report", str(_write(tmp_path, report(overall)))]) == (
        0 if ok else 1
    )


@pytest.mark.req("NFR-QUAL-2")
@pytest.mark.parametrize("windows", [False, True])
def test_day_9_gate_adds_80_percent_and_critical_modules(tmp_path, windows):
    ok = report(80.0, ALL_CRITICAL_OK, windows)
    assert cc.main(["--day", "9", "--report", str(_write(tmp_path, ok))]) == 0
    low_module = report(85.0, {**ALL_CRITICAL_OK, "quota/guard.py": 89.9}, windows)
    rows = cc.evaluate(low_module, 9)
    assert [target for target, _, _, passed in rows if not passed] == ["quota/guard.py"]
    assert cc.main(["--day", "10", "--report", str(_write(tmp_path, low_module))]) == 1


@pytest.mark.req("NFR-QUAL-2")
def test_a_missing_critical_module_fails(tmp_path):
    missing = {k: v for k, v in ALL_CRITICAL_OK.items() if k != "parsing/durations.py"}
    rows = cc.evaluate(report(95.0, missing), 9)
    assert ("parsing/durations.py", None, 90.0, False) in rows


@pytest.mark.req("NFR-QUAL-2")
def test_day_comes_from_the_flag_or_yvi_gate_day():
    assert cc.resolve_day(9, {"YVI_GATE_DAY": "8"}) == 9
    assert cc.resolve_day(None, {"YVI_GATE_DAY": "8"}) == 8
    with pytest.raises(SystemExit, match="YVI_GATE_DAY"):
        cc.resolve_day(None, {})


@pytest.mark.req("NFR-QUAL-2")
def test_missing_report_fails_with_the_command_to_run(tmp_path, capsys):
    assert cc.main(["--day", "8", "--report", str(tmp_path / "nope.json")]) == 1
    assert "--cov-report=json" in capsys.readouterr().out


@pytest.mark.req("NFR-QUAL-2", "SE-4")
def test_day_gate_passes_its_day(monkeypatch):
    """day_gate.py calls this script with --day N from Day 8 on."""
    spec = importlib.util.spec_from_file_location("day_gate_cov", ROOT / "scripts" / "day_gate.py")
    day_gate = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "day_gate_cov", day_gate)  # dataclasses need the module registered
    spec.loader.exec_module(day_gate)
    [check] = [c for c in day_gate.build_checks(8) if c.name == "check_coverage.py"]
    assert check.command[-2:] == ["--day", "8"]
