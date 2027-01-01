"""``dev-standards rules --for``: the rules that apply to a file."""

import json
import subprocess

import pytest
from typer.testing import CliRunner

from dev_standards.main import app
from dev_standards.standards.library import default_root, load_library
from dev_standards.standards.models import StandardsError
from dev_standards.standards.rules_for import repo_root, rules_for
from dev_standards.standards.triggers import match_files

ROOT = default_root()


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "r"
    root.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    (root / "a.py").write_text("import neo4j\n")
    (root / "run.sh").write_text("echo\n")
    return root


def run(*args):
    return CliRunner().invoke(app, ["rules", *map(str, args)])


def ids(found):
    return [s.standard for s in found.sections]


def test_rules_of_a_script(repo):
    found = rules_for(ROOT, [repo / "run.sh"])
    (section,) = found.sections
    assert section.standard == "std-ops-shell"
    assert (section.reason, section.file) == ("path **/*.sh", "run.sh")
    assert any("Quote every expansion" in r.text for r in section.rules)
    assert all(r.id and r.text for r in section.rules)
    assert "std-git-workflow" in found.always


def test_same_standards_as_the_resolver(repo):
    found = rules_for(ROOT, [repo / "a.py"], everything=True)
    matched = [m.standard_id for m in match_files(load_library(ROOT), repo, ["a.py"])]
    assert set(ids(found)) <= set(matched)
    assert {"std-neo4j", "std-python-tooling", "std-git-workflow"} <= set(ids(found))
    assert found.always == []


def test_a_file_that_does_not_exist_yet(repo):
    found = rules_for(ROOT, [repo / "new/folder/query.cypher"])
    assert "std-neo4j" in ids(found)


def test_excluded_standard(repo):
    (repo / "repo-standards.yaml").write_text(
        "name: r\ndescription: ''\nstandards:\n  base: python\n"
        "  exclude: [{standard: std-ops-shell, reason: Vendored}]\n"
        "agents: {enabled: [claude]}\n"
    )
    found = rules_for(ROOT, [repo / "run.sh"])
    assert found.sections == []
    assert found.excluded == ["std-ops-shell"]


def test_repo_root(repo, tmp_path):
    assert repo_root([repo / "x/y/z.py", repo / "a.py"]) == repo
    with pytest.raises(StandardsError, match="lost.py"):
        repo_root([tmp_path / "lost.py"])


def test_text_output(repo):
    result = run("--for", repo / "run.sh", repo / "a.py")
    assert result.exit_code == 0, result.output
    assert (
        "(std-ops-shell)\nApplies because: path **/*.sh (run.sh)\n\n" in result.output
    )
    assert "(std-neo4j)" in result.output
    assert "Always apply too (add --all to print them): " in result.output
    assert "std-git-workflow)" in run("--for", repo / "a.py", "--all").output


def test_json_output(repo):
    result = run("--for", repo / "run.sh", "--json")
    data = json.loads(result.stdout)
    assert set(data) == {"sections", "always", "excluded"}
    assert data["sections"][0]["standard"] == "std-ops-shell"
    assert set(data["sections"][0]["rules"][0]) == {"id", "text"}


def test_a_file_that_nothing_matches(repo):
    result = run("--for", repo / "notes.md")
    assert result.exit_code == 0
    assert "No rules beyond those that always apply." in result.output


def test_errors(tmp_path):
    assert run().exit_code == 2
    assert run("--for", tmp_path / "lost.py").exit_code == 1
