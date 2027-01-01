"""Resolve which standards a set of files, or a whole repo, brings into play."""

import ast
import logging
import re
import subprocess
import tomllib
import warnings
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from dev_standards.standards.models import Scope, Standard, StandardsError, Trigger

logger = logging.getLogger(__name__)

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


@lru_cache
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


def _import_names(source: str) -> set[str]:
    """Absolute module names a Python source imports, by parsing it."""
    names: set[str] = set()
    with warnings.catch_warnings():
        # An invalid escape in somebody's string is not ours to report.
        warnings.simplefilter("ignore", SyntaxWarning)
        tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                names.add(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.add(node.module)
            for alias in node.names:
                names.add(f"{node.module}.{alias.name}")
    return names


def _shebang_of(first_line: str) -> str | None:
    """Interpreter name of a shebang line, else None."""
    if not first_line.startswith("#!"):
        return None
    words = first_line[2:].split()
    if not words:
        return None
    if words[0].rsplit("/", 1)[-1] == "env":
        words = words[1:]
        while words and words[0].startswith("-"):
            words = words[1:]
    if not words:
        return None
    return words[0].rsplit("/", 1)[-1]


def _normalize_name(name: str) -> str:
    """Dependency name in comparison form: lower case, - _ . runs as one -."""
    return re.sub(r"[-_.]+", "-", name.lower())


def _dependency_of(entry: str) -> str | None:
    """Normalized name of one requirement, else None if it has no name."""
    found = re.match(r"[A-Za-z0-9][A-Za-z0-9._-]*", entry)
    if found is None:
        return None
    return _normalize_name(found.group())


def _dependency_names(data: dict[str, Any]) -> set[str]:
    """Normalized names from [project] dependencies and optional groups."""
    names: set[str] = set()
    project = data.get("project")
    if not isinstance(project, dict):
        return names
    entries: list[Any] = []
    dependencies = project.get("dependencies")
    if isinstance(dependencies, list):
        entries.extend(dependencies)
    optional = project.get("optional-dependencies")
    if isinstance(optional, dict):
        for group in optional.values():
            if isinstance(group, list):
                entries.extend(group)
    for entry in entries:
        if isinstance(entry, str):
            name = _dependency_of(entry)
            if name is not None:
                names.add(name)
    return names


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


class _Facts:
    """What one file holds for matching, read and parsed at most once per call."""

    def __init__(self, root: Path, name: str, warned: set[str]) -> None:
        """Bind the facts to one file under root, sharing the warning set."""
        self._path = root / name
        self._name = name
        self._warned = warned
        self._checked = False
        self._imports: set[str] = set()
        self._shebang: str | None = None
        self._dependencies: set[str] = set()

    def _warn(self, problem: str) -> None:
        """Log one warning about this file, at most once per call."""
        if self._name not in self._warned:
            self._warned.add(self._name)
            logger.warning(f"Cannot use {self._name} for trigger matching: {problem}")

    def _read(self) -> str | None:
        """Whole text of the file, None if it is missing or unreadable."""
        try:
            return self._path.read_text(encoding="utf-8-sig")
        except FileNotFoundError:
            pass
        except OSError as exc:
            self._warn(f"cannot read it ({exc})")
        except UnicodeDecodeError as exc:
            self._warn(f"it is not valid UTF-8 ({exc})")
        return None

    def _check(self) -> None:
        """Read and parse the file once, filling in what it holds."""
        if self._checked:
            return
        self._checked = True
        if self._name.endswith(".py"):
            self._check_python()
        elif self._name == "pyproject.toml":
            self._check_toml()
        else:
            self._check_first_line()

    def _check_python(self) -> None:
        """Imports and shebang of a Python file, if it exists and parses."""
        source = self._read()
        if source is None:
            return
        try:
            self._imports = _import_names(source)
        except (SyntaxError, ValueError, RecursionError) as exc:
            self._warn(f"it does not parse as Python ({exc})")
            return
        self._shebang = _shebang_of(source.split("\n", 1)[0])

    def _check_toml(self) -> None:
        """Dependencies and shebang of a pyproject.toml, if it exists and parses."""
        text = self._read()
        if text is None:
            return
        try:
            data = tomllib.loads(text)
        except ValueError as exc:
            self._warn(f"it does not parse as TOML ({exc})")
            return
        self._dependencies = _dependency_names(data)
        self._shebang = _shebang_of(text.split("\n", 1)[0])

    def _check_first_line(self) -> None:
        """Shebang of a file that is neither Python nor TOML, from its start."""
        try:
            with self._path.open("rb") as handle:
                first = handle.readline(1024)
        except FileNotFoundError:
            pass
        except OSError as exc:
            self._warn(f"cannot read it ({exc})")
        else:
            try:
                self._shebang = _shebang_of(first.decode("utf-8"))
            except UnicodeDecodeError:
                pass

    def imports(self) -> set[str]:
        """Absolute module names the file imports, empty if it is unusable."""
        self._check()
        return self._imports

    def shebang(self) -> str | None:
        """Interpreter name of the first line, None if the file is unusable."""
        self._check()
        return self._shebang

    def dependencies(self) -> set[str]:
        """Normalized dependency names of a pyproject.toml, empty if unusable."""
        self._check()
        return self._dependencies


def _match_imports(
    standard: Standard,
    files: list[str],
    facts_of: Callable[[str], _Facts],
) -> Match | None:
    """First file importing one of the trigger's modules, else None."""
    trigger = standard.meta.trigger
    if not isinstance(trigger, Trigger) or not trigger.imports:
        return None
    for file in files:
        names = facts_of(file).imports()
        if not names:
            continue
        for pattern in trigger.imports:
            for name in names:
                if name == pattern or name.startswith(f"{pattern}."):
                    return Match(standard.meta.id, f"import {pattern}", file)
    return None


def _match_shebangs(
    standard: Standard,
    files: list[str],
    facts_of: Callable[[str], _Facts],
) -> Match | None:
    """First file whose shebang is one of the trigger's interpreters, else None."""
    trigger = standard.meta.trigger
    if not isinstance(trigger, Trigger) or not trigger.shebangs:
        return None
    for file in files:
        interpreter = facts_of(file).shebang()
        if interpreter is None:
            continue
        for pattern in trigger.shebangs:
            if interpreter == pattern:
                return Match(standard.meta.id, f"shebang {pattern}", file)
    return None


def _match_dependencies(
    standard: Standard,
    files: list[str],
    facts_of: Callable[[str], _Facts],
) -> Match | None:
    """First pyproject.toml listing one of the trigger's dependencies, else None."""
    trigger = standard.meta.trigger
    if not isinstance(trigger, Trigger) or not trigger.dependencies:
        return None
    for file in files:
        if file != "pyproject.toml":
            continue
        names = facts_of(file).dependencies()
        if not names:
            continue
        for pattern in trigger.dependencies:
            if _normalize_name(pattern) in names:
                return Match(standard.meta.id, f"dependency {pattern}", file)
    return None


def match_files(library: list[Standard], root: Path, files: list[str]) -> list[Match]:
    """Which standards the given files bring into play, one match per standard."""
    warned: set[str] = set()
    cache: dict[str, _Facts] = {}

    def facts_of(name: str) -> _Facts:
        """Facts of one file, built at most once per call."""
        found = cache.get(name)
        if found is None:
            found = _Facts(root, name, warned)
            cache[name] = found
        return found

    matches: list[Match] = []
    for standard in library:
        if Scope.code not in standard.meta.applies_to:
            continue
        trigger = standard.meta.trigger
        if trigger == "always":
            matches.append(Match(standard.meta.id, "always", None))
        elif isinstance(trigger, Trigger):
            found = (
                _match_paths(standard, files)
                or _match_imports(standard, files, facts_of)
                or _match_shebangs(standard, files, facts_of)
                or _match_dependencies(standard, files, facts_of)
            )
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
