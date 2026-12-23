"""``dev-standards validate``: report whether this environment is really set up."""

import logging
import os
from enum import StrEnum
from pathlib import Path

import typer
from pydantic import ValidationError
from rich.console import Console

from dev_standards.logging_setup import configure_logging
from dev_standards.workspace.generate import fail, parse_agents
from dev_standards.workspace.models import WorkspaceError

from .checks import detect_agent, load, validate_agent
from .models import CheckStatus, ConformanceReport, EnvironmentReport

logger = logging.getLogger(__name__)
console = Console()

_STYLE = {
    CheckStatus.PASS: "green",
    CheckStatus.WARN: "yellow",
    CheckStatus.FAIL: "bold red",
    CheckStatus.UNKNOWN: "cyan",
}


class OutputFormat(StrEnum):
    """Report formats."""

    text = "text"
    json = "json"


def exit_code(
    report: ConformanceReport, *, strict: bool = False, fail_on_unknown: bool = False
) -> int:
    """1 on FAIL; ``strict`` adds WARN and ``fail_on_unknown`` adds UNKNOWN."""
    blocking = {CheckStatus.FAIL}
    if strict:
        blocking.add(CheckStatus.WARN)
    if fail_on_unknown:
        blocking.add(CheckStatus.UNKNOWN)
    return int(any(c.status in blocking for r in report.reports for c in r.checks))


def text_lines(report: EnvironmentReport) -> list[tuple[CheckStatus | None, str]]:
    """The readable report. Standards that pass are folded into one line."""
    lines: list[tuple[CheckStatus | None, str]] = [
        (None, "DEV-STANDARDS ENVIRONMENT REPORT"),
        (None, f"{report.kind.capitalize()}: {report.workspace}"),
        (None, f"Agent: {report.agent} {report.runtime_version or ''}".rstrip()),
        (None, f"Declared: {'Enabled' if report.declared else 'Not enabled'}"),
        (None, ""),
    ]
    passed = [
        c for c in report.checks if c.standard_id and c.status is CheckStatus.PASS
    ]
    folded = False
    for check in report.checks:
        message = check.message
        if check in passed:
            if folded:
                continue
            folded = True
            message = f"{len(passed)} detailed standard(s) available (docs/standards/)"
        elif check.check_id.startswith("sync.") and check.evidence:
            message += f" ({check.evidence})"
        lines.append((check.status, message))
    lines += [(None, ""), (None, f"Overall: {report.overall.value}")]
    return lines


def _print_text(report: EnvironmentReport) -> None:
    for status, line in text_lines(report):
        if status is None:
            console.print(line, markup=False, highlight=False, soft_wrap=True)
            continue
        tag = f"[{status.value}]"
        console.print(tag, style=_STYLE[status], markup=False, end="")
        pad = " " * (10 - len(tag))
        console.print(pad + line, markup=False, highlight=False, soft_wrap=True)


def write_report(path: Path, text: str) -> None:
    """Write a JSON report; never replace a file that is not an earlier report.

    Agents may be allowed to run ``validate`` without asking, so ``--out`` must not be
    a way to overwrite other files.
    """
    if path.suffix != ".json":
        raise WorkspaceError(f"--out {path}: use a .json file name")
    try:
        if path.is_symlink():
            raise WorkspaceError(f"--out {path}: refusing to write through a symlink")
        if path.exists():
            ConformanceReport.model_validate_json(path.read_text())
        path.write_text(text)
    except ValidationError as e:
        raise WorkspaceError(
            f"--out {path}: exists and is not a conformance report; not overwritten"
        ) from e
    except (OSError, UnicodeDecodeError) as e:
        raise WorkspaceError(f"--out {path}: {e}") from e


def validate(
    path: Path = typer.Argument(Path("."), help="Workspace or repo folder."),
    agent: str | None = typer.Option(
        None,
        "--agent",
        help="claude, agy or copilot (comma-separated for several). Default: the "
        "detected runtime (claude, agy), else every enabled agent.",
    ),
    output: OutputFormat = typer.Option(
        OutputFormat.text, "--format", help="Report format on stdout."
    ),
    out: Path | None = typer.Option(
        None, "--out", help="Also write the JSON report to this .json file."
    ),
    strict: bool = typer.Option(False, "--strict", help="Exit 1 on WARN too (CI)."),
    fail_on_unknown: bool = typer.Option(
        False, "--fail-on-unknown", help="Exit 1 on UNKNOWN too."
    ),
    debug: bool = typer.Option(False, "--debug", help="Enable debug logging."),
) -> None:
    """Check that this folder is set up for the agent using it."""
    configure_logging(debug)
    try:
        ws, root = load(path)
        if agent is not None:
            names = parse_agents(agent, option="--agent")
        else:
            detected = detect_agent(os.environ)
            names = [detected] if detected else list(ws.agents.enabled)
        report = ConformanceReport(reports=[validate_agent(ws, root, n) for n in names])
        text = report.model_dump_json(indent=2) + "\n"
        if out is not None:
            write_report(out, text)
    except WorkspaceError as e:
        logger.error(str(e))
        if output is OutputFormat.json:  # keep stdout parseable
            raise typer.Exit(1) from e
        raise fail(e) from e

    if output is OutputFormat.json:
        typer.echo(text, nl=False)
    for i, entry in enumerate(report.reports):
        if output is OutputFormat.text:
            if i:
                console.print()
            _print_text(entry)
        counts = " ".join(f"{s.value.lower()}={entry.count(s)}" for s in CheckStatus)
        logger.info(
            f"SUMMARY {entry.kind}={entry.workspace} action=validate "
            f"agent={entry.agent} {counts} overall={entry.overall.name}"
        )
    code = exit_code(report, strict=strict, fail_on_unknown=fail_on_unknown)
    if code:
        raise typer.Exit(code)
