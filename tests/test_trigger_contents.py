"""Triggers: which standards a set of files, or a whole repo, brings into play."""

from pathlib import Path

import pytest

from dev_standards.standards.models import Standard, StandardMeta
from dev_standards.standards.triggers import Match, match_files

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


def one(root, trigger, files):
    """The single match of one trigger, as (reason, file), or None."""
    found = match_files([std("x", trigger)], root, write(root, files))
    return (found[0].reason, found[0].file) if found else None


@pytest.mark.parametrize(
    ("code", "hit"),
    [
        ("import neo4j\n", True),
        ("import os, neo4j.exceptions as e\n", True),
        ("from neo4j.time import Date\n", True),
        ("def f():\n    from neo4j import GraphDatabase\n", True),
        ("import neo4j_utils\n", False),
        ("from .neo4j import x\n", False),
        ("# import neo4j\nx = 'import neo4j'\n", False),
    ],
)
def test_imports(tmp_path, code, hit):
    result = one(tmp_path, {"imports": ["neo4j"]}, {"a.py": code})
    assert result == (("import neo4j", "a.py") if hit else None)


@pytest.mark.parametrize(
    ("first", "hit"),
    [
        ("#!/usr/bin/env bash", True),
        ("#!/bin/bash -e", True),
        ("#! /usr/bin/env -S bash -e", True),
        ("#!/usr/bin/env python3", False),
        ("# bash", False),
    ],
)
def test_shebangs(tmp_path, first, hit):
    result = one(tmp_path, {"shebangs": ["bash"]}, {"bin/run": f"{first}\necho\n"})
    assert result == (("shebang bash", "bin/run") if hit else None)


def test_dependencies_are_normalized(tmp_path):
    toml = (
        "[project]\ndependencies = [\"Lifeos_Neo4j[test]>=1 ; python_version>'3'\"]\n"
    )
    result = one(tmp_path, {"dependencies": ["lifeos-neo4j"]}, {"pyproject.toml": toml})
    assert result == ("dependency lifeos-neo4j", "pyproject.toml")


def test_optional_dependencies(tmp_path):
    toml = '[project.optional-dependencies]\nai = ["openai"]\n'
    result = one(tmp_path, {"dependencies": ["openai"]}, {"pyproject.toml": toml})
    assert result == ("dependency openai", "pyproject.toml")


def test_order_of_kinds_and_library(tmp_path):
    files = write(tmp_path, {"a.py": "import neo4j\n", "q.cypher": "RETURN 1\n"})
    library = [
        std("b", {"imports": ["neo4j"], "paths": ["**/*.cypher"]}),
        std("a", {"imports": ["os", "neo4j"]}),
    ]
    assert match_files(library, tmp_path, files) == [
        Match("std-b", "path **/*.cypher", "q.cypher"),
        Match("std-a", "import neo4j", "a.py"),
    ]


def test_a_broken_file_is_reported_and_skipped(tmp_path, caplog):
    files = write(tmp_path, {"bad.py": "def (\n", "good.py": "import neo4j\n"})
    library = [std("x", {"imports": ["neo4j"]}), std("y", {"imports": ["neo4j"]})]
    found = match_files(library, tmp_path, files)
    assert [m.file for m in found] == ["good.py", "good.py"]
    assert len([r for r in caplog.records if "bad.py" in r.getMessage()]) == 1
