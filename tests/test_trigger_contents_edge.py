"""Edge cases of the trigger resolver that the task text describes."""

from pathlib import Path

import pytest

from dev_standards.standards.models import Standard, StandardMeta
from dev_standards.standards.triggers import match_files


def std(trigger):
    data = {
        "id": "std-x",
        "title": "X",
        "classification": "mandatory",
        "applies_to": ["code"],
        "load_mode": "on-demand",
        "summary": "About X.",
        "order": 10,
        "read_when": "Doing X",
        "trigger": trigger,
    }
    return Standard(StandardMeta.model_validate(data), "Body", Path("x.md"))


def reasons(root, trigger, files):
    return [m.reason for m in match_files([std(trigger)], root, files)]


@pytest.mark.parametrize(
    ("code", "hit"),
    [
        ("import google.cloud.storage\n", True),
        ("from google import cloud\n", True),
        ("from google.cloud import storage\n", True),
        ("import google.auth\n", False),
        ("import google\n", False),
        ("from . import google\n", False),
    ],
)
def test_dotted_import(tmp_path, code, hit):
    (tmp_path / "a.py").write_text(code)
    assert bool(reasons(tmp_path, {"imports": ["google.cloud"]}, ["a.py"])) is hit


@pytest.mark.parametrize(
    "data", [b"\x00\x01", b"x = '\xff'\n", b"import neo4j\n\x00"], ids=str
)
def test_unusable_python_file(tmp_path, caplog, data):
    (tmp_path / "a.py").write_bytes(data)
    trigger = {"imports": ["neo4j"]}
    assert reasons(tmp_path, trigger, ["a.py"]) == []
    assert any("a.py" in r.getMessage() for r in caplog.records)
    assert reasons(tmp_path, {**trigger, "paths": ["*.py"]}, ["a.py"]) == ["path *.py"]


def test_missing_file_is_silent(tmp_path, caplog):
    trigger = {"imports": ["neo4j"], "shebangs": ["sh"], "dependencies": ["neo4j"]}
    assert reasons(tmp_path, trigger, ["gone.py", "bin/x", "pyproject.toml"]) == []
    assert not caplog.records


def test_folder_and_binary_file(tmp_path):
    (tmp_path / "d.py").mkdir()
    (tmp_path / "blob").write_bytes(b"\xff\xfe" * 5000)
    trigger = {"imports": ["neo4j"], "shebangs": ["sh"]}
    assert reasons(tmp_path, trigger, ["d.py", "blob"]) == []


@pytest.mark.parametrize("line", ["#!", "#!/usr/bin/env", "#!/usr/bin/env -S"])
def test_empty_shebang(tmp_path, line):
    (tmp_path / "x").write_text(line)
    assert reasons(tmp_path, {"shebangs": ["sh"]}, ["x"]) == []


@pytest.mark.parametrize(
    "toml",
    [
        "a = [",
        "project = 1\n",
        "[project]\ndependencies = 'neo4j'\n",
        "[project]\ndependencies = [1]\noptional-dependencies = 3\n",
        "[project.optional-dependencies]\nx = 'neo4j'\n",
    ],
)
def test_odd_pyproject(tmp_path, toml):
    (tmp_path / "pyproject.toml").write_text(toml)
    assert reasons(tmp_path, {"dependencies": ["neo4j"]}, ["pyproject.toml"]) == []


@pytest.mark.parametrize(
    "dep", ["neo4j @ file:///x", "neo4j~=5", "Neo4J", "neo4j (>=5)"]
)
def test_dependency_forms(tmp_path, dep):
    (tmp_path / "pyproject.toml").write_text(f'[project]\ndependencies = ["{dep}"]\n')
    trigger = {"dependencies": ["neo4j"]}
    assert reasons(tmp_path, trigger, ["pyproject.toml"]) == ["dependency neo4j"]
    assert reasons(tmp_path, trigger, ["other.toml"]) == []
    assert reasons(tmp_path, {"dependencies": ["neo"]}, ["pyproject.toml"]) == []


def test_python_file_with_a_byte_order_mark(tmp_path):
    (tmp_path / "a.py").write_bytes(b"\xef\xbb\xbfimport neo4j\n")
    assert reasons(tmp_path, {"imports": ["neo4j"]}, ["a.py"]) == ["import neo4j"]


def test_syntax_warnings_of_other_code_stay_quiet(tmp_path, recwarn):
    (tmp_path / "a.py").write_text('import neo4j\nx = "\\d"\n')
    assert reasons(tmp_path, {"imports": ["neo4j"]}, ["a.py"]) == ["import neo4j"]
    assert not recwarn.list
