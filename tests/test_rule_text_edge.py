"""Edge cases of the rule text that the task text describes."""

from types import SimpleNamespace

from dev_standards.standards.library import default_root, load_library
from dev_standards.standards.rule_text import full_texts
from dev_standards.standards.rules import Rule, load_rules


def cut(body, *openings):
    std = SimpleNamespace(meta=SimpleNamespace(id="std-x"), body=body)
    rules = [
        Rule(id=f"r-{i}", text=t, placement="review", status="planned")
        for i, t in enumerate(openings)
    ]
    return list(full_texts(std, rules).values())


def test_numbered_items_and_special_characters():
    body = "1. Use `a(b)` [x]\n   always\n2. Next\n"
    assert cut(body, "Use `a(b)` [x] always") == ["1. Use `a(b)` [x]\n   always"]


def test_code_after_a_paragraph_keeps_its_blank_lines():
    body = "Do this:\n\n```py\na = 1\n\n# note\nb = 2\n```\n\nEnd.\n"
    (text,) = cut(body, "Do this:")
    assert text == "Do this:\n\n```py\na = 1\n\n# note\nb = 2\n```"


def test_the_order_of_the_rules_does_not_matter():
    body = "- One\n- Two\n  more\n"
    assert cut(body, "Two", "One") == ["- Two\n  more", "- One"]


def test_heading_ends_an_item():
    assert cut("- One\n\n### Head\n\ntext\n", "One") == ["- One"]


def test_indented_item_is_moved_to_the_margin():
    body = "- Parent\n  - Child\n    goes on\n  - Other\n"
    assert cut(body, "Child") == ["- Child\n  goes on"]


def test_last_rule_without_a_line_break():
    assert cut("- One\n- Last", "Last") == ["- Last"]


def test_no_rule_of_the_library_holds_a_heading_outside_code():
    root = default_root()
    library = {s.meta.id: s for s in load_library(root)}
    for std_id, rules in load_rules(root).rules.items():
        for text in full_texts(library[std_id], rules).values():
            fenced = False
            for line in text.splitlines():
                if line.strip().startswith("```"):
                    fenced = not fenced
                assert fenced or not line.startswith("#"), text
            assert not fenced, text
