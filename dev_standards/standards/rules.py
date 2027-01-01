"""The rule list: ``standards/rules.yaml``, its schema and the checks on it."""

import re
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Literal

import yaml
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationError,
    model_validator,
)

from .models import Standard, StandardsError

RULES_FILE = "rules.yaml"

NonEmpty = Annotated[str, StringConstraints(min_length=1)]
# Lower-case words joined by single hyphens, e.g. "no-main".
_ID_RE = r"^[a-z0-9]+(-[a-z0-9]+)*$"
_WHITESPACE = re.compile(r"\s+")
# Placements a tool can enforce, so a live one needs a check that exists.
_TOOL_PLACEMENTS = ("code", "auto-fix", "check")


class Placement(StrEnum):
    """Where a rule is best enforced."""

    code = "code"
    auto_fix = "auto-fix"
    check = "check"
    review = "review"
    comment = "comment"
    on_demand = "on-demand"
    agents_md = "agents-md"


class RuleStatus(StrEnum):
    """Whether a rule works today."""

    live = "live"
    planned = "planned"


class Rule(BaseModel):
    """One rule of a standard, and what makes it hold."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=_ID_RE)
    text: NonEmpty
    placement: Placement | None = None
    status: RuleStatus | None = None
    check: str | None = None
    exists: bool | None = None
    repeats: str | None = None

    @model_validator(mode="after")
    def _complete(self) -> "Rule":
        own = {
            "placement": self.placement,
            "status": self.status,
            "check": self.check,
            "exists": self.exists,
        }
        if self.repeats is not None:
            set_own = [name for name, value in own.items() if value is not None]
            if set_own:
                raise ValueError(
                    "a rule that repeats another sets no placement, status, check or "
                    f"exists of its own (got {', '.join(sorted(set_own))})"
                )
            return self
        for name in ("placement", "status"):
            if getattr(self, name) is None:
                raise ValueError(f"a rule needs a {name}")
        if (
            self.status is RuleStatus.live
            and self.placement is not None
            and self.placement.value in _TOOL_PLACEMENTS
        ):
            if not self.check or self.exists is not True:
                raise ValueError(
                    f"a live {self.placement.value} rule needs a non-empty check and "
                    "exists: true"
                )
        return self


class RuleBook(BaseModel):
    """The whole rule list: ``schema_version``, the unlisted standards and the rules."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1]
    unlisted: dict[NonEmpty, NonEmpty] = {}
    rules: dict[NonEmpty, list[Rule]]


def load_rules(root: Path) -> RuleBook:
    """Read ``root/rules.yaml``; raise StandardsError on any problem."""
    path = root / RULES_FILE
    try:
        raw = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        raise StandardsError(f"{RULES_FILE}: cannot read it in {root}: {e}") from e
    try:
        data = yaml.safe_load(raw)
    except yaml.YAMLError as e:
        raise StandardsError(f"{RULES_FILE}: invalid YAML: {e}") from e
    try:
        return RuleBook.model_validate(data)
    except ValidationError as e:
        problems = "; ".join(
            f"{'.'.join(str(p) for p in err['loc']) or RULES_FILE}: {err['msg']}"
            for err in e.errors()
        )
        raise StandardsError(f"{RULES_FILE}: {problems}") from e


def _squash(text: str) -> str:
    """Every run of whitespace, newlines included, as one space."""
    return _WHITESPACE.sub(" ", text).strip()


def lint_rules(root: Path, standards: list[Standard]) -> list[str]:
    """Every problem in the rule list; an empty list means it is valid."""
    try:
        book = load_rules(root)
    except StandardsError as e:
        return [str(e)]

    problems: list[str] = []
    known = {std.meta.id: std for std in standards}
    for key in sorted(set(book.rules) | set(book.unlisted)):
        if key not in known:
            problems.append(f"{RULES_FILE}: {key} is an unknown standard")
    for std_id in sorted(known):
        listed, unlisted = std_id in book.rules, std_id in book.unlisted
        if not listed and not unlisted:
            problems.append(f"{RULES_FILE}: {std_id} is not listed")
        elif listed and unlisted:
            problems.append(f"{RULES_FILE}: {std_id} is in both rules and unlisted")

    all_rules = [(sid, rule) for sid, rules in book.rules.items() for rule in rules]
    counts: dict[str, int] = {}
    for _, rule in all_rules:
        counts[rule.id] = counts.get(rule.id, 0) + 1
    for rule_id in sorted(counts):
        if counts[rule_id] > 1:
            problems.append(f"{RULES_FILE}: {rule_id} is a duplicate rule id")

    by_id = {rule.id: rule for _, rule in all_rules}
    for _, rule in all_rules:
        if rule.repeats is None:
            continue
        target = by_id.get(rule.repeats)
        if target is None:
            problems.append(
                f"{RULES_FILE}: {rule.id} repeats the unknown rule {rule.repeats}"
            )
        elif target.repeats is not None:
            problems.append(
                f"{RULES_FILE}: {rule.id} repeats {rule.repeats}, which is a repeat"
            )

    for std_id, rule in all_rules:
        std = known.get(std_id)
        if std is None:
            continue
        found = _squash(std.body).count(_squash(rule.text))
        if found != 1:
            problems.append(
                f"{RULES_FILE}: {rule.id} text is not in {std_id} as written, "
                f"found {found} times"
            )
    return problems
