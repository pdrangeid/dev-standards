"""``dev-standards workspace`` commands: new, render, check."""

import logging
import subprocess
from pathlib import Path

import typer
from rich.console import Console

from dev_standards.logging_setup import configure_logging

from .fragments import resolve_fragments_dir
from .generate import YAML_NAME, fail, run_check, run_generate
from .models import Workspace, WorkspaceError, load_workspace
from .render import apply_plan, plan_render

logger = logging.getLogger(__name__)
console = Console()
workspace_app = typer.Typer(
    help="Scaffold and maintain multi-repo Claude Code workspaces."
)

_DEBUG = typer.Option(False, "--debug", help="Enable debug logging.")
_FRAGMENTS = typer.Option(
    None,
    "--fragments-dir",
    help="dev-standards claude/ dir (default: $DEV_STANDARDS_CLAUDE_DIR or checkout).",
)


def _git(root: Path, *args: str) -> None:
    """Run a git command in ``root``, surfacing stderr on failure."""
    try:
        subprocess.run(
            ["git", "-C", str(root), *args], check=True, capture_output=True, text=True
        )
    except (subprocess.CalledProcessError, FileNotFoundError) as e:
        detail = getattr(e, "stderr", "") or str(e)
        raise WorkspaceError(f"git {' '.join(args)} failed: {detail.strip()}") from e


def create_workspace(
    path: Path, yaml_text: str, fragments: Path, *, commit: bool = True
) -> tuple[Workspace, Path, list[str]]:
    """Create a workspace folder from ``yaml_text``: git init, render, first commit.

    The repo starts on ``main``; after the first commit a ``develop`` branch is
    created and checked out, matching the base branch rules (main is stable,
    develop is integration). Returns the workspace, its root and changed files.
    """
    if path.exists() and any(path.iterdir()):
        raise WorkspaceError(f"{path} already exists and is not empty")
    root = path.resolve()
    created = not root.exists()
    root.mkdir(parents=True, exist_ok=True)
    (root / YAML_NAME).write_text(yaml_text)
    try:
        ws = load_workspace(root / YAML_NAME)  # validate before anything else
    except WorkspaceError:
        (root / YAML_NAME).unlink()
        if created:
            root.rmdir()
        raise
    _git(root, "init", "-b", "main")
    changed = apply_plan(root, plan_render(ws, root, fragments))
    if commit:
        _git(root, "add", "-A")
        _git(
            root,
            "commit",
            "-m",
            f"chore: scaffold workspace {ws.name} from workspace.yaml",
        )
        _git(root, "checkout", "-b", "develop")
    return ws, root, changed


@workspace_app.command("new")
def new(
    path: Path = typer.Argument(..., help="Folder to create."),
    from_yaml: Path = typer.Option(..., "--from", help="workspace.yaml to start from."),
    no_commit: bool = typer.Option(
        False, "--no-commit", help="Skip the initial commit."
    ),
    fragments_dir: Path | None = _FRAGMENTS,
    debug: bool = _DEBUG,
) -> None:
    """Create a workspace: folder, git init (main), render, first commit, develop."""
    configure_logging(debug)
    try:
        if path.exists() and any(path.iterdir()):
            raise WorkspaceError(f"{path} already exists and is not empty")
        load_workspace(from_yaml)  # validate before touching the filesystem
        fragments = resolve_fragments_dir(fragments_dir)
        try:
            yaml_text = from_yaml.read_text()
        except OSError as e:
            raise WorkspaceError(f"Cannot read {from_yaml}: {e}") from e
        ws, root, changed = create_workspace(
            path, yaml_text, fragments, commit=not no_commit
        )
    except WorkspaceError as e:
        raise fail(e) from e
    logger.info(
        f"SUMMARY workspace={ws.name} action=new "
        f"files={len(changed)} repos={len(ws.repos)}"
    )
    console.print(f"[bold green]✅ Workspace {ws.name} created at {root}[/bold green]")


@workspace_app.command("render")
def render(
    path: Path = typer.Argument(Path("."), help="Workspace folder."),
    fragments_dir: Path | None = _FRAGMENTS,
    debug: bool = _DEBUG,
) -> None:
    """Re-render generated files. Same as `dev-standards generate`."""
    configure_logging(debug)
    run_generate(path, fragments_dir=fragments_dir, action="render")


@workspace_app.command("check")
def check(
    path: Path = typer.Argument(Path("."), help="Workspace folder."),
    fragments_dir: Path | None = _FRAGMENTS,
    debug: bool = _DEBUG,
) -> None:
    """Report drift, writing nothing. Same as `dev-standards generate --check`."""
    configure_logging(debug)
    run_check(path, fragments_dir=fragments_dir, action="check")
