"""Cut the whole text of each rule out of the body of its standard."""

import re

from .models import Standard, StandardsError
from .rules import Rule

# A list item: optional indent, then "-", "*" or an ordered marker, then a space.
_ITEM_RE = re.compile(r"^( *)(?:[-*]|\d+\.) ")
# A heading: one to six "#" at the line start, then a space.
_HEADING_RE = re.compile(r"^#{1,6} ")
_FENCE = "```"


def full_texts(standard: Standard, rules: list[Rule]) -> dict[str, str]:
    """Rule id -> the whole rule as Markdown, in the order of ``rules``."""
    lines = standard.body.split("\n")
    starts = [_start_line(standard, rule) for rule in rules]
    texts: dict[str, str] = {}
    for i, (rule, start) in enumerate(zip(rules, starts, strict=True)):
        others = {s for k, s in enumerate(starts) if k != i}
        end = _end_line(lines, start, others)
        texts[rule.id] = _cut(lines[start:end])
    return texts


def _start_line(standard: Standard, rule: Rule) -> int:
    """The line where the rule's opening words begin in the standard's body."""
    pattern = r"\s+".join(re.escape(word) for word in rule.text.split())
    match = re.search(pattern, standard.body)
    if match is None:
        raise StandardsError(
            f"{standard.meta.id}: rule {rule.id} text is not in the standard body"
        )
    return standard.body.count("\n", 0, match.start())


def _end_line(lines: list[str], start: int, others: set[int]) -> int:
    """The first line that is not part of the rule, or ``len(lines)``."""
    item = _ITEM_RE.match(lines[start])
    marker = len(item.group(1)) if item else None
    in_fence = False
    skipping = False
    blocking = False
    for j in range(start + 1, len(lines)):
        line = lines[j]
        fenced = line.lstrip().startswith(_FENCE)
        if in_fence or fenced:
            # Inside a fenced code block only the list-item indent ends a rule.
            if marker is not None and line.strip() and _indent(line) <= marker:
                return j
        elif j in others or _HEADING_RE.match(line):
            return j
        elif marker is not None:
            if line.strip() and _indent(line) <= marker:
                return j
        if marker is None and line.strip() and skipping:
            skipping, blocking = False, True
        if marker is None and not line.strip() and not (in_fence or fenced):
            if blocking:
                return j
            if not skipping and not lines[j - 1].rstrip().endswith(":"):
                return j
            skipping = True
        if fenced:
            in_fence = not in_fence
    return len(lines)


def _indent(line: str) -> int:
    """The number of leading spaces of a line."""
    return len(line) - len(line.lstrip())


def _cut(lines: list[str]) -> str:
    """Join the lines, drop the first line's indent and trailing blank space."""
    first = lines[0]
    indent = first[: len(first) - len(first.lstrip())]
    out = [line.removeprefix(indent) for line in lines]
    return "\n".join(out).rstrip()
