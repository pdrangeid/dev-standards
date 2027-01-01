"""Edge cases of ``refresh check`` that the task text states."""

import json

import pytest

from dev_standards.adapters import ADAPTERS
from dev_standards.refresh import check as check_module
from dev_standards.refresh.check import check_targets
from dev_standards.refresh.git_state import GitError, ineligible, revision
from dev_standards.refresh.managed import ManagedError, load_managed
from dev_standards.refresh.models import Outcome
from dev_standards.workspace.generate import compile_target, load_target
from tests.refresh_helpers import World, git, snapshot


@pytest.fixture
def world(tmp_path):
    return World(tmp_path)


def report(world, *targets):
    return check_targets(load_managed(world.register(*targets)), world.library)


def test_inherited_git_variables_are_ignored(world, monkeypatch):
    clean, dirty = world.repo("clean"), world.repo("dirty")
    (dirty / "x").write_text("x")
    monkeypatch.setenv("GIT_DIR", str(clean / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(clean))
    assert ineligible(dirty, is_repo=True) == "1 uncommitted change(s)"


def test_a_stale_remote_ref_is_not_trusted(world):
    repo = world.repo("a")
    other = world.tmp / "other"
    git(world.tmp, "clone", "-q", str(world.remote(repo)), str(other))
    (other / "x").write_text("x")
    world.commit(other)
    git(other, "push", "-q")
    before = snapshot(repo)
    assert ineligible(repo, is_repo=True) == "behind or diverged from origin/develop"
    assert snapshot(repo) == before


def test_remote_problems(world):
    none, empty, broken = (world.repo(n) for n in ("none", "empty", "broken"))
    git(none, "remote", "remove", "origin")
    git(empty, "push", "-q", "origin", "develop:other")
    git(world.remote(empty), "update-ref", "-d", "refs/heads/develop")
    git(broken, "remote", "set-url", "origin", str(world.tmp / "no-such.git"))
    assert ineligible(none, is_repo=True) == "no remote named origin"
    assert ineligible(empty, is_repo=True) == "origin has no develop branch"
    with pytest.raises(GitError):
        ineligible(broken, is_repo=True)
    result = report(world, broken).results[0]
    assert result.outcome is Outcome.FAILED and result.reason


def test_places_that_are_not_a_top_folder(world):
    repo = world.repo("a")
    (repo / "sub").mkdir()
    plain = world.tmp / "plain"
    plain.mkdir()
    for path in (repo / "sub", plain):
        text = "not the top folder of a git repository"
        assert ineligible(path, is_repo=True) == text
    assert revision(plain) is None
    assert revision(repo) == git(repo, "rev-parse", "HEAD")


def test_detached_head_and_workspace_branches(world):
    repo, ws = world.repo("a"), world.workspace("w")
    git(repo, "checkout", "-q", "--detach")
    assert ineligible(repo, is_repo=True) == "detached HEAD, not on develop"
    git(ws, "switch", "-q", "-c", "main")
    expected = "on branch main, not develop or master"
    assert ineligible(ws, is_repo=False) == expected


def test_agy_files_need_a_person_but_merged_files_do_not(world):
    ws = world.workspace("w", agents={"enabled": ["claude", "agy", "copilot"]})
    target = load_target(ws)
    merged = {
        rel
        for rel in compile_target(ws, None, world.library)[3]
        if any(a.owns(rel) and a.merges(rel, target) for a in ADAPTERS.values())
    }
    assert ".claude/settings.json" in merged and "w.code-workspace" in merged
    assert "CLAUDE.md" not in merged
    assert not any(rel.startswith(".agents/") for rel in merged)

    launcher = ws / ".agents/agy/launch.sh"
    launcher.write_text(launcher.read_text() + "# mine\n")
    git(ws, "add", "-A")
    result = report(world, ws).results[0]
    assert result.outcome is Outcome.REVIEW_REQUIRED
    assert result.reason == ".agents/agy/launch.sh: no recorded hash for this file"


def test_an_unexpected_exception_is_one_failure(world, monkeypatch):
    bad, good = world.repo("bad"), world.repo("good")
    real = check_module.drift_of

    def broken(ws, root, library, plan):
        if root.name == "bad":
            raise RuntimeError
        return real(ws, root, library, plan)

    monkeypatch.setattr(check_module, "drift_of", broken)
    first, second = report(world, bad, good).results
    assert first.outcome is Outcome.FAILED and first.reason
    assert second.outcome is Outcome.CURRENT


def test_the_report_is_plain_data(world):
    result = report(world, world.repo("a"), world.tmp / "gone")
    assert result.exit_code == 1
    assert result.counts() == {
        "current": 1,
        "stale": 0,
        "updated": 0,
        "review_required": 0,
        "skipped": 1,
        "failed": 0,
    }
    assert result.standards_problem is None
    assert result.standards_revision == git(world.standards, "rev-parse", "HEAD")
    data = json.loads(result.model_dump_json())
    assert [r["outcome"] for r in data["results"]] == ["CURRENT", "SKIPPED"]


@pytest.mark.parametrize(
    "content",
    [b"\xff\xfe", b"schema_version: 1\ntargets: [{path: ~no-such-user-here/a}]"],
)
def test_unreadable_text_and_unknown_home(world, content):
    world.managed.write_bytes(content)
    with pytest.raises(ManagedError, match="managed.yaml"):
        load_managed(world.managed)
