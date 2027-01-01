"""Resolve which standards a set of files, or a whole repo, brings into play."""

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from dev_standards.standards.models import Scope, Standard, StandardsError, Trigger

_IGNORED_FOLDERS = frozenset(
    {
        "test",
        "tests",
        "fixtures",
        "templates",
        "project-templates",
        "vendor",
        "vendored",
        "third_party",
        "node_modules",
    }
)
_IGNORED_FILE_NAMES = frozenset({"conftest.py"})


@dataclass(frozen=True)
class Match:
    """One standard brought into play, with why and on which file."""

    standard_id: str
    reason: str
    file: str | None


def _glob_to_regex(pattern: str) -> re.Pattern[str]:
    """Compile a trigger glob into a case-sensitive full-match regex."""
    parts: list[str] = []
    i = 0
    n = len(pattern)
    while i < n:
        if pattern.startswith("**/", i):
            parts.append("(?:[^/]+/)*")
            i += 3
        elif pattern.startswith("**", i):
            parts.append(".*")
            i += 2
        elif pattern[i] == "*":
            parts.append("[^/]*")
            i += 1
        elif pattern[i] == "?":
            parts.append("[^/]")
            i += 1
        else:
            parts.append(re.escape(pattern[i]))
            i += 1
    return re.compile("".join(parts))


def _matches(pattern: str, path: str) -> bool:
    """True if the whole path matches the glob pattern as text."""
    return _glob_to_regex(pattern).fullmatch(path) is not None


def _match_paths(standard: Standard, files: list[str]) -> Match | None:
    """First file whose path hits a trigger pattern, else None."""
    trigger = standard.meta.trigger
    if not isinstance(trigger, Trigger):
        return None
    for file in files:
        for pattern in trigger.paths:
            if _matches(pattern, file):
                return Match(standard.meta.id, f"path {pattern}", file)
    return None


def match_files(library: list[Standard], root: Path, files: list[str]) -> list[Match]:
    """Which standards the given files bring into play, one match per standard."""
    matches: list[Match] = []
    for standard in library:
        if Scope.code not in standard.meta.applies_to:
            continue
        trigger = standard.meta.trigger
        if trigger == "always":
            matches.append(Match(standard.meta.id, "always", None))
        elif isinstance(trigger, Trigger):
            found = _match_paths(standard, files)
            if found is not None:
                matches.append(found)
    return matches


def _is_test_file(name: str) -> bool:
    """True for conftest.py, test_*.py and *_test.py."""
    base = Path(name).name
    return (
        base in _IGNORED_FILE_NAMES
        or (base.startswith("test_") and base.endswith(".py"))
        or base.endswith("_test.py")
    )


def _tracked_files(root: Path) -> list[str]:
    """Sorted tracked files of the repo, minus tests, fixtures and missing paths."""
    try:
        proc = subprocess.run(
            ["git", "ls-files", "-z"], cwd=root, capture_output=True, check=True
        )
    except OSError as exc:
        raise StandardsError(f"cannot list files of {root}: {exc}") from exc
    except subprocess.CalledProcessError as exc:
        detail = exc.stderr.decode(errors="replace").strip() if exc.stderr else exc
        raise StandardsError(f"cannot list files of {root}: {detail}") from exc
    files: list[str] = []
    for chunk in proc.stdout.split(b"\0"):
        if not chunk:
            continue
        name = chunk.decode("utf-8", errors="surrogateescape")
        if any(part in _IGNORED_FOLDERS for part in Path(name).parts[:-1]):
            continue
        if _is_test_file(name):
            continue
        if not (root / name).is_file():
            continue
        files.append(name)
    return sorted(files)


def match_repo(library: list[Standard], root: Path) -> list[Match]:
    """Which standards the tracked files of the repo bring into play."""
    return match_files(library, root, _tracked_files(root))
