"""``dev-standards refresh check``: one outcome per managed target, and no writes."""

import json
import shutil

import pytest
from typer.testing import CliRunner

from dev_standards.main import app
from dev_standards.refresh.check import check_targets
from dev_standards.refresh.git_state import ineligible
from dev_standards.refresh.managed import ManagedError, load_managed, managed_path
from dev_standards.refresh.models import Outcome
from dev_standards.workspace.manifest import MANIFEST_NAME
from tests.refresh_helpers import OUTPUT, World, git, snapshot


@pytest.fixture
def world(tmp_path):
    return World(tmp_path)


def check(world, *targets):
    """Results by folder name."""
    report = check_targets(load_managed(world.register(*targets)), world.library)
    return {r.path.rsplit("/", 1)[-1]: r for r in report.results}


def run(world, *extra):
    args = ["refresh", "check", "--managed", str(world.managed)]
    args += ["--standards-dir", str(world.library), *extra]
    result = CliRunner().invoke(app, args, env={"COLUMNS": "250"})
    return result.exit_code, " ".join(result.output.split())


# --- The managed list


def test_the_list_is_loaded(world, tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    world.managed.write_text(
        "schema_version: 1\ntargets:\n"
        "  - {path: ~/develop/a}\n"
        f"  - {{path: {tmp_path}/b, enabled: false}}\n"
    )
    a, b = load_managed(world.managed).targets
    assert (a.path, a.enabled) == (tmp_path / "develop" / "a", True)
    assert (b.path, b.enabled) == (tmp_path / "b", False)


@pytest.mark.parametrize(
    "text",
    [
        "targets: [",
        "- a",
        "schema_version: 2\ntargets: [{path: /a}]",
        "schema_version: 1\ntargets: []",
        "schema_version: 1\ntargets: [{path: develop/a}]",
        "schema_version: 1\ntargets: [{path: /a, branch: main}]",
        "schema_version: 1\ntargets: [{path: /a}, {path: /b/../a}]",
    ],
)
def test_a_bad_list_is_refused(world, text):
    world.managed.write_text(text)
    with pytest.raises(ManagedError, match="managed.yaml"):
        load_managed(world.managed)


def test_the_list_lives_in_the_hub(world, monkeypatch):
    monkeypatch.setenv("DEV_STANDARDS_REGISTRY_HUB", str(world.managed.parent))
    assert managed_path(None) == world.managed
    with pytest.raises(ManagedError, match="managed.yaml"):
        load_managed(managed_path(None))


# --- Outcomes


def test_current_and_stale(world):
    repo, ws = world.repo("a"), world.workspace("w", branch="master")
    results = check(world, repo, ws)
    assert [r.outcome for r in results.values()] == [Outcome.CURRENT] * 2
    assert [r.kind for r in results.values()] == ["repo", "workspace"]

    world.change_standard()
    results = check(world, repo, ws)
    for r in results.values():
        assert (r.outcome, r.reason) == (Outcome.STALE, "1 file(s) to refresh")
        assert [(c.path, c.kind) for c in r.changes] == [(OUTPUT, "modified")]


def test_check_writes_nothing(world):
    repo, ws = world.repo("a"), world.workspace("w")
    world.change_standard()
    # Same content, new mtime: a plain ``git status`` would rewrite the index.
    (repo / "AGENTS.md").touch()
    world.register(repo, ws)
    places = [world.tmp / n for n in ("develop", "workspaces", "src", "remotes")]
    before = [snapshot(p) for p in places]
    run(world)
    assert [snapshot(p) for p in places] == before


@pytest.mark.parametrize("source_changed", [True, False])
def test_a_hand_edit_needs_a_review(world, source_changed):
    repo = world.repo("a")
    path = repo / OUTPUT
    path.write_text(path.read_text() + "\nmine\n")
    world.commit(repo)
    git(repo, "push", "-q")
    if source_changed:
        world.change_standard()
    result = check(world, repo)["a"]
    assert result.outcome is Outcome.REVIEW_REQUIRED
    assert result.reason == f"{OUTPUT}: edited by hand since the last generate"


def test_without_output_hashes_a_person_looks(world):
    old, none = world.repo("old"), world.repo("none")
    manifest = json.loads((old / MANIFEST_NAME).read_text())
    del manifest["outputs"]
    (old / MANIFEST_NAME).write_text(json.dumps(manifest | {"version": 1}))
    (none / MANIFEST_NAME).unlink()
    for repo in (old, none):
        world.commit(repo)
        git(repo, "push", "-q")
    assert {r.outcome for r in check(world, old, none).values()} == {Outcome.CURRENT}

    world.change_standard()
    results = check(world, old, none)
    assert {r.outcome for r in results.values()} == {Outcome.REVIEW_REQUIRED}
    assert "manifest version 1 has no output hashes" in results["old"].reason
    assert "no manifest" in results["none"].reason


def test_a_merged_file_needs_no_review(world):
    repo = world.repo("a")
    (repo / ".claude/settings.json").write_text('{"model": "mine"}\n')
    world.commit(repo)
    git(repo, "push", "-q")
    result = check(world, repo)["a"]
    assert result.outcome is Outcome.STALE
    assert [c.path for c in result.changes] == [".claude/settings.json"]


def test_targets_that_are_not_ready(world):
    names = ["dirty", "branch", "ahead", "behind"]
    dirty, branch, ahead, behind = (world.repo(n) for n in names)
    (dirty / "note.txt").write_text("untracked")
    git(branch, "switch", "-q", "-c", "feature/x")
    for repo in (ahead, behind):
        (repo / "x.txt").write_text("x")
        world.commit(repo)
    git(behind, "push", "-q")
    git(behind, "reset", "-q", "--hard", "HEAD~1")
    off = {"path": str(world.tmp / "nowhere"), "enabled": False}
    results = check(world, dirty, branch, ahead, behind, world.tmp / "gone", off)
    assert {r.outcome for r in results.values()} == {Outcome.SKIPPED}
    assert {n: r.reason for n, r in results.items()} == {
        "dirty": "1 uncommitted change(s)",
        "branch": "on branch feature/x, not develop",
        "ahead": "1 unpushed commit(s)",
        "behind": "behind or diverged from origin/develop",
        "gone": "folder not found",
        "nowhere": "disabled in the managed list",
    }


def test_one_failure_does_not_stop_the_run(world):
    bad, big, good = world.repo("bad"), world.repo("big"), world.repo("good")
    (bad / "repo-standards.yaml").unlink()
    text = (big / "AGENTS.md").read_text()
    (big / "AGENTS.md").write_text(text + "words " * 5000)
    world.commit(big)
    git(big, "push", "-q")
    results = check(world, bad, big, good)
    assert [r.outcome.value for r in results.values()] == [
        "FAILED",
        "FAILED",
        "CURRENT",
    ]
    assert "repo-standards.yaml" in results["bad"].reason
    assert "bytes" in results["big"].reason


def test_dev_standards_itself_goes_last(world):
    shutil.copy(world.repo("tmp") / "repo-standards.yaml", world.standards)
    world.generate(world.standards)
    world.commit(world.standards)
    git(world.standards, "push", "-q")
    results = check(world, world.standards, world.repo("a"))
    assert list(results) == ["a", "dev-standards"]
    assert results["dev-standards"].outcome is Outcome.CURRENT


# --- The command


def test_command_output_and_exit_codes(world):
    a, b = world.repo("a"), world.repo("b")
    world.register(a, {"path": str(b), "enabled": False})
    code, out = run(world)
    assert code == 0
    world.change_standard()
    code, out = run(world)
    assert code == 1
    assert "STALE" in out and OUTPUT in out
    assert "not ready for a refresh" not in out


def test_the_summary_line(world, caplog):
    world.register(world.repo("a"), world.tmp / "gone")
    with caplog.at_level("INFO"):
        run(world)
    assert (
        "SUMMARY action=refresh-check targets=2 current=1 stale=0 updated=0 "
        "review_required=0 skipped=1 failed=0"
    ) in caplog.messages


def test_a_run_that_cannot_start(world):
    assert run(world)[0] == 2
    world.register(world.tmp)
    args = ["refresh", "check", "--managed", str(world.managed)]
    args += ["--standards-dir", str(world.tmp / "nothing")]
    assert CliRunner().invoke(app, args).exit_code == 2


def test_a_warning_when_dev_standards_is_not_ready(world):
    world.register(world.repo("a"))
    git(world.standards, "switch", "-q", "-c", "feature/y")
    code, out = run(world)
    assert code == 0
    assert "not ready for a refresh: on branch feature/y, not develop" in out


def test_ineligible_is_none_when_ready(world):
    assert ineligible(world.repo("a"), is_repo=True) is None
    assert ineligible(world.workspace("w"), is_repo=False) is None
