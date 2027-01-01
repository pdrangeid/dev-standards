"""Which standards a repo gets: its config, plus what its files ask for."""

import subprocess

import pytest
from pydantic import ValidationError

from dev_standards.conformance.checks import _standards
from dev_standards.standards.library import default_root
from dev_standards.standards.models import StandardsError
from dev_standards.standards.preview import State, preview_repo
from dev_standards.workspace.models import Standards, load_target
from dev_standards.workspace.render import (
    apply_plan,
    diff_plan,
    drift_of,
    plan_render,
)
from dev_standards.workspace.selection import chosen_standards, repo_matches

ROOT = default_root()
SHELL = "docs/standards/ops-shell.md"
EXCLUDE = "exclude: [{standard: std-ops-shell, reason: Vendored}]"


def write(root, files):
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)


def add(root, files):
    write(root, files)
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)


@pytest.fixture
def repo(tmp_path):
    def make(files, extra="", git=True):
        root = tmp_path / "r"
        config = (
            "name: r\ndescription: ''\nstandards:\n  base: python\n"
            f"  {extra}\nagents:\n  enabled: [claude]\n"
        )
        write(root, {"repo-standards.yaml": config, **files})
        if git:
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            subprocess.run(["git", "add", "-A"], cwd=root, check=True)
        return root

    return make


def ids(root):
    ws = load_target(root)
    return [s.meta.id for s in chosen_standards(ws, root, ROOT, ws.agents.enabled)]


def generate(root):
    return apply_plan(root, plan_render(load_target(root), root, ROOT))


def test_files_add_a_standard(repo):
    assert "std-ops-shell" not in ids(repo({"a.py": "x = 1\n"}))


def test_a_script_adds_the_shell_standard(repo):
    found = ids(repo({"run.sh": "echo\n"}))
    assert "std-ops-shell" in found
    assert "std-python-tooling" in found  # the base keeps what it gave
    assert len(found) == len(set(found))


def test_exclude_wins_over_files_and_config(repo):
    extra = (
        "exclude: [{standard: std-ops-shell, reason: a},"
        " {standard: std-python-cli, reason: b}]"
    )
    found = ids(repo({"run.sh": "echo\n"}, extra))
    assert "std-ops-shell" not in found and "std-python-cli" not in found


def test_unknown_excluded_standard(repo):
    root = repo({}, "exclude: [{standard: std-nope, reason: a}]")
    with pytest.raises(StandardsError, match="(?s)exclude.*std-nope|std-nope.*exclude"):
        ids(root)


@pytest.mark.parametrize(
    "exclude",
    [
        [{"standard": "std-x"}],
        [{"standard": "std-x", "reason": " "}],
        [{"standard": "std-x", "reason": "a", "until": "b"}],
        [{"standard": "std-x", "reason": "a"}, {"standard": "std-x", "reason": "b"}],
    ],
)
def test_invalid_exclude(exclude):
    with pytest.raises(ValidationError):
        Standards.model_validate({"exclude": exclude})


def test_without_git_only_the_config_counts(repo):
    root = repo({"run.sh": "echo\n"}, git=False)
    assert repo_matches(load_target(root), root, ROOT) == []
    assert "std-ops-shell" not in ids(root)


def test_generate_writes_it_and_check_agrees(repo):
    root = repo({"run.sh": "echo\n"})
    assert SHELL in generate(root)
    assert "ops-shell.md" in (root / "AGENTS.md").read_text()
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    assert diff_plan(root, plan_render(load_target(root), root, ROOT)) == []


def test_new_kind_of_file_is_drift(repo):
    root = repo({"a.py": "x = 1\n"})
    generate(root)
    add(root, {"run.sh": "echo\n"})
    drift = diff_plan(root, plan_render(load_target(root), root, ROOT))
    assert {d.path: d.kind for d in drift} == {
        SHELL: "missing",
        "AGENTS.md": "modified",
    }


def test_nothing_the_repo_had_is_removed(repo):
    """A Python repo without one Python file keeps its Python standards."""
    root = repo({"run.sh": "echo\n"}, "modules: [llm]")
    generate(root)
    had = {p.name for p in (root / "docs/standards").iterdir()}
    assert {"python-tooling.md", "python-cli.md", "llm.md", "ops-shell.md"} <= had


def test_validate_expects_the_same_standards(repo):
    root = repo({"run.sh": "echo\n"})
    results = {r.standard_id for r in _standards(load_target(root), root, ROOT)}
    assert "std-ops-shell" in results
    assert "std-branch-promotion" not in results  # bootstrap text is no file


def test_preview_shows_an_excluded_standard(repo):
    rows = {r.standard: r for r in preview_repo(ROOT, repo({"x.sh": "a\n"}, EXCLUDE))}
    row = rows["std-ops-shell"]
    assert (row.state, row.file) == (State.excluded, "x.sh")


def drift(root):
    ws = load_target(root)
    plan = plan_render(ws, root, ROOT)
    return {d.path: d for d in drift_of(ws, root, ROOT, plan)}


def test_drift_names_the_file_that_brings_a_standard_in(repo):
    root = repo({"a.py": "x = 1\n"})
    generate(root)
    add(root, {"run.sh": "echo\n"})
    cause = drift(root)[SHELL].cause
    assert "the repo's files bring it in: path **/*.sh matches run.sh" in cause
    assert "ops-shell.md" in cause
    (root / "docs/standards/python-cli.md").unlink()
    assert "bring it in" not in drift(root)["docs/standards/python-cli.md"].cause


def test_a_deleted_file_was_not_just_brought_in(repo):
    root = repo({"run.sh": "echo\n"})
    generate(root)
    (root / SHELL).unlink()
    assert drift(root)[SHELL].cause.startswith("deleted since the last generate")


def test_a_standard_that_nothing_selects_any_more_is_deleted(repo):
    root = repo({"run.sh": "echo\n"})
    generate(root)
    subprocess.run(["git", "rm", "-qf", "run.sh"], cwd=root, check=True)
    found = drift(root)[SHELL]
    assert found.kind == "stale" and "the repo's files" in found.cause
    assert SHELL in generate(root)
    assert not (root / SHELL).exists()
    assert (root / "docs/standards/python-cli.md").exists()
