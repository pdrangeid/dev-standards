"""Triggers: which standards a set of files, or a whole repo, brings into play."""

import subprocess
from pathlib import Path

import pytest
from pydantic import ValidationError

from dev_standards.standards.library import default_root, load_library
from dev_standards.standards.models import Standard, StandardMeta, StandardsError
from dev_standards.standards.triggers import Match, match_files, match_repo

META = {
    "title": "X",
    "classification": "mandatory",
    "applies_to": ["code"],
    "load_mode": "on-demand",
    "summary": "About X.",
    "order": 10,
    "read_when": "Doing X",
}


def std(name, trigger=None, **extra):
    data = {**META, "id": f"std-{name}", "trigger": trigger, **extra}
    return Standard(StandardMeta.model_validate(data), "Body", Path(f"{name}.md"))


def write(root, files):
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return list(files)


@pytest.fixture
def repo(tmp_path):
    def make(files):
        write(tmp_path, files)
        subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
        subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
        return tmp_path

    return make


@pytest.mark.parametrize("trigger", [{}, {"paths": [""]}, {"path": ["x"]}, "never"])
def test_invalid_trigger(trigger):
    with pytest.raises(ValidationError):
        std("x", trigger)


def test_the_committed_library_still_loads():
    assert load_library(default_root())


def test_always_manual_and_none(tmp_path):
    library = [std("a", "always"), std("m", "manual"), std("n")]
    assert match_files(library, tmp_path, []) == [Match("std-a", "always", None)]


def test_workspace_only_standard_never_matches(tmp_path):
    library = [std("w", "always", applies_to=["workspace"])]
    assert match_files(library, tmp_path, ["a.py"]) == []


@pytest.mark.parametrize(
    ("pattern", "path", "hit"),
    [
        ("**/*.py", "a.py", True),
        ("**/*.py", "x/y/a.py", True),
        ("**/*.py", "a.pyc", False),
        ("*.py", "x/a.py", False),
        ("docs/**", "docs/a/b.md", True),
        ("docs/**", "mydocs/a.md", False),
        ("src/**/a.sh", "src/a.sh", True),
        ("a?.sh", "ab.sh", True),
        ("a.sh", "aXsh", False),
    ],
)
def test_paths_match_as_text(tmp_path, pattern, path, hit):
    found = match_files([std("x", {"paths": [pattern]})], tmp_path, [path])
    assert found == ([Match("std-x", f"path {pattern}", path)] if hit else [])


def test_match_repo_ignores_tests_and_untracked_files(repo):
    root = repo(
        {
            "tests/a.cypher": "x",
            "pkg/fixtures/b.cypher": "x",
            "pkg/test_db.py": "import neo4j\n",
        }
    )
    write(root, {"new.cypher": "x"})
    library = [std("x", {"paths": ["**/*.cypher"], "imports": ["neo4j"]})]
    assert match_repo(library, root) == []


def test_match_repo_finds_the_first_file(repo):
    root = repo({"b/z.cypher": "x", "a/ü y.cypher": "x"})
    library = [std("x", {"paths": ["**/*.cypher"]})]
    assert match_repo(library, root)[0].file == "a/ü y.cypher"


def test_match_repo_needs_git(tmp_path):
    with pytest.raises(StandardsError, match=tmp_path.name):
        match_repo([std("x", "always")], tmp_path)
