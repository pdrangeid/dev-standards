"""Load and lint the ``standards/`` library.

Layout: ``canonical/bootstrap/`` and ``canonical/detailed/`` hold agent-neutral rules,
``agent-specific/`` holds the runtime-specific ones, ``templates/`` the AGENTS.md
template.
"""

import logging
import os
import re
from pathlib import Path

import yaml
from pydantic import ValidationError

from .models import Classification, LoadMode, Standard, StandardMeta, StandardsError
from .rules import lint_rules

logger = logging.getLogger(__name__)

LIBRARY_ENV = "DEV_STANDARDS_DIR"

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


def default_root() -> Path:
    """``standards/`` in this checkout."""
    return Path(__file__).resolve().parents[2] / "standards"


def resolve_library(override: Path | None = None) -> Path:
    """Locate ``standards/``: explicit option, then env var, then the checkout."""
    root = Path(override or os.environ.get(LIBRARY_ENV) or default_root()).resolve()
    if not (root / "templates").is_dir():
        raise StandardsError(
            f"No standards library at {root} (templates/ missing). Install "
            f"dev-standards editable from a checkout, or set {LIBRARY_ENV}."
        )
    logger.debug(f"Using standards from {root}")
    return root


def read_template(root: Path, name: str) -> str:
    """A file of ``templates/``, byte-for-byte."""
    try:
        return (root / "templates" / name).read_text(encoding="utf-8")
    except OSError as e:
        raise StandardsError(f"Cannot read template {name}: {e}") from e


def module_names(root: Path) -> set[str]:
    """Every selectable module."""
    return {s.meta.module for s in load_library(root) if s.meta.module}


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


def _lint_one(std: Standard, root: Path) -> list[str]:
    """Problems in one standard that the frontmatter schema can't see."""
    rel = std.path.relative_to(root)
    folder = rel.parent.as_posix()
    problems = []
    if std.meta.load_mode is not _DIRS[folder]:
        problems.append(f"{rel}: {folder}/ needs load_mode {_DIRS[folder].value}")
    if std.meta.trigger is None:
        problems.append(f"{rel}: no trigger (always, manual, or a mapping)")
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
    if len(loaded) == len(standard_files(root)):
        # Only with every standard loaded: a standard that failed to load would
        # otherwise be reported as an unknown standard.
        problems += lint_rules(root, loaded)
    return problems
