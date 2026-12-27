"""Edge cases of the stored refresh report that the task text states."""

import os
from datetime import UTC, datetime

import pytest
from typer.testing import CliRunner

from dev_standards.main import app
from dev_standards.refresh.models import Outcome, RefreshReport, TargetResult
from dev_standards.refresh.store import StoreError, load_store, report_path, save
from tests.refresh_helpers import World

NOW = datetime(2026, 12, 1, tzinfo=UTC)


@pytest.fixture
def world(tmp_path):
    return World(tmp_path)


def run(world, command, *extra, answer=None):
    args = ["refresh", command, "--managed", str(world.managed), *extra]
    if command != "report":
        args += ["--standards-dir", str(world.library)]
    return CliRunner().invoke(app, args, input=answer)


def report():
    result = TargetResult(path="/t/a", name="a", outcome=Outcome.CURRENT)
    return RefreshReport(action="check", standards_revision=None, results=[result])


def test_a_failed_write_keeps_the_old_file(tmp_path, monkeypatch):
    path = tmp_path / "refresh-report.json"
    save(path, report(), NOW, NOW)
    before = path.read_bytes()

    def broken(*args, **kwargs):
        raise OSError("no space")

    monkeypatch.setattr(os, "replace", broken)
    with pytest.raises(StoreError):
        save(path, report(), NOW, NOW)
    assert path.read_bytes() == before
    assert [p.name for p in tmp_path.iterdir()] == ["refresh-report.json"]


def test_a_report_that_cannot_be_saved_changes_nothing_else(world, caplog):
    world.register(world.repo("a"))
    report_path(world.managed).mkdir()  # a folder where the file should be
    (report_path(world.managed) / "x").write_text("x")
    (world.managed.parent / "refresh-report.json.bad").mkdir()
    (world.managed.parent / "refresh-report.json.bad" / "y").write_text("y")
    with caplog.at_level("WARNING"):
        result = run(world, "check")
    assert result.exit_code == 0, result.output
    assert any(r.levelname == "WARNING" for r in caplog.records)


def test_no_and_not_ready_save_nothing(world):
    world.register(world.repo("a"))
    world.change_standard()
    assert run(world, "run", answer="n\n").exit_code == 1
    (world.standards / "wip").write_text("x")
    assert run(world, "run", "--yes").exit_code == 2
    assert not report_path(world.managed).exists()


def test_unknown_versions_and_keys_are_refused(tmp_path):
    path = tmp_path / "refresh-report.json"
    for text in ('{"schema_version": 2}', '{"schema_version": 1, "extra": 1}', "[]"):
        path.write_text(text)
        with pytest.raises(StoreError):
            load_store(path)


def test_a_broken_report_file_is_exit_code_2(world):
    report_path(world.managed).write_text("{")
    assert run(world, "report").exit_code == 2
    assert run(world, "report", "--format", "json").exit_code == 2
    assert report_path(world.managed).read_text() == "{"


def test_an_error_with_square_brackets_is_shown_whole(world):
    report_path(world.managed).write_text('{"schema_version": 1, "extra": 1}')
    result = run(world, "report")
    assert result.exit_code == 2
    assert "[type=extra_forbidden" in " ".join(result.output.split())
