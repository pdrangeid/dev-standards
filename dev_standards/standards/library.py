"""Load and lint the ``standards/`` library.

Layout: ``canonical/bootstrap/`` and ``canonical/detailed/`` hold agent-neutral rules,
``agent-specific/`` holds the runtime-specific ones, ``templates/`` the AGENTS.md
template.
"""

import hashlib
import logging
import re
from pathlib import Path

import yaml
from pydantic import ValidationError

from .models import Classification, LoadMode, Standard, StandardMeta, StandardsError

logger = logging.getLogger(__name__)

LOCK_NAME = "legacy.lock.yaml"
LEGACY_GLOBS = ("claude/base-src/*.md", "claude/modules/*.md")

# Directory -> the load mode its files must declare.
_DIRS = {
    "canonical/bootstrap": LoadMode.bootstrap,
    "canonical/detailed": LoadMode.on_demand,
    "agent-specific": LoadMode.on_demand,
}
# Runtime names and files that canonical rule text must not mention.
_AGENT_TERMS = re.compile(
    r"\b(claude|anthropic|antigravity|agy|copilot|gemini|cursor|windsurf|cline|codex)\b",
    re.IGNORECASE,
)
# A heading or rule may override its file's tier with a trailing _(tier)_ marker.
_TIER_MARKER = re.compile(r"_\(([a-z-]+)\)_")
_INLINE_TIERS = {Classification.recommended, Classification.optional}
_FENCE = re.compile(r"^\s*(```|~~~)")


def default_root() -> Path:
    """``standards/`` in this checkout."""
    return Path(__file__).resolve().parents[2] / "standards"


def load_standard(path: Path) -> Standard:
    """Parse one standard; raise StandardsError on any problem."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as e:
        raise StandardsError(f"Cannot read {path}: {e}") from e
    lines = text.splitlines()
    close = next((i for i in range(1, len(lines)) if lines[i] == "---"), None)
    if not lines or lines[0] != "---" or close is None:
        raise StandardsError(f"{path}: missing YAML frontmatter")
    try:
        meta = StandardMeta.model_validate(yaml.safe_load("\n".join(lines[1:close])))
    except yaml.YAMLError as e:
        raise StandardsError(f"{path}: invalid YAML frontmatter: {e}") from e
    except ValidationError as e:
        problems = "; ".join(
            f"{'.'.join(str(p) for p in err['loc']) or 'frontmatter'}: {err['msg']}"
            for err in e.errors()
        )
        raise StandardsError(f"{path}: {problems}") from e
    body = "\n".join(lines[close + 1 :]).strip("\n")
    if not body:
        raise StandardsError(f"{path}: empty body")
    return Standard(meta=meta, body=body, path=path)


def standard_files(root: Path) -> list[Path]:
    """Every standard file under ``root``, in a stable order."""
    return [p for d in _DIRS for p in sorted((root / d).glob("*.md"))]


def load_library(root: Path) -> list[Standard]:
    """Load every standard, sorted by ``order`` then id."""
    files = standard_files(root)
    if not files:
        raise StandardsError(f"No standards found under {root}")
    logger.debug(f"Loading {len(files)} standards from {root}")
    return sorted(
        (load_standard(p) for p in files), key=lambda s: (s.meta.order, s.meta.id)
    )


def headings(text: str, level: int = 2) -> list[str]:
    """Headings of ``level`` in ``text``, ignoring fenced code blocks."""
    prefix, found, fenced = "#" * level + " ", [], False
    for line in text.splitlines():
        if _FENCE.match(line):
            fenced = not fenced
        elif not fenced and line.startswith(prefix):
            found.append(line[len(prefix) :].strip())
    return found


def legacy_fragments(repo_root: Path) -> list[Path]:
    """The ``claude/`` fragments the canonical standards were derived from."""
    return [p for g in LEGACY_GLOBS for p in sorted(repo_root.glob(g))]


def legacy_hashes(repo_root: Path) -> dict[str, str]:
    """``{relative path: sha256}`` of every legacy fragment."""
    return {
        p.relative_to(repo_root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in legacy_fragments(repo_root)
    }


def _lint_one(std: Standard, root: Path) -> list[str]:
    """Problems in one standard that the frontmatter schema can't see."""
    rel = std.path.relative_to(root)
    folder = rel.parent.as_posix()
    problems = []
    if std.meta.load_mode is not _DIRS[folder]:
        problems.append(f"{rel}: {folder}/ needs load_mode {_DIRS[folder].value}")
    in_agent_dir = folder == "agent-specific"
    if (std.meta.classification is Classification.agent_specific) != in_agent_dir:
        problems.append(
            f"{rel}: agent-specific standards, and only those, go in agent-specific/"
        )
    if not in_agent_dir:
        prose = f"{std.meta.title}\n{std.meta.summary}\n{std.body}"
        for term in sorted({m.group(0) for m in _AGENT_TERMS.finditer(prose)}):
            problems.append(f"{rel}: canonical text names an agent runtime ({term!r})")
    for tier in _TIER_MARKER.findall(std.body):
        if tier not in _INLINE_TIERS:
            problems.append(f"{rel}: unknown tier marker _({tier})_")
    return problems


def _lint_legacy(standards: list[Standard], root: Path) -> list[str]:
    """Legacy sections with no canonical standard, dead sources, unported edits."""
    repo_root = root.parent
    fragments = legacy_fragments(repo_root)
    if not fragments:
        logger.debug("No legacy fragments next to the library; skipping coverage")
        return []
    known = {
        f"{p.relative_to(repo_root).as_posix()}#{h}"
        for p in fragments
        for h in headings(p.read_text(encoding="utf-8"))
    }
    used = {ref for s in standards for ref in s.meta.sources}
    problems = [f"{ref}: no canonical standard covers it" for ref in known - used]
    problems += [
        f"{ref}: listed as a source but does not exist" for ref in used - known
    ]

    lock_path = root / LOCK_NAME
    lock = yaml.safe_load(lock_path.read_text()) if lock_path.is_file() else {}
    current = legacy_hashes(repo_root)
    for rel in sorted(set(current) | set(lock or {})):
        if current.get(rel) != (lock or {}).get(rel):
            problems.append(
                f"{rel}: changed since it was ported; port the change to standards/, "
                "then run `dev-standards standards lock`"
            )
    return sorted(problems)


def lint_library(root: Path) -> list[str]:
    """Every problem in the library; an empty list means it is valid."""
    problems, loaded = [], []
    for path in standard_files(root):
        try:
            loaded.append(load_standard(path))
        except StandardsError as e:
            problems.append(str(e))
    if not loaded and not problems:
        return [f"No standards found under {root}"]
    for std in loaded:
        problems += _lint_one(std, root)
    for attr in ("id", "output_path"):
        seen: dict[str, Path] = {}
        for std in loaded:
            if attr == "output_path" and std.meta.load_mode is LoadMode.bootstrap:
                continue  # bootstrap standards are not written as files
            key = std.meta.id if attr == "id" else std.output_path
            if key in seen:
                problems.append(f"duplicate {attr} {key}: {seen[key]} and {std.path}")
            seen[key] = std.path
    return problems + _lint_legacy(loaded, root)
