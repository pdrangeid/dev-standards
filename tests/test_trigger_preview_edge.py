"""Edge cases of the trigger preview that the task text describes."""

import json
import logging
import subprocess

from typer.testing import CliRunner

from dev_standards.main import app


def make(root, files, base="python", agents="claude"):
    root.mkdir()
    config = (
        f"name: r\ndescription: ''\nstandards: {{base: {base}, modules: []}}\n"
        f"agents: {{enabled: [{agents}]}}\n"
    )
    for name, text in {"repo-standards.yaml": config, **files}.items():
        (root / name).write_text(text)
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    return root


def run(*args):
    return CliRunner().invoke(app, ["standards", "triggers", *map(str, args)])


def states(result, index=0):
    return {r["standard"]: r["state"] for r in json.loads(result.stdout)[index]["rows"]}


def test_ops_repo_with_python(tmp_path):
    result = run(make(tmp_path / "r", {"a.py": "x = 1\n"}, base="ops"), "--json")
    found = states(result)
    assert found["std-python-tooling"] == "add"
    assert found["std-ops-shell"] == "unmatched"
    assert found["std-ops-project"] == "manual"


def test_only_the_enabled_agents_count(tmp_path):
    result = run(make(tmp_path / "r", {}, agents="agy"), "--json")
    assert "std-agent-claude" not in states(result)


def test_summary_and_error_in_the_log(tmp_path, caplog):
    good = make(tmp_path / "good", {"a.py": "x = 1\n", "b.sh": "echo\n"})
    with caplog.at_level(logging.INFO):
        result = run(good, tmp_path / "gone")
    assert result.exit_code == 1
    assert "❌ gone: " in result.output
    messages = [r.getMessage() for r in caplog.records]
    assert "SUMMARY repos=2 add=1 unmatched=1 errors=1" in messages
    assert any(
        r.levelname == "ERROR" and "gone" in r.getMessage() for r in caplog.records
    )


def test_a_workspace_folder_does_not_stop_the_run(tmp_path):
    (tmp_path / "w").mkdir()
    (tmp_path / "w/workspace.yaml").write_text("name: w\n")
    good = make(tmp_path / "good", {"a.py": "x = 1\n"})
    result = run(tmp_path / "w", good, "--json")
    assert result.exit_code == 1
    assert states(result, 1)["std-python-tooling"] == "has"


def test_nothing_is_written(tmp_path):
    root = make(tmp_path / "r", {"a.py": "x = 1\n"})
    before = {p: p.stat().st_mtime_ns for p in root.iterdir()}
    assert run(root).exit_code == 0
    assert {p: p.stat().st_mtime_ns for p in root.iterdir()} == before
