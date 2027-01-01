"""Edge cases of the rule list that the task text describes."""

import shutil

import pytest
import yaml

from dev_standards.standards.library import default_root, lint_library, load_library
from dev_standards.standards.models import StandardsError
from dev_standards.standards.rules import lint_rules, load_rules


@pytest.fixture
def lib(tmp_path):
    root = tmp_path / "standards"
    shutil.copytree(default_root(), root)
    return root


def edit(root, change):
    path = root / "rules.yaml"
    data = yaml.safe_load(path.read_text())
    change(data)
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True))
    return lint_rules(root, load_library(root))


@pytest.mark.parametrize(
    "text", ["", "- a\n", "a: [", "schema_version: 2\nrules: {}\n"]
)
def test_unusable_file(lib, text):
    (lib / "rules.yaml").write_text(text)
    with pytest.raises(StandardsError, match="rules.yaml"):
        load_rules(lib)
    problems = lint_rules(lib, load_library(lib))
    assert len(problems) == 1 and problems[0].startswith("rules.yaml")


def test_repeat_of_a_repeat_and_of_itself(lib):
    def change(d):
        rules = d["rules"]["std-git-workflow"]
        repeats = [r for r in rules if "repeats" in r]
        repeats[0]["repeats"] = repeats[1]["id"]
        repeats[2]["repeats"] = repeats[2]["id"]

    problems = edit(lib, change)
    assert len(problems) == 2
    assert all("is a repeat" in p for p in problems)


def test_duplicate_id_in_two_standards_is_reported_once(lib):
    def change(d):
        d["rules"]["std-llm"][0]["id"] = "branch-roles"
        d["rules"]["std-neo4j"][0]["id"] = "branch-roles"

    problems = [p for p in edit(lib, change) if "duplicate" in p]
    assert len(problems) == 1


def test_text_found_twice(lib):
    path = lib / "canonical/bootstrap/branch-promotion.md"
    path.write_text(
        path.read_text()
        + "\n- Merge with `--no-ff`. Commit before\n  ending a session.\n"
    )
    (problem,) = lint_rules(lib, load_library(lib))
    assert "merge-no-ff" in problem and "found 2 times" in problem


def test_all_problems_are_reported_together(lib):
    def change(d):
        d["unlisted"].pop("std-live-exporter")
        d["unlisted"]["std-gone"] = "why"
        d["rules"]["std-branch-promotion"][0]["text"] = "Nowhere"

    assert len(edit(lib, change)) == 3


def test_an_unloadable_standard_hides_the_rule_checks(lib):
    (lib / "canonical/detailed/llm.md").write_text("no frontmatter\n")
    problems = lint_library(lib)
    assert len(problems) == 1 and "llm.md" in problems[0]


def test_file_that_is_not_utf8_is_reported(lib):
    (lib / "rules.yaml").write_bytes(b"schema_version: 1 # \xff\n")
    (problem,) = lint_rules(lib, load_library(lib))
    assert problem.startswith("rules.yaml")
