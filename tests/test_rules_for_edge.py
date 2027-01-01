"""Edge cases of ``rules --for`` that the task text describes."""

import logging
import subprocess

import pytest
from typer.testing import CliRunner

from dev_standards.main import app
from dev_standards.standards.library import default_root, load_library
from dev_standards.standards.models import StandardsError
from dev_standards.standards.rules import load_rules
from dev_standards.standards.rules_for import repo_root, rules_for

ROOT = default_root()


def repo(path):
    path.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=path, check=True)
    return path


def run(*args):
    return CliRunner().invoke(app, ["rules", *map(str, args)])


def test_a_repeat_is_left_out_only_if_its_original_is_there(tmp_path):
    root = repo(tmp_path / "r")
    found = rules_for(ROOT, [root / "a.py", root / "b.cypher"], everything=True)
    shown = {r.id for s in found.sections for r in s.rules}
    matched = {s.standard for s in found.sections}
    for std_id, rules in load_rules(ROOT).rules.items():
        if std_id in matched:
            for rule in rules:
                assert (rule.id in shown) == (rule.repeats not in shown), rule.id
    order = [s.meta.id for s in load_library(ROOT)]
    assert [s.standard for s in found.sections] == [i for i in order if i in matched]


def test_two_repos(tmp_path):
    a, b = repo(tmp_path / "a"), repo(tmp_path / "b")
    with pytest.raises(StandardsError) as caught:
        repo_root([a / "x.py", b / "x.py"])
    assert str(a) in str(caught.value) and str(b) in str(caught.value)


def test_a_worktree_has_a_git_file(tmp_path):
    (tmp_path / "w").mkdir()
    (tmp_path / "w/.git").write_text("gitdir: /x\n")
    assert repo_root([tmp_path / "w/a.py"]) == tmp_path / "w"


def test_repeated_option_and_relative_path(tmp_path, monkeypatch):
    root = repo(tmp_path / "r")
    monkeypatch.chdir(root)
    result = run("--for", "a.sh", "--for", "b.cypher")
    assert "(std-ops-shell)" in result.output and "(std-neo4j)" in result.output


def test_a_broken_config_is_an_error(tmp_path):
    root = repo(tmp_path / "r")
    (root / "repo-standards.yaml").write_text("name: [")
    assert run("--for", root / "a.py").exit_code == 1


def test_summary(tmp_path, caplog):
    root = repo(tmp_path / "r")
    with caplog.at_level(logging.INFO):
        assert run("--for", root / "a.sh").exit_code == 0
    lines = [r.getMessage() for r in caplog.records]
    assert any(x.startswith("SUMMARY files=1 standards=1 rules=") for x in lines)
