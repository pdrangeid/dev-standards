"""``dev-standards standards`` commands: lint, size, triggers."""

import json
import logging
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table
from rich.text import Text

from dev_standards.logging_setup import configure_logging
from dev_standards.workspace.models import WorkspaceError

from .library import default_root, lint_library, standard_files
from .models import StandardsError
from .preview import State, preview_repo
from .render import FAIL_BYTES, WARN_BYTES, size_status

logger = logging.getLogger(__name__)
console = Console()
standards_app = typer.Typer(
    help="Validate the canonical standards and AGENTS.md size budgets."
)

_DEBUG = typer.Option(False, "--debug", help="Enable debug logging.")
_ROOT = typer.Option(
    None, "--standards-dir", help="standards/ directory (default: this checkout)."
)


@standards_app.command("lint")
def lint(standards_dir: Path | None = _ROOT, debug: bool = _DEBUG) -> None:
    """Validate every canonical standard. Exits 1 on any problem."""
    configure_logging(debug)
    root = (standards_dir or default_root()).resolve()
    problems = lint_library(root)
    for problem in problems:
        console.print(f"❌ {problem}", markup=False, soft_wrap=True)
    count = len(standard_files(root))
    status = "fail" if problems else "pass"
    logger.info(f"SUMMARY standards={count} errors={len(problems)} status={status}")
    if problems:
        raise typer.Exit(1)
    console.print(f"✅ {count} standards valid")


@standards_app.command("size")
def size(
    paths: list[Path] = typer.Argument(..., help="AGENTS.md files to measure."),
    debug: bool = _DEBUG,
) -> None:
    """Check AGENTS.md sizes: warn above 18,000 bytes, exit 1 at 24,000 or more."""
    configure_logging(debug)
    counts = {"ok": 0, "warn": 0, "fail": 0}
    for path in paths:
        try:
            nbytes, status = size_status(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError) as e:
            logger.error(f"Failed to measure {path}: {e}")
            console.print(f"❌ {path}: {e}", markup=False, soft_wrap=True)
            counts["fail"] += 1
            continue
        counts[status] += 1
        icon = {"ok": "✅", "warn": "⚠️ ", "fail": "❌"}[status]
        console.print(f"{icon} {path}: {nbytes:,} bytes", markup=False, soft_wrap=True)
    logger.info(
        f"SUMMARY files={len(paths)} ok={counts['ok']} warnings={counts['warn']} "
        f"errors={counts['fail']} warn_bytes={WARN_BYTES} fail_bytes={FAIL_BYTES}"
    )
    if counts["fail"]:
        raise typer.Exit(1)


@standards_app.command("triggers")
def triggers(
    repos: list[Path] = typer.Argument(..., help="Repo folders to preview."),
    as_json: bool = typer.Option(False, "--json", help="Print one JSON document."),
    standards_dir: Path | None = _ROOT,
    debug: bool = _DEBUG,
) -> None:
    """Show which standards each repo has and which its files bring into play."""
    configure_logging(debug)
    library = (standards_dir or default_root()).resolve()
    entries: list[dict] = []
    errors = adds = unmatched = 0
    for folder in repos:
        root = folder.expanduser().resolve()
        name = root.name
        try:
            rows = preview_repo(library, root)
        except (WorkspaceError, StandardsError, OSError) as exc:
            errors += 1
            logger.error(f"{name}: {exc}")
            if as_json:
                entries.append(
                    {
                        "repo": name,
                        "path": str(root),
                        "error": str(exc),
                        "rows": [],
                    }
                )
            else:
                console.print(f"❌ {name}: {exc}", markup=False, soft_wrap=True)
            continue
        adds += sum(1 for row in rows if row.state == State.add)
        unmatched += sum(1 for row in rows if row.state == State.unmatched)
        if as_json:
            entries.append(
                {
                    "repo": name,
                    "path": str(root),
                    "error": None,
                    "rows": [
                        {
                            "standard": row.standard,
                            "state": row.state.value,
                            "reason": row.reason,
                            "file": row.file,
                        }
                        for row in rows
                    ],
                }
            )
        else:
            table = Table(title=Text(name))
            table.add_column("Standard")
            table.add_column("State")
            table.add_column("Reason")
            table.add_column("File")
            for row in rows:
                table.add_row(
                    Text(row.standard),
                    Text(row.state.value),
                    Text("" if row.reason is None else row.reason),
                    Text("" if row.file is None else row.file),
                )
            console.print(table)
    logger.info(
        f"SUMMARY repos={len(repos)} add={adds} unmatched={unmatched} errors={errors}"
    )
    if as_json:
        typer.echo(json.dumps(entries))
    if errors:
        raise typer.Exit(1)
