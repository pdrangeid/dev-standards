"""``dev-standards refresh`` commands: check every managed folder, write nothing."""

import logging
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table
from rich.text import Text

from dev_standards.logging_setup import configure_logging
from dev_standards.workspace.generate import library_dir
from dev_standards.workspace.models import WorkspaceError

from .check import check_targets
from .managed import ManagedError, load_managed, managed_path
from .models import Outcome, RefreshReport, TargetResult

logger = logging.getLogger(__name__)
console = Console()
refresh_app = typer.Typer(help="Check every folder in the managed list.")

_MANAGED = typer.Option(
    None,
    "--managed",
    help="Managed list (default: managed.yaml in the registry hub).",
)
_STANDARDS_DIR = typer.Option(
    None,
    "--standards-dir",
    help="standards/ directory (default: $DEV_STANDARDS_DIR or this checkout).",
)
_DEBUG = typer.Option(False, "--debug", help="Enable debug logging.")


@refresh_app.callback()
def refresh_callback() -> None:
    """Keep ``check`` a sub-command of ``refresh``."""


def _cannot_start(e: Exception) -> "typer.Exit":
    """Report why the run could not start and return the exit to raise."""
    logger.error(str(e))
    console.print(f"[bold red]❌ {e}[/bold red]")
    return typer.Exit(2)


def _log_result(result: TargetResult) -> None:
    """Log one target's outcome at its severity."""
    message = f"{result.path} {result.outcome.value} {result.reason}".rstrip()
    if result.outcome is Outcome.FAILED:
        logger.error(message)
    elif result.outcome in (Outcome.STALE, Outcome.REVIEW_REQUIRED) or (
        result.outcome is Outcome.SKIPPED and result.enabled
    ):
        logger.warning(message)
    else:
        logger.info(message)


def _report(report: RefreshReport) -> None:
    """Print the table and the changes, and log every target plus the summary."""
    if report.standards_problem:
        message = (
            "The dev-standards checkout is not ready for a refresh: "
            f"{report.standards_problem}"
        )
        logger.warning(message)
        console.print(Text(message, style="yellow"))
    table = Table(title="Refresh check")
    table.add_column("Target")
    table.add_column("Kind")
    table.add_column("Outcome")
    table.add_column("Reason")
    for result in report.results:
        table.add_row(
            Text(result.name),
            result.kind or "-",
            result.outcome.value,
            Text(result.reason),
        )
    console.print(table)
    for result in report.results:
        if result.outcome not in (Outcome.STALE, Outcome.REVIEW_REQUIRED):
            continue
        for change in result.changes:
            console.print(
                f"  {result.name}: {change.path} ({change.kind})", markup=False
            )
            console.print(f"      {change.cause}", markup=False)
    for result in report.results:
        _log_result(result)
    counts = report.counts()
    logger.info(
        f"SUMMARY action=refresh-check targets={len(report.results)} "
        f"current={counts['current']} stale={counts['stale']} "
        f"updated={counts['updated']} review_required={counts['review_required']} "
        f"skipped={counts['skipped']} failed={counts['failed']}"
    )


@refresh_app.command("check")
def check(
    managed: Path | None = _MANAGED,
    standards_dir: Path | None = _STANDARDS_DIR,
    debug: bool = _DEBUG,
) -> None:
    """Check every folder in the managed list; write nothing."""
    configure_logging(debug)
    try:
        library = library_dir(standards_dir)
        managed_list = load_managed(managed_path(managed))
    except (WorkspaceError, ManagedError) as e:
        raise _cannot_start(e) from e
    report = check_targets(managed_list, library)
    _report(report)
    raise typer.Exit(report.exit_code)
