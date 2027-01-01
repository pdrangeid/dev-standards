"""The whole text of a rule, cut out of its standard."""

from types import SimpleNamespace

import pytest

from dev_standards.standards.library import default_root, load_library
from dev_standards.standards.models import StandardsError
from dev_standards.standards.rule_text import full_texts
from dev_standards.standards.rules import Rule, load_rules

BODY = """\
# Title

Intro that is no rule.

- **First** rule goes
  over two lines.
- Second rule:
  ```sh
  # not a heading

  run it
  ```
  and a last line
  - a child that is no rule

  after a blank line
- Third rule
  - Fourth rule is a child

## Next

A paragraph rule that
ends here.

Another paragraph, with a list:

- one
- two

Nothing of this.
"""


def standard(body=BODY):
    return SimpleNamespace(meta=SimpleNamespace(id="std-x"), body=body)


def rule(rule_id, text):
    return Rule(id=rule_id, text=text, placement="review", status="planned")


RULES = [
    rule("first", "**First** rule goes over"),
    rule("second", "Second rule:"),
    rule("third", "Third rule"),
    rule("fourth", "Fourth rule"),
    rule("para", "A paragraph rule"),
    rule("colon", "Another paragraph, with"),
]


def texts():
    return full_texts(standard(), RULES)


def test_order_and_ids():
    assert list(texts()) == [r.id for r in RULES]


def test_item_over_two_lines():
    assert texts()["first"] == "- **First** rule goes\n  over two lines."


def test_item_with_code_and_children():
    assert texts()["second"] == (
        "- Second rule:\n  ```sh\n  # not a heading\n\n  run it\n  ```\n"
        "  and a last line\n  - a child that is no rule\n\n  after a blank line"
    )


def test_a_child_that_is_a_rule_stands_alone():
    assert texts()["third"] == "- Third rule"
    assert texts()["fourth"] == "- Fourth rule is a child"


def test_paragraphs():
    assert texts()["para"] == "A paragraph rule that\nends here."
    assert texts()["colon"] == "Another paragraph, with a list:\n\n- one\n- two"


def test_missing_rule():
    with pytest.raises(StandardsError, match="std-x.*nope|nope.*std-x"):
        full_texts(standard(), [rule("nope", "No such words")])


def test_every_rule_of_the_library():
    root = default_root()
    library = {s.meta.id: s for s in load_library(root)}
    for std_id, rules in load_rules(root).rules.items():
        found = full_texts(library[std_id], rules)
        assert list(found) == [r.id for r in rules]
        for r in rules:
            opening = " ".join(r.text.split())
            assert opening in " ".join(found[r.id].split())
