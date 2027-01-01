"""Edge cases of the selection that the task text describes."""

import subprocess

import pytest
from dev_standards.workspace.selection import chosen_standards, repo_matches

from dev_standards.conformance.checks import _standards
from dev_standards.standards.library import default_root, load_library
from dev_standards.standards.preview import State, preview_repo
from dev_standards.workspace.models import WorkspaceError, load_target
from dev_standards.workspace.render import plan_render

ROOT = default_root()


def make(root, files, extra="", git=True):
    root.mkdir()
    config = (
        f"name: r\ndescription: ''\nstandards:\n  base: python\n  {extra}\n"
        "agents:\n  enabled: [claude]\n"
    )
    for name, text in {"repo-standards.yaml": config, **files}.items():
        (root / name).write_text(text)
    if git:
        subprocess.run(["git", "init", "-q"], cwd=root, check=True)
        subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    return root


def chosen(root):
    ws = load_target(root)
    return [s.meta.id for s in chosen_standards(ws, root, ROOT, ws.agents.enabled)]


def test_order_is_that_of_the_library(tmp_path):
    found = chosen(make(tmp_path / "r", {"a.sh": "x\n", "b.cypher": "x\n"}))
    order = [s.meta.id for s in load_library(ROOT)]
    assert found == [i for i in order if i in found]
    assert {"std-neo4j", "std-graph-write-policy"} <= set(found)


def test_a_broken_git_repo_is_an_error_and_not_an_empty_list(tmp_path):
    root = make(tmp_path / "r", {"a.sh": "x\n"}, git=False)
    (root / ".git").write_text("gitdir: /nowhere\n")
    with pytest.raises(WorkspaceError):
        plan_render(load_target(root), root, ROOT)
    (result,) = _standards(load_target(root), root, ROOT)
    assert result.check_id == "standards.library"


def test_unknown_exclude_fails_validate_and_generate(tmp_path):
    extra = "exclude: [{standard: std-nope, reason: a}]"
    root = make(tmp_path / "r", {}, extra)
    with pytest.raises(WorkspaceError, match="std-nope"):
        plan_render(load_target(root), root, ROOT)
    (result,) = _standards(load_target(root), root, ROOT)
    assert "std-nope" in result.message


def test_exclude_a_bootstrap_standard(tmp_path):
    extra = "exclude: [{standard: std-delegate-coding, reason: a}]"
    root = make(tmp_path / "r", {"a.py": "x = 1\n"}, extra)
    text = plan_render(load_target(root), root, ROOT)["AGENTS.md"]
    assert "### Delegate code-writing" not in text


def test_a_workspace_has_no_matches(tmp_path):
    (tmp_path / "workspace.yaml").write_text("")

    class Workspace:
        is_repo = False

    (tmp_path / ".git").mkdir()
    assert repo_matches(Workspace(), tmp_path, ROOT) == []


def test_preview_of_excluded_standards(tmp_path):
    extra = (
        "exclude: [{standard: std-python-cli, reason: a},"
        " {standard: std-infra-ops, reason: b}]"
    )
    rows = {r.standard: r for r in preview_repo(ROOT, make(tmp_path / "r", {}, extra))}
    assert rows["std-python-cli"].state is State.excluded
    assert rows["std-python-cli"].file is None
    assert "std-infra-ops" not in rows
