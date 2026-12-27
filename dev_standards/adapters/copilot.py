"""GitHub Copilot in VS Code: multi-root workspace file and optional shims."""

from pathlib import Path
from typing import TYPE_CHECKING

from dev_standards.conformance.models import CheckResult, CheckStatus

from .base import (
    GENERATED_NOTE,
    AdapterError,
    dump_json,
    load_json_object,
    read_text,
    remainder,
)
from .models import AdapterSpec, CapabilityName, CapabilitySupport, Desired

if TYPE_CHECKING:
    from dev_standards.workspace.models import Workspace

INSTRUCTIONS = ".github/copilot-instructions.md"
VSCODE_MCP = ".vscode/mcp.json"
SUFFIX = ".code-workspace"
POINTER = (
    f"<!-- {GENERATED_NOTE} from workspace.yaml. Do not edit. -->\n"
    "Read [`AGENTS.md`](../AGENTS.md) at the workspace root before any work and\n"
    "follow it. It holds the rules for every agent and points to the details.\n"
)


def render_code_workspace(ws: "Workspace", existing: str | None, path: Path) -> str:
    """Own ``folders`` (the workspace first, then each repo); keep the other keys."""
    data = load_json_object(existing, path)
    folders = [{"name": ws.name, "path": "."}]
    folders += [{"name": r.name, "path": str(ws.repo_path(r))} for r in ws.repos]
    return dump_json({"folders": folders, **_without(data, "folders")})


def render_vscode_mcp(
    portable: dict[str, dict], existing: str | None, path: Path
) -> str:
    """``.vscode/mcp.json`` for older VS Code: our servers under ``servers``."""
    data = load_json_object(existing, path)
    servers = data.get("servers")
    ours = {name: {"type": "stdio", **entry} for name, entry in portable.items()}
    data["servers"] = {**(servers if isinstance(servers, dict) else {}), **ours}
    return dump_json(data)


def _without(data: dict, key: str) -> dict:
    return {k: v for k, v in data.items() if k != key}


class CopilotAdapter:
    """Copilot reads AGENTS.md and a root ``.mcp.json``; VS Code mounts the repos."""

    spec = AdapterSpec(
        name="copilot",
        tested_version="VS Code docs, 2026-12-23",
        evidence="docs",
        capabilities={
            CapabilityName.instruction_files: CapabilitySupport.NATIVE,
            CapabilityName.skills: CapabilitySupport.NATIVE,
            CapabilityName.lifecycle_hooks: CapabilitySupport.NATIVE,
            CapabilityName.mcp: CapabilitySupport.NATIVE,
            CapabilityName.permission_enforcement: CapabilitySupport.UNSUPPORTED,
            CapabilityName.session_protocol: CapabilitySupport.EMULATED,
        },
        notes={
            CapabilityName.mcp: (
                "The docs do not say which folder's .mcp.json a multi-root window "
                "reads; the workspace folder is listed first."
            ),
            CapabilityName.permission_enforcement: (
                "Tool approvals are user settings; no workspace file can deny an MCP "
                "tool. Use graph.read_only: true if writes must be impossible."
            ),
            CapabilityName.session_protocol: "Instructions only; nothing enforces it.",
        },
    )

    def render(self, ws: "Workspace", root: Path) -> dict[str, Desired]:
        """Only the files switched on under ``agents.copilot``."""
        options = ws.agents.copilot
        plan: dict[str, Desired] = {}
        if options.emit_code_workspace and not ws.is_repo:
            path = root / f"{ws.name}{SUFFIX}"
            plan[path.name] = render_code_workspace(ws, read_text(path), path)
        if options.emit_instructions_pointer:
            current = read_text(root / INSTRUCTIONS)
            if current is not None and GENERATED_NOTE not in current:
                raise AdapterError(
                    f"{INSTRUCTIONS} exists and was not generated; move its text or "
                    "set agents.copilot.emit_instructions_pointer: false"
                )
            plan[INSTRUCTIONS] = POINTER
        if options.emit_vscode_mcp_shim and not ws.is_repo:
            path = root / VSCODE_MCP
            plan[VSCODE_MCP] = render_vscode_mcp(
                ws.mcp_servers(root), read_text(path), path
            )
        return plan

    def gitignore(self, ws: "Workspace") -> list[str]:
        """The workspace file holds absolute repo paths."""
        if ws.is_repo or not ws.agents.copilot.emit_code_workspace:
            return []
        return [f"{ws.name}{SUFFIX}"]

    def owns(self, rel: str) -> bool:
        """The two shims, and any root ``*.code-workspace`` (it may be renamed)."""
        return rel in (INSTRUCTIONS, VSCODE_MCP) or (
            rel.endswith(SUFFIX) and "/" not in rel
        )

    def hashable(self, rel: str, ws: "Workspace") -> bool:
        """The workspace file and the VS Code shim keep the user's own entries."""
        return rel != VSCODE_MCP and not (rel.endswith(SUFFIX) and "/" not in rel)

    def merges(self, rel: str, ws: "Workspace") -> bool:
        """The VS Code shim and a root workspace file keep the user's entries."""
        return rel == VSCODE_MCP or (rel.endswith(SUFFIX) and "/" not in rel)

    def release(self, rel: str, current: str, ws: "Workspace") -> str | None:
        """Drop our folders or servers; the user's other keys stay."""
        if rel == INSTRUCTIONS:
            return None if GENERATED_NOTE in current else current
        data = load_json_object(current, rel)
        if rel == VSCODE_MCP:
            servers = data.get("servers")
            ours = {s.name for s in ws.mcp.servers}
            kept = {
                k: v
                for k, v in (servers if isinstance(servers, dict) else {}).items()
                if k not in ours
            }
            data = _without(data, "servers") | ({"servers": kept} if kept else {})
        else:
            data = _without(data, "folders")
        return remainder(data)

    def validate(self, ws: "Workspace", root: Path) -> list[CheckResult]:
        """Limits of the runtime that no generated file can close."""
        results = []
        tools = [f"{server}/{tool}" for server, tool in ws.write_tools()]
        read_only = ws.graph is not None and ws.graph.read_only
        if tools and not read_only:
            results.append(
                CheckResult(
                    check_id="copilot.mcp_write_policy",
                    capability=CapabilityName.permission_enforcement.value,
                    status=CheckStatus.WARN,
                    message=(
                        f"No workspace file can deny or gate {', '.join(tools)}; only "
                        "your own approval prompts stand in the way"
                    ),
                )
            )
        if ws.mcp.servers and ws.agents.copilot.emit_code_workspace:
            results.append(
                CheckResult(
                    check_id="copilot.mcp_multi_root",
                    capability=CapabilityName.mcp.value,
                    status=CheckStatus.UNKNOWN,
                    message=self.spec.notes[CapabilityName.mcp],
                )
            )
        return results
