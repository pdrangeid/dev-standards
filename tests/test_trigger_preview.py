"""``dev-standards standards triggers``: what a repo has, and what its files ask for."""

import json
import subprocess

import pytest
from dev_standards.standards.preview import State, preview_repo
from typer.testing import CliRunner

from dev_standards.main import app
from dev_standards.standards.library import default_root
from dev_standards.standards.models import StandardsError

ROOT = default_root()
CONFIG = """\
name: {name}
description: ''
standards:
  base: {base}
  modules: [{modules}]
agents:
  enabled: [claude]
"""


@pytest.fixture
def repo(tmp_path):
    def make(name, files, base="python", modules=""):
        root = tmp_path / name
        root.mkdir()
        config = CONFIG.format(name=name, base=base, modules=modules)
        for file, text in {"repo-standards.yaml": config, **files}.items():
            (root / file).parent.mkdir(parents=True, exist_ok=True)
            (root / file).write_text(text)
        subprocess.run(["git", "init", "-q"], cwd=root, check=True)
        subprocess.run(["git", "add", "-A"], cwd=root, check=True)
        return root

    return make


def run(*args):
    command = ["standards", "triggers", *map(str, args)]
    return CliRunner().invoke(app, command, env={"COLUMNS": "200"})


def rows(root):
    return {r.standard: r for r in preview_repo(ROOT, root)}


def test_states(repo):
    files = {"a.py": "import neo4j\n", "run.sh": "echo\n"}
    found = rows(repo("r", files, modules="llm"))
    assert found["std-python-tooling"].state is State.has
    assert found["std-python-tooling"].reason == "path **/*.py"
    assert found["std-git-workflow"].reason == "always"
    shell = found["std-ops-shell"]
    assert (shell.state, shell.reason, shell.file) == (
        State.add,
        "path **/*.sh",
        "run.sh",
    )
    assert found["std-neo4j"].state is State.add
    llm = found["std-llm"]
    assert (llm.state, llm.reason, llm.file) == (State.unmatched, None, None)
    assert found["std-agent-claude"].state is State.manual
    assert "std-infra-ops" not in found


def test_order_is_that_of_the_library(repo):
    ids = list(rows(repo("r", {"a.py": "x = 1\n"})))
    assert ids.index("std-python-tooling") < ids.index("std-session-management")


def test_a_workspace_is_refused(tmp_path):
    (tmp_path / "workspace.yaml").write_text(
        f"name: w\ndescription: d\nrepos_root: {tmp_path}\nrepos: []\n"
    )
    with pytest.raises(Exception) as caught:
        preview_repo(ROOT, tmp_path)
    assert "workspace" in str(caught.value).lower()


def test_text_output(repo):
    result = run(repo("some-repo", {"a.py": "x = 1\n", "a[b].sh": "echo\n"}))
    assert result.exit_code == 0, result.output
    for text in ("some-repo", "std-ops-shell", "add", "path **/*.sh", "a[b].sh"):
        assert text in result.output


def test_json_output_and_a_folder_that_fails(repo, tmp_path):
    good = repo("good", {"a.py": "x = 1\n"})
    result = run(tmp_path / "missing", good, "--json")
    assert result.exit_code == 1
    missing, found = json.loads(result.stdout)
    assert missing["repo"] == "missing" and missing["rows"] == []
    assert missing["error"]
    assert (found["repo"], found["path"]) == ("good", str(good))
    assert found["error"] is None
    assert {"standard", "state", "reason", "file"} == set(found["rows"][0])


def test_needs_a_folder():
    assert run().exit_code == 2


def test_no_git_repo_is_an_error(tmp_path):
    (tmp_path / "repo-standards.yaml").write_text(
        CONFIG.format(name="r", base="python", modules="")
    )
    with pytest.raises(StandardsError):
        preview_repo(ROOT, tmp_path)
