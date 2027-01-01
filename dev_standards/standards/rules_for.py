"""The rules a set of files brings into play, in full text.

Used by ``dev-standards rules --for``: an agent runs it before it edits a kind of
file the repo did not have before, and gets every rule that applies.
"""

from dataclasses import dataclass
from pathlib import Path

from dev_standards.workspace.models import REPO_YAML_NAME, load_target

from .library import load_library
from .models import Standard, StandardsError
from .rule_text import full_texts
from .rules import Rule, load_rules
from .triggers import Match, match_files


@dataclass(frozen=True)
class RuleText:
    """One rule of a standard, with its whole text."""

    id: str
    text: str


@dataclass(frozen=True)
class Section:
    """One standard that applies, why it applies, and its rules."""

    standard: str
    title: str
    reason: str
    file: str | None
    rules: list[RuleText]


@dataclass(frozen=True)
class Found:
    """Everything ``rules_for`` found for a set of files."""

    sections: list[Section]
    always: list[str]
    excluded: list[str]


def repo_root(files: list[Path]) -> Path:
    """The repo folder the files live in; all of them must be in the same one."""
    root: Path | None = None
    for file in files:
        found = next((part for part in file.parents if (part / ".git").exists()), None)
        if found is None:
            raise StandardsError(
                f"no repo for {file}: no .git folder in any parent folder"
            )
        if root is None:
            root = found
        elif found != root:
            raise StandardsError(f"files span two repos: {root} and {found}")
    if root is None:
        raise StandardsError("no files given")
    return root


def rules_for(library: Path, files: list[Path], *, everything: bool = False) -> Found:
    """Every rule the files bring into play, in the order of the library."""
    root = repo_root(files)
    standards = load_library(library)
    by_id = {std.meta.id: std for std in standards}
    names = [file.relative_to(root).as_posix() for file in files]
    matches = match_files(standards, root, names)
    excluded_ids: set[str] = set()
    if (root / REPO_YAML_NAME).exists():
        target = load_target(root)
        excluded_ids = {entry.standard for entry in target.standards.exclude}
    book = load_rules(library)
    always: list[str] = []
    excluded: list[str] = []
    built: list[tuple[Standard, Match, list[Rule], dict[str, str]]] = []
    for match in matches:
        if match.standard_id in excluded_ids:
            excluded.append(match.standard_id)
        elif match.reason == "always" and not everything:
            always.append(match.standard_id)
        else:
            std = by_id[match.standard_id]
            rules = book.rules.get(match.standard_id, [])
            if not rules:
                continue
            built.append((std, match, rules, full_texts(std, rules)))
    kept = {rule.id for _, _, rules, _ in built for rule in rules}
    sections: list[Section] = []
    for std, match, rules, texts in built:
        shown = [
            RuleText(id=rule.id, text=texts[rule.id])
            for rule in rules
            if rule.repeats is None or rule.repeats not in kept
        ]
        if shown:
            sections.append(
                Section(
                    standard=std.meta.id,
                    title=std.meta.title,
                    reason=match.reason,
                    file=match.file,
                    rules=shown,
                )
            )
    return Found(sections=sections, always=always, excluded=excluded)
