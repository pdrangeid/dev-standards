"""``dev-standards refresh run``: write, commit and push what is safe, and no more."""

import json

import pytest
from typer.testing import CliRunner

from dev_standards.main import app
from dev_standards.refresh.managed import load_managed
from dev_standards.refresh.models import Outcome
from dev_standards.refresh.run import NotReady, refresh_targets
from dev_standards.workspace.manifest import MANIFEST_NAME
from tests.refresh_helpers import OUTPUT, World, git, snapshot


@pytest.fixture
def world(tmp_path):
    return World(tmp_path)


def refresh(world, *targets):
    """Results by folder name."""
    report = refresh_targets(load_managed(world.register(*targets)), world.library)
    return {r.path.rsplit("/", 1)[-1]: r for r in report.results}


def run(world, *extra, answer=None):
    args = ["refresh", "run", "--managed", str(world.managed)]
    args += ["--standards-dir", str(world.library), *extra]
    result = CliRunner().invoke(app, args, input=answer)
    return result.exit_code, " ".join(result.output.split())


def head(root):
    return git(root, "rev-parse", "HEAD")


def origin(world, root):
    return git(world.remote(root), "rev-parse", "refs/heads/develop")


def files_in_head(root):
    out = git(root, "show", "--name-only", "--format=", "HEAD")
    return sorted(out.splitlines())


def test_a_stale_repo_is_committed_and_pushed(world):
    repo = world.repo("a")
    before = head(repo)
    world.change_standard()
    result = refresh(world, repo)["a"]
    assert (result.outcome, result.pushed) == (Outcome.UPDATED, True)
    assert result.reason == "2 file(s) refreshed and pushed"
    assert result.commit == head(repo) == origin(world, repo)
    assert git(repo, "rev-parse", "HEAD~1") == before
    assert files_in_head(repo) == sorted([MANIFEST_NAME, OUTPUT])
    assert git(repo, "status", "--porcelain") == ""
    assert "One more rule." in (repo / OUTPUT).read_text()
    message = git(repo, "log", "-1", "--format=%B")
    assert message.splitlines()[0] == "chore: refresh generated standards"
    assert f"dev-standards@{head(world.standards)}." in message


def test_a_second_run_changes_nothing(world):
    repo, ws = world.repo("a"), world.workspace("w")
    world.change_standard()
    refresh(world, repo, ws)
    before = snapshot(repo), snapshot(ws), snapshot(world.remote(repo))
    results = refresh(world, repo, ws)
    assert {r.outcome for r in results.values()} == {Outcome.CURRENT}
    assert {r.commit for r in results.values()} == {None}
    assert (snapshot(repo), snapshot(ws), snapshot(world.remote(repo))) == before


def test_a_workspace_is_committed_but_never_pushed(world):
    ws = world.workspace("w", branch="master")
    bare = world.tmp / "ws.git"
    git(world.tmp, "init", "-q", "--bare", str(bare))
    git(ws, "remote", "add", "origin", str(bare))
    world.change_standard()
    result = refresh(world, ws)["w"]
    assert (result.outcome, result.pushed) == (Outcome.UPDATED, False)
    assert result.reason == "2 file(s) refreshed"
    assert result.commit == head(ws)
    assert git(bare, "for-each-ref") == ""


def test_what_is_not_stale_is_left_alone(world):
    edited, dirty, ahead, branch, other = (
        world.repo(n) for n in ("edited", "dirty", "ahead", "branch", "other")
    )
    path = edited / OUTPUT
    path.write_text(path.read_text() + "\nmine\n")
    world.commit(edited)
    git(edited, "push", "-q")
    (dirty / "note.txt").write_text("mine")
    (ahead / "x.txt").write_text("x")
    world.commit(ahead)
    git(branch, "switch", "-q", "-c", "feature/x")
    world.change_standard()
    everything = (edited, dirty, ahead, branch, other)
    before = [snapshot(r) for r in everything]
    off = {"path": str(world.repo("off")), "enabled": False}
    results = refresh(world, edited, dirty, ahead, branch, off)  # not `other`
    assert [snapshot(r) for r in everything] == before
    assert {n: r.outcome.value for n, r in results.items()} == {
        "edited": "REVIEW_REQUIRED",
        "dirty": "SKIPPED",
        "ahead": "SKIPPED",
        "branch": "SKIPPED",
        "off": "SKIPPED",
    }


def test_a_rejected_push_keeps_the_commit(world):
    first, second = world.repo("first"), world.repo("second")
    hook = world.remote(first) / "hooks" / "pre-receive"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text("#!/bin/sh\necho no thanks >&2\nexit 1\n")
    hook.chmod(0o755)
    before = origin(world, first)
    world.change_standard()
    results = refresh(world, first, second)
    failed = results["first"]
    assert (failed.outcome, failed.pushed) == (Outcome.FAILED, False)
    assert failed.reason.startswith("committed but not pushed: ")
    assert failed.commit == head(first) != before
    assert origin(world, first) == before
    assert results["second"].outcome is Outcome.UPDATED

    again = refresh(world, first)["first"]
    assert (again.outcome, again.reason) == (Outcome.SKIPPED, "1 unpushed commit(s)")


def test_an_ineligible_dev_standards_checkout_stops_the_run(world):
    repo = world.repo("a")
    world.change_standard()
    (world.standards / "wip.txt").write_text("x")
    before = snapshot(world.tmp / "develop")
    managed = load_managed(world.register(repo))
    with pytest.raises(NotReady, match="uncommitted"):
        refresh_targets(managed, world.library)
    code, out = run(world, "--yes")
    assert code == 2
    assert "not ready for a refresh: 1 uncommitted change(s)" in out
    assert run(world, "--dry-run")[0] == 2
    assert snapshot(world.tmp / "develop") == before


def test_dev_standards_itself_is_refreshed_last(world):
    (world.standards / "repo-standards.yaml").write_text("name: dev-standards\n")
    world.generate(world.standards)
    world.commit(world.standards)
    git(world.standards, "push", "-q")
    repo = world.repo("a")
    world.change_standard()
    revision = head(world.standards)
    results = refresh(world, world.standards, repo)
    assert list(results) == ["a", "dev-standards"]
    assert {r.outcome for r in results.values()} == {Outcome.UPDATED}
    for root in (repo, world.standards):
        assert revision in git(root, "log", "-1", "--format=%B")


def test_the_command_asks_first(world):
    repo = world.repo("a")
    world.change_standard()
    world.register(repo)
    before = snapshot(repo)
    code, out = run(world, "--dry-run")
    assert code == 1 and "Dry run: nothing was written." in out and OUTPUT in out
    code, out = run(world, answer="n\n")
    assert code == 1 and "Nothing was written." in out
    assert snapshot(repo) == before
    code, out = run(world, answer="y\n")
    assert code == 0
    assert "Refresh 1 folder(s), commit, and push the repos?" in out
    assert head(repo)[:7] in out and head(repo) == origin(world, repo)
    code, out = run(world)  # nothing left to do, so no question
    assert code == 0 and "Refresh 1 folder" not in out


def test_one_summary_line(world, caplog):
    world.register(world.repo("a"), world.tmp / "gone")
    world.change_standard()
    summary = (
        "SUMMARY action=refresh-run targets=2 current=0 stale={} updated={} "
        "review_required=0 skipped=1 failed=0"
    )
    for option, counts in (("--dry-run", (1, 0)), ("--yes", (0, 1))):
        caplog.clear()
        with caplog.at_level("INFO"):
            assert run(world, option)[0] == 1
        found = [m for m in caplog.messages if m.startswith("SUMMARY")]
        assert found == [summary.format(*counts)]


def test_a_version_1_manifest_is_not_refreshed(world):
    repo = world.repo("a")
    manifest = json.loads((repo / MANIFEST_NAME).read_text())
    del manifest["outputs"]
    (repo / MANIFEST_NAME).write_text(json.dumps(manifest | {"version": 1}))
    world.commit(repo)
    git(repo, "push", "-q")
    world.change_standard()
    before = snapshot(repo)
    assert refresh(world, repo)["a"].outcome is Outcome.REVIEW_REQUIRED
    assert snapshot(repo) == before
