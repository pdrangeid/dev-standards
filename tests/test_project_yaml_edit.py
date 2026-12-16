"""D11: comment-preserving insert of a repo into workspace.yaml."""

from pathlib import Path

import pytest
import yaml

from dev_standards.project.yaml_edit import add_repo

TEMPLATE = Path(__file__).parents[1] / "project-templates" / "workspace.yaml.template"

# The two live shapes: one blank line after repos, and two blank lines with a
# whitespace-only line (infra-workspace has "  " on the line after its last repo).
LIVE_ONE_BLANK = """\
# workspace.yaml — comment kept
name: ws
repos_root: /r

repos:
  - name: lifeos-core
  - name: lifeos-mcp

graph:
  database: neo4j            # inline comment kept
  read_only: true
"""

LIVE_WHITESPACE = (
    "name: ws\nrepos_root: /r\n\nrepos:\n  - name: pihole-configs\n"
    "  - name: infra-dirthaven\n  \n\ngraph:\n  database: neo4j\n"
)


def _assert_only_appended(old: str, new: str, name: str) -> None:
    before, after = yaml.safe_load(old), yaml.safe_load(new)
    assert after["repos"] == [*before["repos"], {"name": name}]
    assert {k: v for k, v in after.items() if k != "repos"} == {
        k: v for k, v in before.items() if k != "repos"
    }
    # Every original line survives, in order (comments included).
    old_lines = old.splitlines()
    new_lines = new.splitlines()
    assert len(new_lines) == len(old_lines) + 1
    it = iter(new_lines)
    assert all(line in it for line in old_lines)


def test_template():
    text = TEMPLATE.read_text()
    new = add_repo(text, "new-repo")
    assert new is not None
    _assert_only_appended(text, new, "new-repo")
    # Goes after the last item, ahead of the comment block that follows repos.
    assert "  - name: dev-standards\n  - name: new-repo\n" in new


def test_item_with_role_continuation_line():
    text = "repos:\n  - name: a\n    role: A thing  # c\nother: 1\n"
    new = add_repo(text, "b")
    assert new == "repos:\n  - name: a\n    role: A thing  # c\n  - name: b\nother: 1\n"


def test_live_one_blank_line():
    new = add_repo(LIVE_ONE_BLANK, "llm-stack")
    assert new is not None
    _assert_only_appended(LIVE_ONE_BLANK, new, "llm-stack")
    assert "  - name: lifeos-mcp\n  - name: llm-stack\n\ngraph:" in new


def test_live_whitespace_only_line():
    new = add_repo(LIVE_WHITESPACE, "x")
    assert new is not None
    _assert_only_appended(LIVE_WHITESPACE, new, "x")
    assert "  - name: infra-dirthaven\n  - name: x\n  \n\ngraph:" in new


def test_repos_last_without_trailing_newline():
    new = add_repo("name: ws\nrepos:\n  - name: a", "b")
    assert new == "name: ws\nrepos:\n  - name: a\n  - name: b\n"


def test_unindented_items():
    text = "repos:\n- name: a\n- name: b\nnext: 1\n"
    assert add_repo(text, "c") == "repos:\n- name: a\n- name: b\n- name: c\nnext: 1\n"


@pytest.mark.parametrize(
    "text",
    [
        "name: ws\nrepos: [{name: a}, {name: b}]\n",  # flow style
        "name: ws\nrepos_root: /r\n",  # no repos key
        "name: ws\nrepos:\n",  # repos is null, not a list
        "name: ws\n  bad: [\n",  # does not parse
        "repos:\n  - name: a\n  # mid comment\n  - name: b\n",  # insert lands mid-list
    ],
)
def test_unusual_layouts_fall_back(text):
    assert add_repo(text, "new") is None


def test_name_that_yaml_would_retype_falls_back():
    # `true` would parse as a bool, so the result no longer equals old + {"name": ...}
    assert add_repo("repos:\n  - name: a\n", "true") is None
