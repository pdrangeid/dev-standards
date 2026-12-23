"""The checks behind ``dev-standards validate``. None of them writes anything."""

import json
import logging
import os
import shutil
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path

from dev_standards.adapters import ADAPTERS
from dev_standards.adapters.base import AgentAdapter, run_command
from dev_standards.adapters.models import CapabilitySupport
from dev_standards.standards.library import load_library
from dev_standards.standards.models import LoadMode, StandardsError
from dev_standards.standards.render import FAIL_BYTES, size_status
from dev_standards.workspace.fragments import resolve_fragments_dir
from dev_standards.workspace.generate import YAML_NAME, portability_problems
from dev_standards.workspace.models import Workspace, WorkspaceError, load_workspace
from dev_standards.workspace.render import Drift, diff_plan, plan_render

from .models import CheckResult, CheckStatus, EnvironmentReport

logger = logging.getLogger(__name__)

END_MARKER = "End of bootstrap standards."
PASS, WARN, FAIL, UNKNOWN = (
    CheckStatus.PASS,
    CheckStatus.WARN,
    CheckStatus.FAIL,
    CheckStatus.UNKNOWN,
)
_SUPPORT_STATUS = {
    CapabilitySupport.NATIVE: PASS,
    CapabilitySupport.EMULATED: UNKNOWN,  # works only if instructions are followed
    CapabilitySupport.UNSUPPORTED: WARN,
}


def _check(check_id: str, status: CheckStatus, message: str, **extra) -> CheckResult:
    return CheckResult(check_id=check_id, status=status, message=message, **extra)


def detect_agent(env: Mapping[str, str]) -> str | None:
    """The runtime this process was started by, from markers seen on a real run.

    None when no marker is set, or when several are (one agent started another).
    """
    found = [
        name
        for name, adapter in ADAPTERS.items()
        if adapter.spec.env_marker and env.get(adapter.spec.env_marker)
    ]
    logger.debug(f"Agent markers found: {found or 'none'}")
    return found[0] if len(found) == 1 else None


def _declared(ws: Workspace, agent: str) -> CheckResult:
    if agent in ws.agents.enabled:
        return _check("agent.declared", PASS, f"{agent} is enabled in {YAML_NAME}")
    return _check(
        "agent.declared",
        FAIL,
        f"{agent} is not enabled, so its files are not generated. Add it to "
        f"agents.enabled in {YAML_NAME} and run dev-standards generate",
    )


def _runtime(adapter: AgentAdapter) -> tuple[str | None, CheckResult]:
    """Compare the installed runtime with the version the adapter was checked on."""
    spec, version = adapter.spec, None
    if spec.evidence == "docs":
        message = f"Adapter is based on documentation only ({spec.tested_version})"
        return None, _check("agent.runtime", UNKNOWN, message)
    if spec.version_command:
        done = run_command(spec.version_command)
        if done is not None and done.returncode == 0 and done.stdout.split():
            version = done.stdout.split()[0]
    if version is None:
        message = f"Cannot read the installed {spec.name} version"
        return None, _check("agent.runtime", UNKNOWN, message)
    if version == spec.tested_version:
        message = f"{spec.name} {version} is the version the adapter was checked on"
        return version, _check("agent.runtime", PASS, message)
    message = (
        f"{spec.name} {version} is installed; its capabilities were checked on "
        f"{spec.tested_version}"
    )
    return version, _check("agent.runtime", UNKNOWN, message)


def _repos(ws: Workspace) -> CheckResult:
    missing = ws.missing_paths()
    if missing:
        listing = ", ".join(str(p) for p in missing)
        return _check("workspace.repos", FAIL, f"Repo directories not found: {listing}")
    return _check("workspace.repos", PASS, f"All {len(ws.repos)} repos present")


def _agents_md(ws: Workspace, root: Path, agent: str) -> list[CheckResult]:
    """Presence, size and completeness of the rules file on disk."""
    check_id = "instructions.agents_md"
    try:
        text = (root / "AGENTS.md").read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        return [_check(check_id, FAIL, f"AGENTS.md cannot be read: {e}")]
    size, status = size_status(text)
    bootstrap = ws.standards.layout == "bootstrap"
    if status == "fail" and (bootstrap or agent == "agy"):
        result = _check(
            check_id,
            FAIL,
            f"AGENTS.md is {size:,} bytes, over the {FAIL_BYTES:,}-byte cap",
        )
    elif bootstrap and END_MARKER not in text:
        result = _check(
            check_id, FAIL, f"AGENTS.md is incomplete: no '{END_MARKER}' line"
        )
    elif status != "ok":
        result = _check(check_id, WARN, f"AGENTS.md is large ({size:,} bytes)")
    else:
        message = f"AGENTS.md present ({size:,} bytes; cap {FAIL_BYTES:,})"
        result = _check(check_id, PASS, message)
    hint = (
        f"The agent must confirm that it can see the line '{END_MARKER}'"
        if bootstrap
        else "The agent must confirm that it was given the whole file"
    )
    ingestion = _check(
        "instructions.ingestion",
        UNKNOWN,
        f"No tool can see whether the agent loaded AGENTS.md. {hint}",
    )
    return [result, ingestion]


def _standards(ws: Workspace, root: Path, library: Path) -> list[CheckResult]:
    """One result per on-demand standard this workspace selects."""
    if ws.standards.layout != "bootstrap":
        return []
    try:
        chosen = [
            s
            for s in load_library(library)
            if s.meta.load_mode is LoadMode.on_demand
            and s.selected(
                "workspace", ws.standards.base, ws.standards.modules, ws.agents.enabled
            )
        ]
    except StandardsError as e:
        return [_check("standards.library", FAIL, str(e))]
    results = []
    for std in chosen:
        present = (root / std.output_path).is_file()
        results.append(
            _check(
                f"standard.{std.meta.id}",
                PASS if present else FAIL,
                f"{std.output_path} {'available' if present else 'is missing'}",
                standard_id=std.meta.id,
                evidence=std.output_path,
            )
        )
    return results


def _env_names(path: Path) -> set[str]:
    """Names with a non-empty value in an env file. Values are never returned."""
    names = set()
    for line in path.read_text().splitlines():
        name, sep, value = line.strip().removeprefix("export ").partition("=")
        if sep and not name.startswith("#") and value.strip().strip("'\""):
            names.add(name.strip())
    return names


def _mcp(ws: Workspace, root: Path) -> list[CheckResult]:
    """``.mcp.json`` is valid, and each server's command and credentials exist."""
    try:
        text = (root / ".mcp.json").read_text()
        problems = portability_problems(text)
        servers = json.loads(text).get("mcpServers", {})
    except (OSError, ValueError, AttributeError, TypeError) as e:
        return [_check("mcp.config", FAIL, f".mcp.json is missing or invalid: {e}")]
    if problems:
        message = f".mcp.json is not portable: {'; '.join(problems)}"
        return [_check("mcp.config", FAIL, message)]
    message = f".mcp.json valid ({len(servers)} server(s))"
    results = [_check("mcp.config", PASS, message)]
    for server in ws.mcp.servers:
        check_id, entry = f"mcp.server.{server.name}", servers.get(server.name)
        if entry is None:
            message = f"{server.name} is not in .mcp.json"
            results.append(_check(check_id, FAIL, message))
            continue
        problems = []
        if shutil.which(entry["command"]) is None:
            problems.append(f"command '{entry['command']}' is not on PATH")
        env_file = root / server.env_file  # an absolute env_file replaces root
        needed = server.profile.secret_vars if server.profile else ()
        try:
            have = _env_names(env_file) | {k for k, v in os.environ.items() if v}
            unset = [n for n in needed if n not in have]
            if unset:
                problems.append(f"{server.env_file} does not set {', '.join(unset)}")
        except (OSError, UnicodeDecodeError) as e:
            reason = getattr(e, "strerror", None) or "not a text file"
            problems.append(f"cannot read {server.env_file} ({reason})")
        results.append(
            _check(check_id, FAIL, f"{server.name}: {'; '.join(problems)}")
            if problems
            else _check(
                check_id,
                PASS,
                f"{server.name}: command and credential names present "
                "(server not contacted)",
                evidence=server.env_file,
            )
        )
    return results


def _sync(
    ws: Workspace, root: Path, agent: str, fragments: Path, reported: set[str]
) -> list[CheckResult]:
    """``generate --check`` for the shared files and this agent's own.

    ``reported`` lists missing files that another check already failed on.
    """
    try:
        drift = diff_plan(root, plan_render(ws, root, fragments))
    except WorkspaceError as e:
        return [_check("sync", FAIL, f"Cannot compare with workspace.yaml: {e}")]

    def foreign(d: Drift) -> bool:
        return any(a.owns(d.path) for n, a in ADAPTERS.items() if n != agent)

    others = [d.path for d in drift if foreign(d)]
    mine = [d for d in drift if not foreign(d) and d.path not in reported]
    results = [
        _check(
            f"sync.{d.path}",
            FAIL if d.kind == "missing" else WARN,
            f"{d.path} is {d.kind}. Run dev-standards generate",
            evidence=d.cause,
        )
        for d in mine
    ]
    if not results and not reported:
        message = "Generated files match workspace.yaml (generate --check)"
        results.append(_check("sync", PASS, message))
    if others:
        logger.info(f"Drift in other agents' files, not part of this report: {others}")
    return results


def _capabilities(ws: Workspace, adapter: AgentAdapter) -> list[CheckResult]:
    """What the workspace requires against what the runtime provides."""
    results = []
    for capability, requirement in ws.capabilities.items():
        if not requirement.required:
            continue
        support = adapter.spec.capabilities[capability]
        note = adapter.spec.notes.get(capability, "")
        results.append(
            _check(
                f"capability.{capability.value}",
                _SUPPORT_STATUS[support],
                f"{capability.value} is {support.value}. {note}".strip(),
                capability=capability.value,
                evidence=f"{adapter.spec.name} adapter, {adapter.spec.tested_version}",
            )
        )
    return results


def load(path: Path) -> tuple[Workspace, Path]:
    """The workspace at ``path``; missing repos become a check, not an error."""
    root = path.resolve()
    return load_workspace(root / YAML_NAME, check_paths=False), root


def validate_agent(ws: Workspace, root: Path, agent: str) -> EnvironmentReport:
    """Run every check for one agent."""
    adapter = ADAPTERS[agent]
    fragments = resolve_fragments_dir()
    version, runtime = _runtime(adapter)
    declared = _declared(ws, agent)
    standards = _standards(ws, root, fragments.parent / "standards")
    missing = {c.evidence for c in standards if c.status is FAIL and c.evidence}
    if not (root / "AGENTS.md").exists():
        missing.add("AGENTS.md")
    if not (root / ".mcp.json").exists():
        missing.add(".mcp.json")
    checks = [
        declared,
        runtime,
        _repos(ws),
        *_agents_md(ws, root, agent),
        *standards,
        *_mcp(ws, root),
        *_sync(ws, root, agent, fragments, missing),
        *_capabilities(ws, adapter),
    ]
    if declared.status is PASS:
        checks += adapter.validate(ws, root)
    return EnvironmentReport(
        workspace=ws.name,
        repositories=[r.name for r in ws.repos],
        agent=agent,
        adapter_version=adapter.spec.tested_version,
        runtime_version=version,
        declared=declared.status is PASS,
        timestamp=datetime.now(UTC),
        checks=checks,
    )
