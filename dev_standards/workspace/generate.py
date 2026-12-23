"""``dev-standards generate``: compile a workspace's files, or check them for drift.

``workspace render`` and ``workspace check`` call the same two functions.
"""

import json
import logging
from collections.abc import Sequence
from pathlib import Path

import typer
from rich.console import Console

from dev_standards.adapters import ADAPTERS, capability_gaps
from dev_standards.adapters.models import CapabilitySupport, Desired
from dev_standards.logging_setup import configure_logging
from dev_standards.standards.render import FAIL_BYTES, WARN_BYTES, size_status

from .fragments import resolve_fragments_dir
from .models import Workspace, WorkspaceError, load_workspace
from .render import apply_plan, diff_plan, plan_render

logger = logging.getLogger(__name__)
console = Console()

YAML_NAME = "workspace.yaml"
_PORTABLE_KEYS = {"type", "command", "args", "env"}


def fail(e: Exception) -> "typer.Exit":
    """Report a user-facing error and return the exit to raise."""
    logger.error(str(e))
    console.print(f"[bold red]❌ {e}[/bold red]")
    return typer.Exit(1)


def parse_agents(value: str | None, option: str = "--agents") -> list[str] | None:
    """Parse ``--agents a,b``; None means "use workspace.yaml"."""
    if value is None:
        return None
    names = list(dict.fromkeys(n.strip() for n in value.split(",") if n.strip()))
    unknown = [n for n in names if n not in ADAPTERS]
    if unknown or not names:
        raise WorkspaceError(
            f"{option} {value!r}: use one or more of {', '.join(ADAPTERS)}"
        )
    return names


def portability_problems(mcp_json: str) -> list[str]:
    """Why an ``.mcp.json`` would not work in every supported runtime.

    Portable means stdio ``mcpServers`` entries with literal values: no ``inputs``,
    ``envFile`` or ``${VAR}`` substitution, which only some runtimes understand.
    """
    data = json.loads(mcp_json)
    problems = [f"top-level key '{k}'" for k in data if k != "mcpServers"]
    for name, entry in data.get("mcpServers", {}).items():
        problems += [f"{name}: key '{k}'" for k in entry if k not in _PORTABLE_KEYS]
        if entry.get("type", "stdio") != "stdio":
            problems.append(f"{name}: type '{entry['type']}' is not stdio")
        if not entry.get("command"):
            problems.append(f"{name}: no command")
        values = [*entry.get("args", []), *entry.get("env", {}).values()]
        if any("${" in str(v) for v in values):
            problems.append(f"{name}: ${{...}} substitution")
    return problems


def _report_size(ws: Workspace, agents: Sequence[str], agents_md: str) -> bool:
    """Check the AGENTS.md byte budget; return False if it must fail the command.

    A full layout is over the limit by design, so there it only fails when agy, which
    would cut the file off, is one of the agents.
    """
    size, status = size_status(agents_md)
    if status == "ok":
        return True
    must_fit = ws.standards.layout == "bootstrap" or "agy" in agents
    limit = FAIL_BYTES if status == "fail" else WARN_BYTES
    message = f"AGENTS.md is {size:,} bytes (limit {limit:,})"
    if status == "fail" and must_fit:
        if ws.standards.layout != "bootstrap":
            message += "; agy would cut it off, so set standards.layout: bootstrap"
        logger.error(message)
        console.print(f"[bold red]❌ {message}[/bold red]")
        return False
    logger.warning(message)
    console.print(f"  ⚠️  {message}")
    return True


def _report_gaps(ws: Workspace, agents: Sequence[str]) -> int:
    """Show required capabilities an agent lacks. Never fails the command."""
    required = {c: r.required for c, r in ws.capabilities.items()}
    gaps = capability_gaps(required, agents)
    for gap in gaps:
        line = f"{gap.agent}: {gap.capability.value} is {gap.support.value}. {gap.note}"
        if gap.support is CapabilitySupport.UNSUPPORTED:
            logger.warning(line)
            console.print(f"  ⚠️  {line}", markup=False)
        else:
            console.print(f"  🔍 {line}", markup=False)
    return len(gaps)


def _compile(
    path: Path, agents: Sequence[str] | None, fragments_dir: Path | None
) -> tuple[Workspace, Path, list[str], dict[str, Desired]]:
    """Load, plan and validate; writes nothing."""
    root = path.resolve()
    ws = load_workspace(root / YAML_NAME)
    selected = list(agents if agents is not None else ws.agents.enabled)
    plan = plan_render(ws, root, resolve_fragments_dir(fragments_dir), selected)
    problems = portability_problems(str(plan[".mcp.json"]))
    if problems:
        raise WorkspaceError(
            f".mcp.json is not portable across agents: {'; '.join(problems)}. "
            "Fix mcp.servers in workspace.yaml"
        )
    return ws, root, selected, plan


def run_generate(
    path: Path,
    *,
    agents: Sequence[str] | None = None,
    fragments_dir: Path | None = None,
    action: str = "generate",
) -> None:
    """Write every generated file that differs; exit 1 on an error or size failure."""
    try:
        ws, root, selected, plan = _compile(path, agents, fragments_dir)
        changed = apply_plan(root, plan)
    except WorkspaceError as e:
        raise fail(e) from e
    for rel in changed:
        console.print(f"  🌿 {rel}")
    gaps = _report_gaps(ws, selected)
    logger.info(
        f"SUMMARY workspace={ws.name} action={action} agents={','.join(selected)} "
        f"changed={len(changed)} gaps={gaps}"
    )
    console.print(
        f"[bold green]✅ Rendered {ws.name}: "
        f"{len(changed)} file(s) changed[/bold green]"
        if changed
        else f"[bold green]✅ {ws.name} already up to date[/bold green]"
    )
    if not _report_size(ws, selected, str(plan["AGENTS.md"])):
        raise typer.Exit(1)


def run_check(
    path: Path,
    *,
    agents: Sequence[str] | None = None,
    fragments_dir: Path | None = None,
    action: str = "check",
) -> None:
    """Report drift and exit 1 if there is any. Never writes."""
    try:
        ws, root, selected, plan = _compile(path, agents, fragments_dir)
        drift = diff_plan(root, plan)
    except WorkspaceError as e:
        raise fail(e) from e
    for d in drift:
        logger.warning(f"Drift: {d.path} ({d.kind}): {d.cause}")
        console.print(f"  ⚠️  {d.path}: {d.kind}")
        console.print(f"      {d.cause}", markup=False)
    gaps = _report_gaps(ws, selected)
    logger.info(
        f"SUMMARY workspace={ws.name} action={action} agents={','.join(selected)} "
        f"drift={len(drift)} gaps={gaps}"
    )
    size_ok = _report_size(ws, selected, str(plan["AGENTS.md"]))
    if drift:
        console.print("[yellow]Run 'dev-standards generate' to fix.[/yellow]")
    if drift or not size_ok:
        raise typer.Exit(1)
    console.print(f"[bold green]✅ {ws.name}: yaml valid, no drift[/bold green]")


def generate(
    path: Path = typer.Argument(Path("."), help="Workspace folder."),
    agents: str | None = typer.Option(
        None,
        "--agents",
        help="Comma-separated agents for this run, instead of agents.enabled.",
    ),
    check: bool = typer.Option(
        False, "--check", help="Report drift and its cause; write nothing."
    ),
    fragments_dir: Path | None = typer.Option(
        None,
        "--fragments-dir",
        help="dev-standards claude/ dir "
        "(default: $DEV_STANDARDS_CLAUDE_DIR or checkout).",
    ),
    debug: bool = typer.Option(False, "--debug", help="Enable debug logging."),
) -> None:
    """Compile workspace.yaml into AGENTS.md and the enabled agents' files."""
    configure_logging(debug)
    try:
        selected = parse_agents(agents)
    except WorkspaceError as e:
        raise fail(e) from e
    run = run_check if check else run_generate
    run(path, agents=selected, fragments_dir=fragments_dir)
