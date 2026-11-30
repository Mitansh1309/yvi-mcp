"""skills/local-check/scripts/local_check.py with subprocesses and the server mocked (SK-2)."""

# Owner: MS, Day 8

import contextlib
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import anyio
import pytest

ROOT = Path(__file__).resolve().parents[2]


def _load():
    path = ROOT / "skills" / "local-check" / "scripts" / "local_check.py"
    spec = importlib.util.spec_from_file_location("local_check", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules["local_check"] = module
    spec.loader.exec_module(module)
    return module


lc = _load()


class FakeClient:
    def __init__(self, fail: bool = False, video_id: str = "LA000000001"):
        self.fail = fail
        self.video_id = video_id

    async def call_tool(self, name, args):
        if self.fail:
            raise RuntimeError("fetch blew up")
        data = {"videos": [{"id": self.video_id, "title": "A video"}]}
        return SimpleNamespace(isError=False, structuredContent=data, content=[])


def fake_session(client, events: list[str]):
    @contextlib.asynccontextmanager
    async def opener(mode, data_dir, errlog):
        events.append("start")
        try:
            yield client
        finally:
            events.append("terminated")  # leaving the session is what shuts the server down

    return opener


def run_server(client, events, table=lambda: {}, mode="fixture"):
    return anyio.run(lambda: lc.server_steps(mode, fake_session(client, events), table))


@pytest.mark.req("SK-2")
def test_steps_run_in_order_and_pass(monkeypatch):
    calls = []

    def command(step):
        calls.append(step)
        return lc.Result(step, "PASS", 1.0)

    def server(mode):
        calls.append(f"server:{mode}")
        return [lc.Result("start", "PASS"), lc.Result("fetch", "PASS"), lc.Result("stop", "PASS")]

    results = lc.run_all("fixture", command, server)
    assert calls == ["build", "test", "server:fixture"]
    assert [r.step for r in results] == list(lc.STEPS)
    assert lc.exit_code(results) == 0


@pytest.mark.req("SK-2")
@pytest.mark.parametrize("failing", ["build", "test"])
def test_a_failing_step_stops_the_later_ones(failing):
    calls = []

    def command(step):
        calls.append(step)
        return lc.Result(step, "FAIL" if step == failing else "PASS", 1.0, "boom")

    def server(mode):
        calls.append("server")
        return []

    results = lc.run_all("fixture", command, server)
    assert "server" not in calls
    by_step = {r.step: r for r in results}
    assert by_step[failing].status == "FAIL"
    later = lc.STEPS[lc.STEPS.index(failing) + 1 :]
    assert all(by_step[s].status == "SKIP" and failing in by_step[s].detail for s in later)
    assert lc.exit_code(results) == 1


@pytest.mark.req("SK-2")
def test_server_is_terminated_even_when_the_fetch_fails():
    events = []
    results = run_server(FakeClient(fail=True), events)
    assert events == ["start", "terminated"]
    by_step = {r.step: r for r in results}
    assert by_step["start"].status == "PASS"
    assert by_step["fetch"].status == "FAIL" and "fetch blew up" in by_step["fetch"].detail
    assert by_step["stop"].status == "PASS"
    assert lc.exit_code(lc._skip_rest(results)) == 1


@pytest.mark.req("SK-2")
def test_fetch_checks_the_returned_video():
    events = []
    results = run_server(FakeClient(video_id="SOMETHINGXX"), events)
    fetch = next(r for r in results if r.step == "fetch")
    assert fetch.status == "FAIL" and "LA000000001 not in the result" in fetch.detail
    assert events[-1] == "terminated"


@pytest.mark.req("SK-2")
def test_a_server_process_left_running_fails_the_stop_step(monkeypatch):
    monkeypatch.setattr(lc, "STOP_WAIT_S", 0)
    me = os.getpid()
    results = run_server(FakeClient(), [], table=lambda: {4242: me, 4343: 4242})
    stop = next(r for r in results if r.step == "stop")
    assert stop.status == "FAIL" and "4242" in stop.detail and "4343" in stop.detail


@pytest.mark.req("SK-2")
def test_processes_that_end_pass_the_stop_step():
    me = os.getpid()
    tables = iter([{4242: me, 4343: 4242}, {}])
    results = run_server(FakeClient(), [], table=lambda: next(tables))
    stop = next(r for r in results if r.step == "stop")
    assert stop.status == "PASS" and "2 server processes ended" in stop.detail


@pytest.mark.req("SK-2")
def test_a_server_that_does_not_start_is_reported():
    @contextlib.asynccontextmanager
    async def broken(mode, data_dir, errlog):
        raise OSError("uv not found")
        yield  # pragma: no cover

    results = anyio.run(lambda: lc.server_steps("fixture", broken, lambda: {}))
    assert [(r.step, r.status) for r in results] == [("start", "FAIL")]
    assert "uv not found" in results[0].detail


@pytest.mark.req("SK-2")
def test_live_mode_without_a_key_skips_the_fetch(monkeypatch):
    monkeypatch.delenv("YVI_API_KEY", raising=False)
    events = []
    results = run_server(FakeClient(), events, mode="live")
    fetch = next(r for r in results if r.step == "fetch")
    assert fetch.status == "SKIP" and "YVI_API_KEY" in fetch.detail
    assert lc.exit_code(results) == 0


@pytest.mark.req("SK-2")
def test_run_command_reports_the_tail_of_a_failure():
    def run(cmd, **kwargs):
        assert cmd == ["uv", "sync", "--locked"] and kwargs["cwd"] == lc.ROOT
        return subprocess.CompletedProcess(
            cmd, 2, stdout="line1\nline2\n", stderr="error: lock out of date\n"
        )

    result = lc.run_command("build", run)
    assert result.status == "FAIL" and "lock out of date" in result.detail


@pytest.mark.req("SK-2")
def test_run_command_timeout_is_a_fail():
    def run(cmd, **kwargs):
        raise subprocess.TimeoutExpired(cmd, kwargs["timeout"])

    assert lc.run_command("test", run).status == "FAIL"


@pytest.mark.req("SK-2")
def test_process_table_parses_and_leaves_out_the_lister():
    class Lister:
        pid = 900

        def __init__(self, command, **kwargs):
            self.command = command

        def communicate(self, timeout):
            return "  1    0\n 50    1\n900   50\n901  900\nnoise\n", None

    table = lc.process_table(Lister)
    assert table == {1: 0, 50: 1}


@pytest.mark.req("SK-2")
def test_descendants_walks_the_tree():
    assert lc.descendants({10: 1, 11: 10, 12: 11, 20: 1, 13: 99}, 10) == {11, 12}


@pytest.mark.req("SK-2")
def test_report_table_and_json(monkeypatch, capsys):
    results = [lc.Result("build", "PASS", 1.2), lc.Result("test", "FAIL", 3.0, "2 failed | see log")]
    table = lc.format_table(lc._skip_rest(results), "fixture")
    assert "| step  | result | seconds | detail |" in table
    assert "| build | PASS   |     1.2 |  |" in table
    assert "2 failed / see log" in table  # pipes in details cannot break the table
    assert table.rstrip().endswith("FAIL: test")

    monkeypatch.setattr(lc, "run_all", lambda mode: lc._skip_rest(results))
    assert lc.main(["--json"]) == 1
    data = json.loads(capsys.readouterr().out)
    assert data["ok"] is False and data["mode"] == "fixture"
    assert [r["step"] for r in data["results"]] == list(lc.STEPS)
