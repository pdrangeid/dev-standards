"""Compile a workspace or a single repo: compute file contents, then apply or diff.

``plan_render`` never writes; it reads the current files whose hand-written or
unrelated content must survive. ``generate`` and ``generate --check`` are built on the
same plan, so a generate followed by a check can never disagree.

Ownership of the shared files (agent files are described in ``dev_standards.adapters``):
  fully generated  .mcp.json, .env.example, .dev-standards-manifest.json,
                   .session/_template.md, .session/specs/adr/_template.md
  marker regions   AGENTS.md (only <!-- BEGIN/END GENERATED: name --> regions)
  ensure-lines     .gitignore (missing required lines appended, nothing removed)
  create-if-absent .session/specs/adr/index.md, .session/archive/.gitkeep

AGENTS.md is the compact bootstrap file, the detailed standards are fully generated in
docs/standards/, and docs/STATUS.md is created if absent. A single repo gets the same
files except .mcp.json, .env.example and the repo map. A plan value of None means the
file must not exist; see ``adapters.models`` for the other non-text values.

An agent that is turned off has its files released: deleted, or stripped of our keys
where the user's own content shares the file.
"""

import logging
import os
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from dev_standards.adapters import ADAPTERS
from dev_standards.adapters.base import AdapterError, dump_json
from dev_standards.adapters.models import Desired, Link, Remainder, Script
from dev_standards.standards.library import read_template
from dev_standards.standards.models import StandardsError
from dev_standards.standards.render import (
    GENERATED_MARK,
    TEMPLATE_NAME,
    render_bootstrap,
)

from .manifest import MANIFEST_NAME, Manifest, changed_sources, digest, load_manifest
from .models import (
    REPO_YAML_NAME,
    YAML_NAME,
    RepoTarget,
    Workspace,
    WorkspaceError,
)
from .registry import lookup_purpose
from .selection import chosen_standards, file_reasons

logger = logging.getLogger(__name__)

MARKER_RE = re.compile(r"<!-- (BEGIN|END) GENERATED: ([A-Za-z0-9_-]+) -->")
NOTES_STUB = (
    "## Notes\n\n(hand-written; preserved on re-render. Keep it short: Next Steps and "
    "Technical Debt live in docs/STATUS.md, the Review Log in .session/archive/.)\n"
)
REPO_STUB = (
    "## Project-Specific\n\n(hand-written; preserved by generate. Keep it short: Next "
    "Steps and\nTechnical Debt live in docs/STATUS.md, the Review Log in "
    ".session/archive/.)\n"
)
# First line of an AGENTS.md written by the retired refresh script.
LEGACY_MARK = "<!-- AUTO-GENERATED:"
STATUS_STUB = "# Status\n\n## Next Steps\n\n## Technical Debt\n"
GITIGNORE_LINES = [".env"]  # plus each enabled adapter's own lines
REGISTRY_SOURCE = "repo registry"


@dataclass(frozen=True)
class Drift:
    """One file whose on-disk content differs from what a render would produce."""

    path: str
    kind: str  # "missing" | "modified" | "stale" (should be removed)
    cause: str = ""  # which canonical source explains it
    hand_edited: bool | None = None  # edited by hand / not / unknown


# --- AGENTS.md marker regions ------------------------------------------------


def region_block(name: str, body: str) -> str:
    """Wrap ``body`` in BEGIN/END markers for region ``name``."""
    inner = body.strip("\n")
    return f"<!-- BEGIN GENERATED: {name} -->\n{inner}\n<!-- END GENERATED: {name} -->"


def _find_region(text: str, name: str) -> tuple[int, int] | None:
    """Return (start, end) offsets of region ``name`` including markers, or None.

    Raises WorkspaceError if the markers are unbalanced, duplicated or out of order —
    we refuse to guess rather than risk overwriting hand-written text.
    """
    begins = [
        m
        for m in MARKER_RE.finditer(text)
        if m.group(2) == name and m.group(1) == "BEGIN"
    ]
    ends = [
        m
        for m in MARKER_RE.finditer(text)
        if m.group(2) == name and m.group(1) == "END"
    ]
    if not begins and not ends:
        return None
    if len(begins) != 1 or len(ends) != 1 or begins[0].start() > ends[0].start():
        raise WorkspaceError(
            f"AGENTS.md region '{name}' has malformed markers "
            f"({len(begins)} BEGIN, {len(ends)} END); fix or remove them by hand"
        )
    return begins[0].start(), ends[0].end()


def _insert_region(text: str, block: str) -> str:
    """Insert a region before the hand-written section (outside regions), or append."""
    last_end = max(
        (m.end() for m in MARKER_RE.finditer(text) if m.group(1) == "END"), default=0
    )
    notes = re.compile(r"(?m)^## (Notes|Project-Specific)\s*$").search(text, last_end)
    if notes:
        return text[: notes.start()] + block + "\n\n" + text[notes.start() :]
    logger.debug(
        "No hand-written section found after generated regions; appending region"
    )
    return text.rstrip("\n") + "\n\n" + block + "\n"


def _drop_region(text: str, name: str) -> str:
    """Remove region ``name`` and the blank lines after it, if present."""
    span = _find_region(text, name)
    if span is None:
        return text
    return text[: span[0]] + text[span[1] :].lstrip("\n")


def merge_regions(
    existing: str | None,
    regions: dict[str, str | None],
    stub: str = NOTES_STUB,
) -> str:
    """Replace each region's contents in ``existing``; hand-written text is untouched.

    A missing file starts from the bare Notes ``stub``, so the same code path creates
    and updates. A region absent from an existing file is inserted before Notes, and a
    region whose body is None is removed.
    """
    text = existing if existing is not None else stub
    for name, body in regions.items():
        if body is None:
            text = _drop_region(text, name)
            continue
        block = region_block(name, body)
        span = _find_region(text, name)
        if span is None:
            logger.debug(f"AGENTS.md region '{name}' absent; inserting")
            text = _insert_region(text, block)
        else:
            text = text[: span[0]] + block + text[span[1] :]
    return text


def generated_regions(text: str) -> str:
    """The generated regions of ``text``, markers included, in order of appearance."""
    parts: list[str] = []
    start: int | None = None
    for m in MARKER_RE.finditer(text):
        if m.group(1) == "BEGIN":
            start = m.start()
        elif start is not None:
            parts.append(text[start : m.end()])
            start = None
    return "\n".join(parts)


# --- Individual file renderers ---------------------------------------------------


def _cell(value: str) -> str:
    """Make ``value`` safe for a single markdown table cell."""
    return " ".join(value.split()).replace("|", "\\|")


def repo_map(ws: Workspace) -> str:
    """Markdown table of repos; role comes from registry YAML, else ``role`` in yaml."""
    rows = ["## Repos", "", "| Repo | Path | Role |", "|---|---|---|"]
    for repo in ws.repos:
        role = (
            lookup_purpose(repo.name, ws.registry_dir)
            or repo.role
            or "(no description)"
        )
        rows.append(
            f"| {_cell(repo.name)} | {_cell(str(ws.repo_path(repo)))} | {_cell(role)} |"
        )
    return "\n".join(rows)


def render_env_example(ws: Workspace) -> str:
    """``.env.example`` — the variable names each configured server needs, no values."""
    names: list[str] = []
    for server in ws.mcp.servers:
        if server.profile:
            names += [n for n in server.profile.secret_vars if n not in names]
    if not names:
        return "# No credentials required by the configured MCP servers.\n"
    return "".join(f"{n}=\n" for n in names)


def render_gitignore(existing: str | None, extra: Sequence[str] = ()) -> str:
    """Append any required ignore lines that are missing; never remove anything."""
    text = existing or ""
    present = {line.strip() for line in text.splitlines()}
    missing = [line for line in [*GITIGNORE_LINES, *extra] if line not in present]
    if not missing:
        return text
    if text and not text.endswith("\n"):
        text += "\n"
    return text + "\n".join(missing) + "\n"


def graph_access(ws: Workspace | RepoTarget) -> str:
    """The workspace's graph rules, derived from the ``graph`` section."""
    g = ws.graph
    if g is None:
        return ""
    lines = [f"Database: `{g.database}`."]
    if g.profile:
        lines.append(
            f"Pipeline tools connect through the lifeos-neo4j profile `{g.profile}`; "
            "the MCP server uses the database above."
        )
    if g.allow_writes:
        lines.append(
            "The MCP write tool is enabled (`graph.allow_writes`). Before an ad-hoc "
            "write, state what it creates or changes; record the result in the "
            "session ledger."
        )
    else:
        lines.append(
            "Ad-hoc Cypher is read-only. Graph writes happen only by running "
            "pipeline tools."
        )
    return " ".join(lines)


# --- Plan / apply / diff -----------------------------------------------------------


def _read_existing(path: Path) -> str | None:
    """Current file content, or None if the file does not exist."""
    try:
        return path.read_text()
    except FileNotFoundError:
        return None


@dataclass
class _Parts:
    """The standards text of a target, with the source files behind it."""

    body: str
    details: dict[str, str]
    agents_md_sources: dict[str, Path]  # label -> file
    detail_sources: dict[str, tuple[str, Path]]  # output path -> (label, file)


def _parts(
    ws: Workspace | RepoTarget, root: Path, library: Path, agents: Sequence[str]
) -> _Parts:
    """Compact AGENTS.md body and detailed files, from the canonical standards."""
    chosen = chosen_standards(ws, root, library, agents)
    body, details = render_bootstrap(library, chosen, graph_access=graph_access(ws))
    label = {
        s.path: f"standards/{s.path.relative_to(library).as_posix()}" for s in chosen
    }
    # Every chosen standard feeds AGENTS.md: inline, or as a row of the pointer table.
    sources = {_template_label(TEMPLATE_NAME): library / "templates" / TEMPLATE_NAME}
    sources.update({label[s.path]: s.path for s in chosen})
    return _Parts(
        body=body,
        details=details,
        agents_md_sources=sources,
        detail_sources={
            s.output_path: (label[s.path], s.path)
            for s in chosen
            if s.output_path in details
        },
    )


def _template_label(name: str) -> str:
    return f"standards/templates/{name}"


def _stale_standards(
    root: Path, wanted: dict[str, str], skip: Sequence[str]
) -> dict[str, Desired]:
    """Generated files in docs/standards/ that this workspace no longer selects."""
    stale: dict[str, Desired] = {}
    for path in sorted((root / "docs" / "standards").glob("*.md")):
        rel = path.relative_to(root).as_posix()
        if rel in wanted or path.stem in skip:
            continue
        if path.read_text().startswith(GENERATED_MARK):
            stale[rel] = None
    return stale


def owner(rel: str) -> str | None:
    """The agent whose adapter may write ``rel``, if any."""
    return next((name for name, a in ADAPTERS.items() if a.owns(rel)), None)


def _released(
    ws: Workspace | RepoTarget,
    root: Path,
    old: Manifest,
    plan: dict[str, Desired],
    kept: set[str],
) -> dict[str, Desired]:
    """Agent files from the last generate that this workspace no longer produces."""
    released: dict[str, Desired] = {}
    for rel in old.files:
        adapter = owner(rel)
        if rel in plan or adapter is None or adapter in kept:
            continue
        current = _read_existing(root / rel)
        if current is None:
            if (root / rel).is_symlink():  # dangling
                released[rel] = None
            continue
        rest = ADAPTERS[adapter].release(rel, current, ws)
        if rest is None:
            released[rel] = None
        elif rest != current:
            released[rel] = Remainder(rest)
        else:
            logger.debug(f"{rel} holds only hand-written content; no longer managed")
    return released


def _agent_files(
    ws: Workspace | RepoTarget, root: Path, agents: Sequence[str]
) -> dict[str, Desired]:
    plan: dict[str, Desired] = {}
    for name in agents:
        plan.update(ADAPTERS[name].render(ws, root))
    return plan


def _hash_text(rel: str, text: str) -> str:
    """What the manifest hashes for ``rel``: AGENTS.md regions only, else the whole."""
    return generated_regions(text) if rel == "AGENTS.md" else text


def _hashable(rel: str, ws: Workspace | RepoTarget) -> bool:
    """Whether the manifest records a hash of what generate wrote to ``rel``."""
    adapter = owner(rel)
    return ADAPTERS[adapter].hashable(rel, ws) if adapter else True


def _build_manifest(
    ws: Workspace | RepoTarget,
    root: Path,
    library: Path,
    parts: _Parts,
    plan: dict[str, Desired],
) -> Manifest:
    """Record the sources behind each managed file, and the hash of what was written."""
    files: dict[str, list[str]] = {}
    paths = dict(parts.agents_md_sources)
    paths.update(dict(parts.detail_sources.values()))
    sources: dict[str, str] = {}
    config = ws.config_name
    yaml_text = _read_existing(root / config)
    # The yaml may not be in place yet (tests, a dry run); hash the parsed model then.
    sources[config] = digest(yaml_text or ws.model_dump_json())
    if ws.registry_dir:
        purposes = [lookup_purpose(r.name, ws.registry_dir) or "" for r in ws.repos]
        sources[REGISTRY_SOURCE] = digest("\n".join(purposes))
    for rel in plan:
        if rel == "AGENTS.md":
            files[rel] = [config, *parts.agents_md_sources]
            if ws.registry_dir:
                files[rel].append(REGISTRY_SOURCE)
        elif rel in parts.detail_sources:
            files[rel] = [parts.detail_sources[rel][0]]
        elif rel in SESSION_TEMPLATES:
            label = _template_label(SESSION_TEMPLATES[rel])
            paths[label] = library / "templates" / SESSION_TEMPLATES[rel]
            files[rel] = [label]
        else:
            files[rel] = [config]
    sources.update({label: digest(path.read_text()) for label, path in paths.items()})
    outputs: dict[str, str] = {}
    for rel in files:
        desired = plan[rel]
        if isinstance(desired, str) and _hashable(rel, ws):
            outputs[rel] = digest(_hash_text(rel, desired))
    return Manifest(sources=sources, files=files, outputs=outputs)


def _agents_md(ws: Workspace | RepoTarget, root: Path, body: str) -> str:
    """AGENTS.md with fresh generated regions and untouched hand-written text."""
    existing = _read_existing(root / "AGENTS.md")
    if ws.is_repo:
        if existing is not None and existing.startswith(LEGACY_MARK):
            raise WorkspaceError(
                f"{root / 'AGENTS.md'} still has the old layout; run "
                "dev-standards migrate"
            )
        regions = {
            "header": f"# {ws.name}\n\n{ws.description}".rstrip()
            + "\n\n<!-- Generated by `dev-standards generate` from "
            f"{ws.config_name}. Edit outside GENERATED regions only. -->",
            "standards": body,
        }
        return merge_regions(existing, regions, REPO_STUB)
    regions = {
        "header": f"# Workspace: {ws.name}\n\n{ws.description}".rstrip()
        + "\n\n<!-- Rendered by `dev-standards workspace render` from workspace.yaml. "
        "Edit outside GENERATED regions only. -->",
        "standards": body,
        "workspace-rules": None,  # a region of the retired full layout
        "repo-map": repo_map(ws),
    }
    return merge_regions(existing, regions, NOTES_STUB)


def plan_render(
    ws: Workspace | RepoTarget,
    root: Path,
    library: Path,
    agents: Sequence[str] | None = None,
) -> dict[str, Desired]:
    """Return ``{relative path: desired state}``; None means "must not exist".

    ``library`` is the ``standards/`` folder. ``agents`` replaces ``agents.enabled`` for
    this plan only. The files of an agent that the yaml enables but the override leaves
    out are then not part of the plan.
    """
    try:
        return _plan(ws, Path(root).resolve(), Path(library), agents)
    except (AdapterError, StandardsError) as e:
        raise WorkspaceError(str(e)) from e


def _plan(
    ws: Workspace | RepoTarget,
    root: Path,
    library: Path,
    agents: Sequence[str] | None,
) -> dict[str, Desired]:
    selected = list(agents if agents is not None else ws.agents.enabled)
    kept = set(ws.agents.enabled) - set(selected)
    old = load_manifest(root) or Manifest()
    parts = _parts(ws, root, library, selected)
    plan: dict[str, Desired] = {"AGENTS.md": _agents_md(ws, root, parts.body)}
    if not ws.is_repo:
        plan[".mcp.json"] = dump_json({"mcpServers": ws.mcp_servers(root)})
        plan[".env.example"] = render_env_example(ws)
    for rel, name in SESSION_TEMPLATES.items():
        plan[rel] = read_template(library, name)
    plan.update(parts.details)
    plan.update(_agent_files(ws, root, selected))
    released = _released(ws, root, old, plan, kept)
    manifest = _build_manifest(ws, root, library, parts, plan)
    for rel, sources in old.files.items():
        if owner(rel) in kept and rel not in manifest.files:
            manifest.files[rel] = sources
            for label in sources:
                if label in old.sources:
                    manifest.sources.setdefault(label, old.sources[label])
            if rel in old.outputs:
                manifest.outputs[rel] = old.outputs[rel]

    # Below: files that are not managed, so they are never reported stale.
    plan.update(released)
    plan.update(_stale_standards(root, parts.details, sorted(kept)))
    ignore = [line for name in selected for line in ADAPTERS[name].gitignore(ws)]
    plan[".gitignore"] = render_gitignore(_read_existing(root / ".gitignore"), ignore)
    plan.update(_create_only(root, library))
    if not (root / "docs/STATUS.md").exists():
        plan["docs/STATUS.md"] = STATUS_STUB
    plan[MANIFEST_NAME] = manifest.dump()
    return plan


# Templates owned by dev-standards; session files themselves are never in the plan.
SESSION_TEMPLATES = {
    ".session/_template.md": "session-template.md",
    ".session/specs/adr/_template.md": "adr-template.md",
}


def _create_only(root: Path, library: Path) -> dict[str, str]:
    """The ADR index and archive folder, only when they are absent."""
    wanted = {
        ".session/specs/adr/index.md": read_template(library, "adr-index-template.md"),
        ".session/archive/.gitkeep": "",
    }
    return {rel: text for rel, text in wanted.items() if not (root / rel).exists()}


def _matches(path: Path, desired: Desired) -> bool:
    """True if the file on disk is already in the desired state."""
    if desired is None:
        return not (path.exists() or path.is_symlink())
    if isinstance(desired, Link):
        return path.is_symlink() and os.readlink(path) == desired.target
    if isinstance(desired, Script) and not os.access(path, os.X_OK):
        return False
    return _read_existing(path) == desired


def _hand_edited(rel: str, path: Path, old: Manifest | None) -> bool | None:
    """Whether the file on disk differs from what the last generate wrote there."""
    if old is None:
        return None
    if not (path.exists() or path.is_symlink()):
        return False
    recorded = old.outputs.get(rel)
    if recorded is None:
        return None
    try:
        current = path.read_text()
    except (OSError, UnicodeDecodeError):
        return None
    return digest(_hash_text(rel, current)) != recorded


def diff_plan(
    root: Path, plan: dict[str, Desired], reasons: Mapping[str, str] | None = None
) -> list[Drift]:
    """Compare a plan with the folder on disk; empty list means no drift.

    The manifest only records the last generate, so it is not itself drift. ``reasons``
    says for an output path why the repo's files select it.
    """
    root = Path(root)
    reasons = reasons or {}
    old = load_manifest(root)
    recorded = plan.get(MANIFEST_NAME)
    new = (
        Manifest.model_validate_json(recorded)
        if isinstance(recorded, str)
        else Manifest()
    )
    config = next((n for n in (REPO_YAML_NAME, YAML_NAME) if n in new.sources), "")
    drift = []
    for rel, desired in plan.items():
        path = root / rel
        if rel == MANIFEST_NAME or _matches(path, desired):
            continue
        if desired is None or isinstance(desired, Remainder):
            kind = "stale"
        elif not (path.exists() or path.is_symlink()):
            kind = "missing"
        else:
            kind = "modified"
        hand = _hand_edited(rel, path, old)
        cause = _cause(rel, kind, old, new, config, hand)
        if (
            kind == "missing"
            and rel in reasons
            and (old is None or rel not in old.files)
        ):
            cause = (
                f"the repo's files bring it in: {reasons[rel]}; "
                f"generated from {', '.join(new.files.get(rel, [config]))}"
            )
        drift.append(Drift(rel, kind, cause, hand))
    return drift


def drift_of(
    ws: Workspace | RepoTarget,
    root: Path,
    library: Path,
    plan: dict[str, Desired],
) -> list[Drift]:
    """``diff_plan`` that also names the file behind each newly selected standard."""
    try:
        reasons = file_reasons(ws, root, library)
    except StandardsError as e:
        raise WorkspaceError(str(e)) from e
    return diff_plan(root, plan, reasons)


def _cause(
    rel: str,
    kind: str,
    old: Manifest | None,
    new: Manifest,
    config: str,
    hand: bool | None,
) -> str:
    """Name the canonical source behind one difference."""
    if kind == "stale":
        adapter = owner(rel)
        what = f"{adapter} files" if adapter else "standards"
        text = f"{config} no longer selects these {what}"
        if not adapter and config == REPO_YAML_NAME:
            text += ", by its config or by the repo's files"
        if hand:
            return f"{text}; edited by hand since the last generate"
        return text
    origin = ", ".join(new.files.get(rel, [config]))
    if old is None:
        return f"no manifest yet; generated from {origin}"
    if kind == "missing" and rel in old.files:
        return f"deleted since the last generate; generated from {origin}"
    changed = changed_sources(rel, old, new)
    if changed:
        if hand:
            return (
                "edited by hand since the last generate, and its sources changed "
                f"too: {', '.join(changed)}"
            )
        return f"changed since the last generate: {', '.join(changed)}"
    if kind == "missing":
        return f"generated from {origin}"
    if hand:
        return (
            "sources unchanged, so the file was edited by hand; "
            f"generated from {origin}"
        )
    if hand is False:
        return (
            "sources unchanged and no hand edit, so dev-standards itself was "
            f"updated; generated from {origin}"
        )
    return (
        "sources unchanged, so the file was edited by hand or dev-standards itself "
        f"was updated; generated from {origin}"
    )


def apply_plan(root: Path, plan: dict[str, Desired]) -> list[str]:
    """Write files that differ, remove stale ones; return the changed paths."""
    changed = []
    for rel, desired in plan.items():
        path = Path(root) / rel
        if _matches(path, desired):
            logger.debug(f"Unchanged: {rel}")
            continue
        changed.append(rel)
        # Replace a symlink rather than write through it into another file.
        if desired is None or isinstance(desired, Link) or path.is_symlink():
            path.unlink(missing_ok=True)
        if desired is None:
            _prune_empty(path.parent, Path(root))
            logger.debug(f"Removed: {rel}")
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(desired, Link):
            path.symlink_to(desired.target)
        else:
            path.write_text(desired)
        if isinstance(desired, Script):
            path.chmod(0o755)
        logger.debug(f"Wrote: {rel}")
    return changed


def _prune_empty(folder: Path, root: Path) -> None:
    """Remove folders a deletion left empty, up to but not including ``root``."""
    while folder != root and folder.is_dir() and not any(folder.iterdir()):
        folder.rmdir()
        folder = folder.parent
