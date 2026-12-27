"""``dev-standards refresh`` commands: check every managed folder, and refresh it."""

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
from .managed import ManagedError, ManagedList, load_managed, managed_path
from .models import Outcome, RefreshReport, TargetResult
from .run import NotReady, refresh_targets

logger = logging.getLogger(__name__)
console = Console()
refresh_app = typer.Typer(
    help="Check every folder in the managed list, and refresh it."
)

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
    """Keep ``check`` and ``run`` sub-commands of ``refresh``."""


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


def _not_ready(problem: object) -> str:
    """The message shown when the dev-standards checkout cannot serve a refresh."""
    return f"The dev-standards checkout is not ready for a refresh: {problem}"


def _print_report(report: RefreshReport, title: str = "Refresh check") -> None:
    """Print the warning, the table and the changes; log nothing."""
    if report.standards_problem:
        console.print(Text(_not_ready(report.standards_problem), style="yellow"))
    table = Table(title=title)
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


def _log_report(report: RefreshReport, action: str) -> None:
    """Log every target and the one summary line of a finished run."""
    for result in report.results:
        _log_result(result)
    counts = report.counts()
    logger.info(
        f"SUMMARY action={action} targets={len(report.results)} "
        f"current={counts['current']} stale={counts['stale']} "
        f"updated={counts['updated']} review_required={counts['review_required']} "
        f"skipped={counts['skipped']} failed={counts['failed']}"
    )


def _load(managed: Path | None, standards_dir: Path | None) -> tuple[ManagedList, Path]:
    """The managed list and the standards folder; problems become exit code 2."""
    try:
        library = library_dir(standards_dir)
        managed_list = load_managed(managed_path(managed))
    except (WorkspaceError, ManagedError) as e:
        raise _cannot_start(e) from e
    return managed_list, library


@refresh_app.command("check")
def check(
    managed: Path | None = _MANAGED,
    standards_dir: Path | None = _STANDARDS_DIR,
    debug: bool = _DEBUG,
) -> None:
    """Check every folder in the managed list; write nothing."""
    configure_logging(debug)
    managed_list, library = _load(managed, standards_dir)
    report = check_targets(managed_list, library)
    if report.standards_problem:
        logger.warning(_not_ready(report.standards_problem))
    _print_report(report)
    _log_report(report, "refresh-check")
    raise typer.Exit(report.exit_code)


@refresh_app.command("run")
def run(
    managed: Path | None = _MANAGED,
    standards_dir: Path | None = _STANDARDS_DIR,
    dry_run: bool = typer.Option(
        False, "--dry-run", help="Check and print the plan; write nothing."
    ),
    yes: bool = typer.Option(
        False, "--yes", help="Do not ask; refresh the stale folders."
    ),
    debug: bool = _DEBUG,
) -> None:
    """Refresh the stale folders: write, commit, and push the repos."""
    configure_logging(debug)
    managed_list, library = _load(managed, standards_dir)
    report = check_targets(managed_list, library)
    if report.standards_problem:
        logger.warning(_not_ready(report.standards_problem))
        _print_report(report)
        raise typer.Exit(2)
    _print_report(report)
    if dry_run:
        console.print("Dry run: nothing was written.")
        _log_report(report, "refresh-run")
        raise typer.Exit(report.exit_code)
    stale = [r for r in report.results if r.outcome is Outcome.STALE]
    if not stale:
        _log_report(report, "refresh-run")
        raise typer.Exit(report.exit_code)
    if not yes and not typer.confirm(
        f"Refresh {len(stale)} folder(s), commit, and push the repos?"
    ):
        console.print("Nothing was written.")
        raise typer.Exit(1)
    try:
        report = refresh_targets(managed_list, library)
    except NotReady as e:  # it changed since the check above
        logger.error(_not_ready(e))
        console.print(Text(_not_ready(e), style="bold red"))
        raise typer.Exit(2) from e
    _print_report(report, title="Refresh run")
    for result in report.results:
        if result.commit:
            console.print(f"  {result.name}: {result.commit[:7]}")
    _log_report(report, "refresh-run")
    raise typer.Exit(report.exit_code)
