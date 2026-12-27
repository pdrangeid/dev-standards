"""``dev-standards refresh`` commands: check every managed folder, and refresh it."""

import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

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
from .store import StoreError, load_store, report_path, save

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
    # Text, not markup: a validation error quotes its input in square brackets.
    console.print(Text(f"❌ {e}", style="bold red"))
    return typer.Exit(2)


def _local(when: datetime) -> str:
    """``when`` in this machine's time zone, to the second."""
    return when.astimezone().isoformat(" ", "seconds")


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


def _store(
    path: Path,
    report: RefreshReport,
    started_at: datetime,
    finished_at: datetime,
) -> None:
    """Store one report for ``refresh report``; a failure only warns."""
    try:
        save(path, report, started_at, finished_at)
    except StoreError as e:
        logger.warning(f"Could not store the refresh report: {e}")


@refresh_app.command("check")
def check(
    managed: Path | None = _MANAGED,
    standards_dir: Path | None = _STANDARDS_DIR,
    debug: bool = _DEBUG,
) -> None:
    """Check every folder in the managed list; write nothing to the targets."""
    configure_logging(debug)
    managed_list, library = _load(managed, standards_dir)
    store_path = report_path(managed_path(managed))
    started_at = datetime.now(UTC)
    report = check_targets(managed_list, library)
    finished_at = datetime.now(UTC)
    if report.standards_problem:
        logger.warning(_not_ready(report.standards_problem))
    _print_report(report)
    _store(store_path, report, started_at, finished_at)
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
    store_path = report_path(managed_path(managed))
    started_at = datetime.now(UTC)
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
        _store(
            store_path,
            report.model_copy(update={"action": "run"}),
            started_at,
            datetime.now(UTC),
        )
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
    _store(store_path, report, started_at, datetime.now(UTC))
    _print_report(report, title="Refresh run")
    for result in report.results:
        if result.commit:
            console.print(f"  {result.name}: {result.commit[:7]}")
    _log_report(report, "refresh-run")
    raise typer.Exit(report.exit_code)


@refresh_app.command("report")
def report(
    managed: Path | None = _MANAGED,
    fmt: Literal["text", "json"] = typer.Option(
        "text", "--format", help="Output: a text summary or the stored JSON."
    ),
    debug: bool = _DEBUG,
) -> None:
    """Show the stored result of the last refresh check and run."""
    configure_logging(debug)
    path = report_path(managed_path(managed))
    try:
        store = load_store(path)
    except StoreError as e:
        raise _cannot_start(e) from e
    if store is None:
        console.print(f"No refresh has been recorded yet ({path}).")
        raise typer.Exit(2)
    if fmt == "json":
        typer.echo(path.read_text(), nl=False)
        return
    for title, stored in (
        ("Last check", store.last_check),
        ("Last run", store.last_run),
    ):
        if stored is not None:
            _print_report(stored.report, title=f"{title}: {_local(stored.finished_at)}")
    names = {
        result.path: result.name
        for stored in (store.last_check, store.last_run)
        if stored is not None
        for result in stored.report.results
    }
    never = 0
    for target, history in store.targets.items():
        name = names.get(target, target)
        if history.last_current is None:
            never += 1
            console.print(f"{name}: never seen up to date", markup=False)
        else:
            console.print(
                f"{name}: last up to date {_local(history.last_current)}", markup=False
            )
    logger.info(
        f"SUMMARY action=refresh-report targets={len(store.targets)} "
        f"never_current={never}"
    )
