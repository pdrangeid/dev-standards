"""The rule list: schema, loader and the checks that `standards lint` runs."""

import shutil

import pytest
import yaml
from pydantic import ValidationError
from typer.testing import CliRunner

from dev_standards.main import app
from dev_standards.standards.library import default_root, lint_library, load_library
from dev_standards.standards.models import StandardsError
from dev_standards.standards.rules import (
    Placement,
    Rule,
    RuleStatus,
    lint_rules,
    load_rules,
)

ROOT = default_root()
GOOD = {"id": "a-rule", "text": "Do it.", "placement": "review", "status": "planned"}


@pytest.fixture
def lib(tmp_path):
    root = tmp_path / "standards"
    shutil.copytree(ROOT, root)
    return root


def edit(root, change):
    path = root / "rules.yaml"
    data = yaml.safe_load(path.read_text())
    change(data)
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True))
    return lint_rules(root, load_library(root))


def test_the_committed_list_is_valid():
    assert lint_rules(ROOT, load_library(ROOT)) == []
    assert lint_library(ROOT) == []


def test_load_rules():
    rules = load_rules(ROOT).rules["std-branch-promotion"]
    assert rules[0].id == "branch-roles"
    assert rules[0].placement is Placement.agents_md
    assert rules[0].status is RuleStatus.live


@pytest.mark.parametrize("placement", ["code", "auto-fix", "check"])
def test_a_live_check_names_an_existing_check(placement):
    live = {**GOOD, "placement": placement, "status": "live"}
    Rule.model_validate({**live, "check": "ruff", "exists": True})
    for extra in ({}, {"check": "ruff"}, {"check": "", "exists": True}):
        with pytest.raises(ValidationError, match="live"):
            Rule.model_validate({**live, **extra})


@pytest.mark.parametrize("missing", ["placement", "status"])
def test_a_rule_needs_placement_and_status(missing):
    with pytest.raises(ValidationError, match=missing):
        Rule.model_validate({k: v for k, v in GOOD.items() if k != missing})


def test_a_repeat_has_no_placement_of_its_own():
    Rule.model_validate({"id": "b", "text": "x", "repeats": "a"})
    with pytest.raises(ValidationError, match="repeats"):
        Rule.model_validate({**GOOD, "repeats": "a"})


@pytest.mark.parametrize("change", [{"owner": "tool"}, {"id": "Bad Id"}, {"text": ""}])
def test_bad_rule(change):
    with pytest.raises(ValidationError):
        Rule.model_validate({**GOOD, **change})


def test_missing_file(lib):
    (lib / "rules.yaml").unlink()
    with pytest.raises(StandardsError, match="rules.yaml"):
        load_rules(lib)
    problems = lint_library(lib)
    assert len(problems) == 1 and problems[0].startswith("rules.yaml")


def test_standard_not_listed(lib):
    (problem,) = edit(lib, lambda d: d["unlisted"].pop("std-live-exporter"))
    assert "std-live-exporter" in problem and "not listed" in problem


def test_standard_in_both(lib):
    (problem,) = edit(lib, lambda d: d["unlisted"].update({"std-llm": "why"}))
    assert "std-llm" in problem and "both" in problem


def test_unknown_standard(lib):
    (problem,) = edit(lib, lambda d: d["rules"].update({"std-nope": [GOOD]}))
    assert "std-nope" in problem and "unknown standard" in problem


def test_duplicate_id(lib):
    def change(d):
        d["rules"]["std-branch-promotion"][1]["id"] = "branch-roles"

    problems = [p for p in edit(lib, change) if "duplicate" in p]
    assert len(problems) == 1 and "branch-roles" in problems[0]


def test_repeats_unknown_rule(lib):
    def change(d):
        rule = next(r for r in d["rules"]["std-git-workflow"] if "repeats" in r)
        rule["repeats"] = "no-such-rule"

    (problem,) = edit(lib, change)
    assert "git-branch-roles" in problem and "unknown rule" in problem


def test_text_must_match_the_standard(lib):
    def change(d):
        d["rules"]["std-branch-promotion"][0]["text"] = "Not in the standard"

    (problem,) = edit(lib, change)
    assert "branch-roles" in problem and "found 0 times" in problem


def test_lint_command_fails_on_a_bad_list(lib):
    edit(lib, lambda d: d["unlisted"].pop("std-live-exporter"))
    result = CliRunner().invoke(app, ["standards", "lint", "--standards-dir", str(lib)])
    assert result.exit_code == 1
    assert "std-live-exporter" in result.output
