"""``dev-standards standards`` commands: lint, size, lock."""

import logging
from pathlib import Path

import typer
import yaml
from rich.console import Console

from dev_standards.logging_setup import configure_logging

from .library import (
    LOCK_NAME,
    default_root,
    legacy_hashes,
    lint_library,
    standard_files,
)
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


@standards_app.command("lock")
def lock(standards_dir: Path | None = _ROOT, debug: bool = _DEBUG) -> None:
    """Record the legacy fragments' hashes after porting a change to standards/."""
    configure_logging(debug)
    root = (standards_dir or default_root()).resolve()
    hashes = legacy_hashes(root.parent)
    (root / LOCK_NAME).write_text(
        "# sha256 of each legacy claude/ fragment when it was last ported here.\n"
        "# Written by `dev-standards standards lock`.\n" + yaml.safe_dump(hashes)
    )
    logger.info(f"SUMMARY action=lock fragments={len(hashes)}")
    console.print(f"✅ Locked {len(hashes)} legacy fragments")
