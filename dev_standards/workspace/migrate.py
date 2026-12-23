"""``dev-standards migrate``: move a repo from the old inline layout to the compact one.

The old ``AGENTS.md`` was written by ``refresh-dev-standards.sh``: every rule inline
above ``## Project-Specific``, the repo's own text below it. This writes
``repo-standards.yaml`` from its header, moves Next Steps, Technical Debt and the Review
Log out word for word, keeps the rest of the hand-written text, and runs the normal
generate.
"""

import logging
import re
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import typer
import yaml
from rich.console import Console

from dev_standards.adapters import ADAPTERS
from dev_standards.adapters.base import AdapterError
from dev_standards.logging_setup import configure_logging
from dev_standards.registry.models import RegistryError, load_entry, registry_filename
from dev_standards.standards.render import GENERATED_MARK, size_status

from .generate import fail, library_dir, parse_agents
from .models import REPO_YAML_NAME, YAML_NAME, WorkspaceError, load_target
from .render import LEGACY_MARK, apply_plan, plan_render

logger = logging.getLogger(__name__)
console = Console()

STATUS = "docs/STATUS.md"
ARCHIVE = ".session/archive/review-log-{year}.md"
_HEADER = re.compile(
    r"^<!-- AUTO-GENERATED: base(?::(?P<base>[a-z0-9-]+)|@\S+)? "
    r"\+ modules\[(?P<modules>[^\]]*)\]"
)
_OWN = re.compile(r"(?m)^## Project-Specific[^\n]*\n")
_FENCE = re.compile(r"^\s*(```|~~~)")
_NEXT = {"next steps"}
_DEBT = {"technical debt", "tech debt", "known issues / tech debt"}
_LOG = {"review log"}
# An entry starts with its date: `**2026-01-31 — Title**` or `- 2026-01-31 — text`.
_ENTRY = re.compile(r"^(?:- )?(?:\*\*)?(\d{4})-(\d{2})-(\d{2})\b")


@dataclass
class Migration:
    """Everything the migration will write, computed before anything is written."""

    config: str
    agents_md: str  # hand-written part only; generate adds the regions
    files: dict[str, str] = field(default_factory=dict)  # status and archives
    moved: list[str] = field(default_factory=list)


def split_sections(text: str) -> list[tuple[str | None, str]]:
    """Split at ``###`` (or higher) headings outside code fences.

    Returns ``(heading, block)`` pairs whose blocks concatenate back to ``text``.
    """
    sections: list[tuple[str | None, list[str]]] = [(None, [])]
    fenced = False
    for line in text.splitlines(keepends=True):
        if _FENCE.match(line):
            fenced = not fenced
        elif not fenced and re.match(r"^#{1,3} ", line):
            title = line.lstrip("#").strip() if line.startswith("### ") else None
            sections.append((title, []))
        sections[-1][1].append(line)
    return [(title, "".join(lines)) for title, lines in sections]


def split_log(body: str) -> dict[str, list[str]] | None:
    """``{year: entries, oldest first}``; None if some text has no dated entry."""
    entries: list[tuple[str, list[str]]] = []
    for line in body.strip("\n").splitlines():
        if match := _ENTRY.match(line):
            entries.append(("-".join(match.groups()), [line]))
        elif entries:
            entries[-1][1].append(line)
        elif line.strip():
            return None
    if len(entries) > 1 and entries[0][0] > entries[-1][0]:
        entries.reverse()  # this log was kept newest first
    entries.sort(key=lambda e: e[0])  # stable: same-day entries keep their order
    years: dict[str, list[str]] = {}
    for date, lines in entries:
        years.setdefault(date[:4], []).append("\n".join(lines).strip("\n"))
    return years


def _body(block: str) -> str:
    """A section without its heading line."""
    return block.partition("\n")[2].strip("\n")


def _purpose(root: Path) -> str:
    """The repo's one-line purpose from its registry file, if it has one."""
    path = root / registry_filename(root.name)
    if not path.is_file():
        return ""
    try:
        return load_entry(path).purpose
    except RegistryError as e:
        logger.debug(f"No description from {path}: {e}")
        return ""


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def plan_migration(root: Path, agents: list[str]) -> Migration:
    """Work out the new files from the old AGENTS.md. Writes nothing."""
    for name in (REPO_YAML_NAME, YAML_NAME):
        if (root / name).exists():
            raise WorkspaceError(
                f"{root} already has {name}; use dev-standards generate"
            )
    text = _read(root / "AGENTS.md")
    header = _HEADER.match(text)
    if not header:
        raise WorkspaceError(
            f"{root / 'AGENTS.md'} is missing or does not start with '{LEGACY_MARK} "
            f"base + modules[...]'. Write {REPO_YAML_NAME} by hand instead"
        )
    own = _OWN.search(text)
    if own is None:
        raise WorkspaceError(
            "AGENTS.md has no '## Project-Specific' heading, so generated and "
            "hand-written text cannot be told apart; restore it first"
        )

    kept, status, logs, moved = [], {"next": [], "debt": []}, {}, []
    for title, block in split_sections(text[own.end() :]):
        key = (title or "").lower()
        if key in _NEXT | _DEBT:
            status["next" if key in _NEXT else "debt"].append(_body(block))
            moved.append(f"{title} -> {STATUS}")
        elif key in _LOG and (years := split_log(_body(block))) is not None:
            for year, entries in years.items():
                logs.setdefault(year, []).extend(entries)
                moved.append(
                    f"{title}: {len(entries)} entries -> {ARCHIVE.format(year=year)}"
                )
        else:
            kept.append(block)
    own_text = re.sub(
        r"\A\s*(?:> [^\n]*\n)*> [^\n]*refresh-(?:dev-standards|claude)\.sh[^\n]*\n"
        r"(?:> [^\n]*\n)*",
        "\n",
        "".join(kept),
    )

    files: dict[str, str] = {}
    if any(status.values()):
        if (root / STATUS).exists():
            raise WorkspaceError(f"{STATUS} already exists; merge it by hand first")
        parts = [
            "# Status",
            "## Next Steps",
            *status["next"],
            "## Technical Debt",
            *status["debt"],
        ]
        files[STATUS] = "\n\n".join(p for p in parts if p) + "\n"
    for year, entries in logs.items():
        rel = ARCHIVE.format(year=year)
        old = _read(root / rel).rstrip("\n") or f"# Review Log Archive — {year}"
        files[rel] = "\n\n".join([old, *entries]) + "\n"

    modules = [m.strip() for m in header["modules"].split(",") if m.strip()]
    data = {
        "name": root.name,
        "description": _purpose(root),
        "standards": {"base": header["base"] or "python", "modules": modules},
        "agents": {"enabled": agents},
    }
    config = (
        "# repo-standards.yaml — which dev-standards this repo gets. After an edit:\n"
        "#   dev-standards generate   (--check reports drift, writes nothing)\n"
        + yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=88)
    )
    agents_md = f"## Project-Specific\n\n{own_text.strip(chr(10))}\n"
    return Migration(config=config, agents_md=agents_md, files=files, moved=moved)


def _require_clean(root: Path) -> None:
    """Refuse unless git can undo the migration."""
    done = subprocess.run(
        ["git", "-C", str(root), "status", "--porcelain"],
        capture_output=True,
        text=True,
    )
    if done.returncode != 0:
        raise WorkspaceError(
            f"{root} is not a git repo, so a migration can't be undone"
        )
    if done.stdout.strip():
        raise WorkspaceError(
            f"{root} has uncommitted changes; commit or stash them first, so that the "
            "migration can be reviewed and undone on its own"
        )


def _preview(root: Path, migration: Migration, library: Path) -> str:
    """Render in a scratch folder: the final AGENTS.md, or an error, nothing done."""
    with tempfile.TemporaryDirectory() as scratch:
        folder = Path(scratch)
        (folder / REPO_YAML_NAME).write_text(migration.config)
        (folder / "AGENTS.md").write_text(migration.agents_md)
        target = load_target(folder)
        plan = plan_render(target, folder, library)
    for rel in plan:
        current = root / rel
        if rel.startswith("docs/standards/") and current.is_file():
            if not _read(current).startswith(GENERATED_MARK):
                raise WorkspaceError(
                    f"{rel} exists and was not generated; move it first"
                )
    for name in target.agents.enabled:
        try:
            ADAPTERS[name].render(target, root)  # reads and merges, writes nothing
        except AdapterError as e:
            raise WorkspaceError(str(e)) from e
    return str(plan["AGENTS.md"])


def migrate(
    path: Path = typer.Argument(Path("."), help="Repo on the old AGENTS.md layout."),
    agents: str = typer.Option("claude", "--agents", help="Agents to enable."),
    dry_run: bool = typer.Option(
        False, "--dry-run", help="Show what would move; write nothing."
    ),
    standards_dir: Path | None = typer.Option(
        None, "--standards-dir", help="standards/ directory (default: this checkout)."
    ),
    debug: bool = typer.Option(False, "--debug", help="Enable debug logging."),
) -> None:
    """Move a single repo to repo-standards.yaml and the compact AGENTS.md."""
    configure_logging(debug)
    root = path.resolve()
    try:
        library = library_dir(standards_dir)
        migration = plan_migration(root, parse_agents(agents) or [])
        if not dry_run:
            _require_clean(root)
        result = _preview(root, migration, library)
        old_size = len((root / "AGENTS.md").read_bytes())
        if not dry_run:
            for rel, text in {
                REPO_YAML_NAME: migration.config,
                "AGENTS.md": migration.agents_md,
                **migration.files,
            }.items():
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                (root / rel).write_text(text, encoding="utf-8")
            target = load_target(root)
            apply_plan(root, plan_render(target, root, library))
    except (WorkspaceError, OSError, UnicodeDecodeError) as e:
        raise fail(e) from e

    for line in migration.moved:
        console.print(f"  🌿 {line}", markup=False, soft_wrap=True)
    size, status = size_status(result)
    logger.info(
        f"SUMMARY repo={root.name} action=migrate dry_run={dry_run} "
        f"old_bytes={old_size} new_bytes={size} size={status}"
    )
    verb = "Would migrate" if dry_run else "Migrated"
    console.print(f"✅ {verb} {root.name}: {old_size:,} -> {size:,} bytes")
    if status != "ok":
        console.print("⚠️  AGENTS.md is still large. Biggest hand-written sections:")
        blocks = split_sections(migration.agents_md)
        for title, block in sorted(blocks, key=lambda b: -len(b[1].encode()))[:5]:
            name = title or "(text before the first ### heading)"
            console.print(f"   {len(block.encode()):>7,}  {name}", markup=False)
        console.print("   Move them to docs/ and leave a link.")
    if not dry_run:
        console.print("Review the diff, then commit. Nothing was committed.")
    if status == "fail":
        raise typer.Exit(1)
