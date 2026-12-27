"""Edge cases of ``refresh run`` that the task text states."""

import pytest
import yaml
from typer.testing import CliRunner

from dev_standards.main import app
from dev_standards.refresh import cli as cli_module
from dev_standards.refresh import run as run_module
from dev_standards.refresh.managed import load_managed
from dev_standards.refresh.models import Outcome
from dev_standards.refresh.run import refresh_targets
from dev_standards.workspace.manifest import MANIFEST_NAME
from tests.refresh_helpers import World, git, snapshot


@pytest.fixture
def world(tmp_path):
    return World(tmp_path)


def refresh(world, *targets):
    report = refresh_targets(load_managed(world.register(*targets)), world.library)
    return {r.path.rsplit("/", 1)[-1]: r for r in report.results}


def deselect(world, root):
    """Turn the neo4j module off, which deletes its generated file."""
    path = root / "repo-standards.yaml"
    data = yaml.safe_load(path.read_text())
    data["standards"] = {"modules": []}
    path.write_text(yaml.safe_dump(data))
    world.commit(root)
    git(root, "push", "-q")


def test_a_deletion_is_part_of_the_commit(world):
    repo = world.repo("a", standards={"modules": ["neo4j"]})
    deselect(world, repo)
    result = refresh(world, repo)["a"]
    assert result.outcome is Outcome.UPDATED
    status = git(repo, "show", "--name-status", "--format=", "HEAD").split("\n")
    assert "D\tdocs/standards/neo4j.md" in status
    assert f"M\t{MANIFEST_NAME}" in status
    assert git(repo, "status", "--porcelain") == ""


def test_only_ignored_files_means_no_commit(world):
    ws = world.workspace("w", agents={"enabled": ["claude", "agy"]})
    (ws / ".agents/agy/launch.sh").unlink()
    before = git(ws, "rev-parse", "HEAD")
    result = refresh(world, ws)["w"]
    assert (result.outcome, result.commit) == (Outcome.UPDATED, None)
    assert result.reason == "1 file(s) written, none of them tracked by git"
    assert (ws / ".agents/agy/launch.sh").exists()
    assert git(ws, "rev-parse", "HEAD") == before


def test_ignored_and_tracked_files_together(world):
    ws = world.workspace("w", agents={"enabled": ["claude", "agy"]})
    (ws / ".agents/agy/launch.sh").unlink()
    world.change_standard()
    result = refresh(world, ws)["w"]
    assert (result.outcome, result.reason) == (Outcome.UPDATED, "2 file(s) refreshed")
    assert (ws / ".agents/agy/launch.sh").exists()


def test_a_failing_commit_hook_is_respected(world):
    first, second = world.repo("first"), world.repo("second")
    hook = first / ".git" / "hooks" / "pre-commit"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text("#!/bin/sh\necho rejected by hook >&2\nexit 1\n")
    hook.chmod(0o755)
    before = git(first, "rev-parse", "HEAD")
    world.change_standard()
    results = refresh(world, first, second)
    failed = results["first"]
    assert (failed.outcome, failed.commit) == (Outcome.FAILED, None)
    assert failed.reason.startswith("files written but not committed: ")
    assert "rejected by hook" in failed.reason
    assert git(first, "rev-parse", "HEAD") == before
    assert results["second"].outcome is Outcome.UPDATED
    assert refresh(world, first)["first"].outcome is Outcome.SKIPPED


def test_a_target_that_changed_since_the_plan_is_not_written(world, monkeypatch):
    """Editing the second target during the first one's write must protect it."""
    first, second = world.repo("first"), world.repo("second")
    world.change_standard()
    real = run_module.apply_plan

    def edit_then_apply(root, plan):
        (second / "note.txt").write_text("someone started to work here")
        return real(root, plan)

    monkeypatch.setattr(run_module, "apply_plan", edit_then_apply)
    before = snapshot(second)
    results = refresh(world, first, second)
    assert results["first"].outcome is Outcome.UPDATED
    assert results["second"].outcome is Outcome.SKIPPED
    (second / "note.txt").unlink()
    assert snapshot(second) == before


def test_a_failing_write_is_one_failure(world, monkeypatch):
    first, second = world.repo("first"), world.repo("second")
    world.change_standard()
    real = run_module.apply_plan

    def broken(root, plan):
        if root.name == "first":
            raise OSError("disk full")
        return real(root, plan)

    monkeypatch.setattr(run_module, "apply_plan", broken)
    results = refresh(world, first, second)
    assert results["first"].outcome is Outcome.FAILED
    assert results["first"].reason == "files written but not committed: disk full"
    assert results["second"].outcome is Outcome.UPDATED


def test_other_branches_and_tags_are_not_pushed(world):
    repo = world.repo("a")
    git(repo, "branch", "mine")
    git(repo, "tag", "v1")
    git(repo, "config", "push.default", "matching")
    world.change_standard()
    assert refresh(world, repo)["a"].pushed is True
    refs = git(world.remote(repo), "for-each-ref", "--format=%(refname)")
    assert refs == "refs/heads/develop"


def test_a_file_staged_in_the_meantime_stays_out_of_the_commit(world, monkeypatch):
    repo = world.repo("a")
    world.change_standard()
    real = run_module.apply_plan

    def apply_then_stage(root, plan):
        changed = real(root, plan)
        (root / "mine.txt").write_text("mine")
        git(root, "add", "mine.txt")
        return changed

    monkeypatch.setattr(run_module, "apply_plan", apply_then_stage)
    result = refresh(world, repo)["a"]
    assert result.reason == "2 file(s) refreshed and pushed"
    assert git(repo, "status", "--porcelain") == "A  mine.txt"


def test_dev_standards_changing_after_the_plan_is_exit_code_2(world, monkeypatch):
    repo = world.repo("a")
    world.change_standard()
    world.register(repo)
    real = cli_module.check_targets

    def check_then_edit(managed, library):
        report = real(managed, library)
        (world.standards / "wip.txt").write_text("x")
        return report

    monkeypatch.setattr(cli_module, "check_targets", check_then_edit)
    before = snapshot(repo)
    args = ["refresh", "run", "--yes", "--managed", str(world.managed)]
    result = CliRunner().invoke(app, [*args, "--standards-dir", str(world.library)])
    assert result.exit_code == 2
    assert "not ready for a refresh" in result.output
    assert snapshot(repo) == before
