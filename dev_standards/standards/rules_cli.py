"""``dev-standards rules --for``: the full text of the rules a file brings into play."""

import json
import logging
import os
from pathlib import Path

import typer

from dev_standards.logging_setup import configure_logging
from dev_standards.workspace.models import WorkspaceError

from .library import default_root
from .models import StandardsError
from .rules_for import rules_for

logger = logging.getLogger(__name__)

_ROOT = typer.Option(
    None, "--standards-dir", help="standards/ directory (default: this checkout)."
)
_DEBUG = typer.Option(False, "--debug", help="Enable debug logging.")


def rules(
    for_files: list[Path] = typer.Option(
        None, "--for", help="A file the edit concerns; repeat it for more."
    ),
    files: list[Path] = typer.Argument(None, help="More files, after the --for ones."),
    all_standards: bool = typer.Option(
        False, "--all", help="Print the always standards too."
    ),
    as_json: bool = typer.Option(False, "--json", help="Print one JSON document."),
    standards_dir: Path | None = _ROOT,
    debug: bool = _DEBUG,
) -> None:
    """Print the full text of every rule the given files bring into play."""
    configure_logging(debug)
    targets = [*(for_files or []), *(files or [])]
    if not targets:
        raise typer.BadParameter("give at least one file, with --for or as an argument")
    paths = [Path(os.path.abspath(path.expanduser())) for path in targets]
    library = (standards_dir or default_root()).resolve()
    try:
        found = rules_for(library, paths, everything=all_standards)
    except (WorkspaceError, StandardsError, OSError) as exc:
        logger.error(f"{exc}")
        raise typer.Exit(1) from exc
    if as_json:
        typer.echo(
            json.dumps(
                {
                    "sections": [
                        {
                            "standard": section.standard,
                            "title": section.title,
                            "reason": section.reason,
                            "file": section.file,
                            "rules": [
                                {"id": rule.id, "text": rule.text}
                                for rule in section.rules
                            ],
                        }
                        for section in found.sections
                    ],
                    "always": found.always,
                    "excluded": found.excluded,
                }
            )
        )
    else:
        # Plain text, not Rich: the output is Markdown for an agent to read.
        if not found.sections:
            typer.echo("No rules beyond those that always apply.")
        for section in found.sections:
            typer.echo(f"## {section.title} ({section.standard})")
            because = f"Applies because: {section.reason}"
            if section.file:
                because += f" ({section.file})"
            typer.echo(because)
            typer.echo("")
            for rule in section.rules:
                typer.echo(rule.text)
                typer.echo("")
        if found.always:
            typer.echo(
                "Always apply too (add --all to print them): " + ", ".join(found.always)
            )
        if found.excluded:
            typer.echo("Excluded by repo-standards.yaml: " + ", ".join(found.excluded))
    logger.info(
        f"SUMMARY files={len(paths)} standards={len(found.sections)} "
        f"rules={sum(len(section.rules) for section in found.sections)}"
    )
