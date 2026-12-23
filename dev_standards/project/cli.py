"""``dev-standards project new``: one command from nothing to a working project.

Chains the steps in ``steps.py`` (github, scaffold, registry, workspace, session).
Before changing anything outside the new repo's own folder (GitHub, the registry hub,
an existing workspace) it prints the plan and asks; ``--yes`` skips the question.
"""

import logging
import os
import re
import sys
from pathlib import Path

import typer
import yaml
from rich.console import Console
from rich.markup import escape

from dev_standards.logging_setup import configure_logging
from dev_standards.registry.hub import resolve_hub
from dev_standards.standards.library import module_names
from dev_standards.standards.models import StandardsError
from dev_standards.workspace.generate import library_dir
from dev_standards.workspace.models import YAML_NAME, WorkspaceError

from .steps import STEPS, Options, ProjectError, Runner, Status, StepResult

logger = logging.getLogger(__name__)
console = Console(stderr=False)
project_app = typer.Typer(help="Bootstrap new projects end to end.")

SCRIPTS_ENV = "DEV_STANDARDS_SCRIPTS_DIR"
_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
_TOPIC_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
# Steps whose action reaches outside the new repo's folder (and a new workspace).
_OUTWARD = {"github", "registry"}
_ICON = {
    Status.done: "✅",
    Status.skipped: "⏭️ ",
    Status.would_do: "🔍",
    Status.manual: "⚠️ ",
}


def _fail(msg: str) -> typer.Exit:
    logger.error(msg)
    console.print(f"[bold red]❌ {escape(msg)}[/bold red]")
    return typer.Exit(1)


def _read_yaml(path: Path) -> dict:
    try:
        data = yaml.safe_load(path.read_text())
    except (OSError, yaml.YAMLError) as e:
        raise ProjectError(f"cannot read {path}: {e}") from e
    if not isinstance(data, dict):
        raise ProjectError(f"{path} is not a YAML mapping")
    return data


def _resolve_repos_root(
    explicit: Path | None,
    ws_yaml: Path | None,
    graph_from: Path | None,
    library: Path,
) -> Path:
    """repos_root: the target workspace's, else --repos-root, else --graph-from's,
    else the folder holding the dev-standards checkout."""
    if ws_yaml is not None and ws_yaml.is_file():
        root = Path(_read_yaml(ws_yaml)["repos_root"])
        if explicit is not None and explicit.resolve() != root:
            raise ProjectError(
                f"--repos-root {explicit} differs from {ws_yaml}'s repos_root {root}"
            )
        return root
    if explicit is not None:
        return explicit.expanduser().resolve()
    if graph_from is not None:
        src = graph_from / YAML_NAME if graph_from.is_dir() else graph_from
        root = _read_yaml(src).get("repos_root")
        if root:
            logger.debug(f"repos_root from --graph-from: {root}")
            return Path(root)
    root = library.resolve().parent.parent
    logger.debug(f"repos_root defaults to the checkout's parent: {root}")
    return root


def _print_result(res: StepResult) -> None:
    detail = escape(res.detail)
    console.print(f"  {_ICON[res.status]} [bold]{res.name}[/bold]: {detail}")
    for action in res.actions:
        console.print(f"      · {escape(action)}")


def _run_steps(runner: Runner) -> tuple[list[StepResult], str | None]:
    """Run every step in order; stop at the first failure (later steps need it)."""
    results: list[StepResult] = []
    for step in STEPS:
        try:
            res = step(runner)
        except (ProjectError, WorkspaceError) as e:
            name = step.__name__.removeprefix("step_")
            logger.error(f"Step {name} failed: {e}")
            return results, f"{name}: {e}"
        results.append(res)
        _print_result(res)
    return results, None


def _summary(name: str, base: str, results: list[StepResult], status: str) -> None:
    def count(s: Status) -> int:
        return sum(r.status == s for r in results)

    logger.info(
        f"SUMMARY project={name} base={base} steps_done={count(Status.done)} "
        f"steps_skipped={count(Status.skipped)} "
        f"steps_would_do={count(Status.would_do)} "
        f"steps_manual={count(Status.manual)} status={status}"
    )


@project_app.command("new")
def new(
    name: str = typer.Argument(..., help="Repo name (kebab-case)."),
    base: str = typer.Option(..., "--base", help="python | ops"),
    purpose: str = typer.Option(
        ..., "--purpose", help="One sentence: registry purpose, README/AGENTS seed."
    ),
    workspace: Path | None = typer.Option(
        None, "--workspace", help="Existing workspace to add the repo to."
    ),
    new_workspace: Path | None = typer.Option(
        None, "--new-workspace", help="Create a new workspace here."
    ),
    modules: str = typer.Option(
        "", "--modules", help="Comma-separated dev-standards modules."
    ),
    graph_from: Path | None = typer.Option(
        None,
        "--graph-from",
        help="New workspace only: copy graph/mcp from this workspace (dir or yaml).",
    ),
    env_from: Path | None = typer.Option(
        None,
        "--env-from",
        help="New workspace only: copy this workspace's .env (mode 600, never shown).",
    ),
    session_topic: str | None = typer.Option(
        None, "--session-topic", help="First session file topic (default NAME-kickoff)."
    ),
    package: str | None = typer.Option(
        None, "--package", help="Python base only: package name (default NAME_)."
    ),
    repos_root: Path | None = typer.Option(
        None,
        "--repos-root",
        help="New workspace only: where repos live (default: --graph-from's, "
        "else the dev-standards checkout's parent).",
    ),
    owner: str | None = typer.Option(
        None,
        "--owner",
        help="GitHub owner (default: $DEV_STANDARDS_GITHUB_OWNER, else gh's login).",
    ),
    hub: Path | None = typer.Option(
        None,
        "--hub",
        help="Registry hub (default: $DEV_STANDARDS_REGISTRY_HUB or "
        "~/.repository_registry).",
    ),
    public: bool = typer.Option(False, "--public", help="Create a public repo."),
    no_github: bool = typer.Option(
        False, "--no-github", help="Skip GitHub: no repo creation, no pushes."
    ),
    generate_registry: bool = typer.Option(
        False, "--generate-registry", help="Write the registry file with the LLM."
    ),
    standards_dir: Path | None = typer.Option(
        None, "--standards-dir", help="standards/ directory (default: this checkout)."
    ),
    dry_run: bool = typer.Option(
        False, "--dry-run", help="Print the plan; change nothing, run nothing."
    ),
    yes: bool = typer.Option(
        False, "--yes", "-y", help="Do not ask before outward changes."
    ),
    debug: bool = typer.Option(False, "--debug", help="Enable debug logging."),
) -> None:
    """Create a repo, push it to GitHub, register it, add it to a workspace, and
    draft its first session file. Re-running resumes; a finished run is a no-op."""
    configure_logging(debug)
    try:
        opts = _build_options(
            name=name,
            base=base,
            purpose=purpose,
            workspace=workspace,
            new_workspace=new_workspace,
            modules=modules,
            graph_from=graph_from,
            env_from=env_from,
            session_topic=session_topic,
            package=package,
            repos_root=repos_root,
            owner=owner,
            hub=hub,
            public=public,
            github=not no_github,
            generate_registry=generate_registry,
            standards_dir=standards_dir,
        )
    except (ProjectError, StandardsError, WorkspaceError) as e:
        _summary(name, base, [], "failed")
        raise _fail(str(e)) from e

    # Plan first (a dry run of every step), then ask before outward changes.
    console.print(f"[bold]🔍 Plan for {name} ({base})[/bold]")
    opts.dry_run = True
    plan, error = _run_steps(Runner(opts, probe=not dry_run))
    if error:
        _summary(name, base, plan, "failed")
        raise _fail(error)
    if dry_run:
        _summary(name, base, plan, "dry_run")
        console.print("[bold green]✅ Dry run: nothing changed[/bold green]")
        return
    pending = [r for r in plan if r.status == Status.would_do]
    if not pending:
        _summary(name, base, plan, "ok")
        console.print(f"[bold green]✅ {name}: every step already done[/bold green]")
        return
    outward = [r.name for r in pending if r.name in _OUTWARD] + (
        ["workspace"]
        if workspace is not None and any(r.name == "workspace" for r in pending)
        else []
    )
    if outward and not yes:
        if not sys.stdin.isatty():
            _summary(name, base, plan, "aborted")
            raise _fail(
                f"steps {outward} change things outside the new repo; "
                "re-run with --yes to proceed non-interactively"
            )
        if not typer.confirm(f"Proceed with {', '.join(outward)}?"):
            _summary(name, base, plan, "aborted")
            raise typer.Exit(1)

    console.print(f"[bold]🌿 Running {name}[/bold]")
    opts.dry_run = False
    results, error = _run_steps(Runner(opts))
    if error:
        _summary(name, base, results, "failed")
        raise _fail(f"{error}\nFix the cause and re-run: finished steps are skipped.")
    status = "partial" if any(r.status == Status.manual for r in results) else "ok"
    _summary(name, base, results, status)
    colour = "yellow" if status == "partial" else "green"
    console.print(f"[bold {colour}]✅ {name}: {status}[/bold {colour}]")


def _build_options(
    *,
    name: str,
    base: str,
    purpose: str,
    workspace: Path | None,
    new_workspace: Path | None,
    modules: str,
    graph_from: Path | None,
    env_from: Path | None,
    session_topic: str | None,
    package: str | None,
    repos_root: Path | None,
    owner: str | None,
    hub: Path | None,
    public: bool,
    github: bool,
    generate_registry: bool,
    standards_dir: Path | None,
) -> Options:
    """Validate arguments and resolve defaults before any step runs."""
    if not _NAME_RE.match(name):
        raise ProjectError(f"invalid repo name {name!r} (lowercase kebab-case)")
    if base not in ("python", "ops"):
        raise ProjectError(f"--base must be python or ops (got {base!r})")
    if not purpose.strip():
        raise ProjectError("--purpose must not be empty")
    if (workspace is None) == (new_workspace is None):
        raise ProjectError("give exactly one of --workspace or --new-workspace")
    if workspace is not None and not (workspace / YAML_NAME).is_file():
        raise ProjectError(f"--workspace {workspace} has no {YAML_NAME}")
    if workspace is not None and (graph_from or env_from or repos_root):
        raise ProjectError(
            "--graph-from, --env-from and --repos-root apply to --new-workspace only"
        )
    if package is not None and base != "python":
        raise ProjectError("--package applies to --base python only")
    if session_topic is not None and not _TOPIC_RE.match(session_topic):
        raise ProjectError(f"invalid --session-topic {session_topic!r}")

    library = library_dir(standards_dir)
    mods = [m.strip() for m in modules.split(",") if m.strip()]
    known = module_names(library)
    missing = [m for m in mods if m not in known]
    if missing:
        raise ProjectError(f"unknown module(s) {missing} (known: {sorted(known)})")
    scripts = Path(os.environ.get(SCRIPTS_ENV) or library.parent / "scripts")

    ws = (workspace or new_workspace).expanduser().resolve()
    ws_yaml = ws / YAML_NAME
    root = _resolve_repos_root(repos_root, ws_yaml, graph_from, library)
    if not root.is_absolute():
        raise ProjectError(f"repos_root must be absolute (got {root})")

    return Options(
        name=name,
        base=base,
        modules=mods,
        purpose=purpose.strip(),
        repos_root=root,
        hub=resolve_hub(hub),
        library=library,
        scripts_dir=scripts,
        workspace=ws if workspace is not None else None,
        new_workspace=ws if new_workspace is not None else None,
        graph_from=graph_from.expanduser().resolve() if graph_from else None,
        env_from=env_from.expanduser().resolve() if env_from else None,
        session_topic=session_topic,
        package=package,
        owner=owner,
        public=public,
        github=github,
        generate_registry=generate_registry,
    )
