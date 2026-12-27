"""The stored refresh report and ``dev-standards refresh report``."""

import json
from datetime import UTC, datetime

import pytest
from typer.testing import CliRunner

from dev_standards.main import app
from dev_standards.refresh.models import Outcome, RefreshReport, TargetResult
from dev_standards.refresh.store import StoreError, load_store, report_path, save
from tests.refresh_helpers import World, git

T1, T2, T3 = (datetime(2026, 12, d, 23, 30, tzinfo=UTC) for d in (1, 2, 3))


@pytest.fixture
def world(tmp_path):
    return World(tmp_path)


def run(world, command, *extra):
    args = ["refresh", command, "--managed", str(world.managed), *extra]
    if command != "report":
        args += ["--standards-dir", str(world.library)]
    return CliRunner().invoke(app, args)


def report(action, revision="r1", **outcomes):
    results = [
        TargetResult(path=f"/t/{name}", name=name, outcome=outcome)
        for name, outcome in outcomes.items()
    ]
    return RefreshReport(action=action, standards_revision=revision, results=results)


def test_history_of_a_target(tmp_path):
    path = tmp_path / "refresh-report.json"
    assert load_store(path) is None
    save(path, report("check", a=Outcome.CURRENT, b=Outcome.FAILED), T1, T1)
    store = save(path, report("check", "r2", a=Outcome.STALE, b=Outcome.STALE), T2, T2)
    assert load_store(path) == store
    a, b = store.targets["/t/a"], store.targets["/t/b"]
    assert (a.last_seen, a.last_current, a.last_current_revision) == (T2, T1, "r1")
    assert (b.last_seen, b.last_current, b.last_current_revision) == (T2, None, None)

    store = save(path, report("run", "r2", a=Outcome.UPDATED), T2, T3)
    assert store.targets.keys() == {"/t/a"}
    assert store.targets["/t/a"].last_current == T3
    assert store.targets["/t/a"].last_current_revision == "r2"
    assert (store.last_run.started_at, store.last_run.finished_at) == (T2, T3)
    assert store.last_check.report.results[0].outcome is Outcome.STALE
    assert [p.name for p in tmp_path.iterdir()] == ["refresh-report.json"]


def test_a_broken_file_is_kept_aside(tmp_path):
    path = tmp_path / "refresh-report.json"
    path.write_text("{")
    with pytest.raises(StoreError, match="refresh-report.json"):
        load_store(path)
    save(path, report("check", a=Outcome.CURRENT), T1, T1)
    assert load_store(path).last_check is not None
    assert (tmp_path / "refresh-report.json.bad").read_text() == "{"


def test_check_and_run_are_stored(world):
    repo = world.repo("a")
    world.register(repo)
    path = report_path(world.managed)
    assert path == world.managed.parent / "refresh-report.json"
    world.change_standard()
    assert run(world, "run", "--dry-run").exit_code == 1
    assert not path.exists()

    assert run(world, "check").exit_code == 1
    store = load_store(path)
    assert store.last_check.report.results[0].outcome is Outcome.STALE
    assert store.last_run is None
    assert store.last_check.started_at <= store.last_check.finished_at
    assert store.last_check.started_at.tzinfo is not None

    assert run(world, "run", "--yes").exit_code == 0
    store = load_store(path)
    result = store.last_run.report.results[0]
    assert (result.outcome, result.pushed) == (Outcome.UPDATED, True)
    assert result.commit == git(repo, "rev-parse", "HEAD")
    assert store.last_check is not None

    assert run(world, "run", "--yes").exit_code == 0  # nothing is stale now
    store = load_store(path)
    assert store.last_run.report.action == "run"
    assert store.last_run.report.results[0].outcome is Outcome.CURRENT
    assert git(repo, "status", "--porcelain") == ""


def test_the_report_as_text(world, caplog):
    world.register(world.repo("a"), world.tmp / "gone")
    run(world, "check")
    world.managed.unlink()  # the report does not need the list
    caplog.clear()
    with caplog.at_level("INFO"):
        result = run(world, "report")
    assert result.exit_code == 0, result.output
    assert "Last check: 20" in result.output
    assert "Last run" not in result.output
    assert "a: last up to date 20" in result.output
    assert "gone: never seen up to date" in result.output
    assert "SUMMARY action=refresh-report targets=2 never_current=1" in caplog.messages


def test_the_report_as_json(world):
    world.register(world.repo("a"))
    run(world, "check")
    result = run(world, "report", "--format", "json")
    assert result.exit_code == 0
    data = json.loads(result.stdout)
    assert data == json.loads(report_path(world.managed).read_text())
    assert data["last_check"]["report"]["results"][0]["outcome"] == "CURRENT"


def test_no_report_yet(world):
    result = run(world, "report")
    assert result.exit_code == 2
    assert "No refresh has been recorded yet" in result.output
