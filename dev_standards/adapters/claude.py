"""Claude Code: ``CLAUDE.md`` bridge, MCP write-tool deny rules, sibling repo access."""

from pathlib import Path
from typing import TYPE_CHECKING

from .base import dump_json, load_json_object, read_text, remainder
from .models import AdapterSpec, CapabilityName, CapabilitySupport, Desired

if TYPE_CHECKING:
    from dev_standards.workspace.models import Workspace

BRIDGE = "@AGENTS.md\n"
SETTINGS = ".claude/settings.json"
SETTINGS_LOCAL = ".claude/settings.local.json"


def _write_rules(ws: "Workspace") -> list[str]:
    return [f"mcp__{server}__{tool}" for server, tool in ws.write_tools()]


def _permissions(data: dict) -> dict:
    permissions = data.get("permissions")
    return permissions if isinstance(permissions, dict) else {}


def render_settings_json(ws: "Workspace", existing: str | None, path: Path) -> str:
    """``.claude/settings.json`` — deny each write tool unless writes are allowed.

    Owns ``enableAllProjectMcpServers`` and this workspace's write-tool deny entries;
    other keys and hand-added deny rules survive a render.
    """
    ours = _write_rules(ws)
    data = load_json_object(existing, path)
    data["enableAllProjectMcpServers"] = True
    permissions = _permissions(data)
    kept = [e for e in permissions.get("deny", []) if e not in ours]
    permissions["deny"] = kept + ([] if ws.allow_writes else ours)
    data["permissions"] = permissions
    return dump_json(data)


def render_settings_local(ws: "Workspace", existing: str | None, path: Path) -> str:
    """Merge ``permissions.additionalDirectories`` into the existing local settings."""
    data = load_json_object(existing, path)
    permissions = _permissions(data)
    permissions["additionalDirectories"] = [str(ws.repo_path(r)) for r in ws.repos]
    data["permissions"] = permissions
    return dump_json(data)


class ClaudeAdapter:
    """Claude Code reads CLAUDE.md, ``.mcp.json`` and ``.claude/settings*.json``."""

    spec = AdapterSpec(
        name="claude",
        tested_version="2.1.357",
        evidence="run",
        capabilities={
            CapabilityName.instruction_files: CapabilitySupport.NATIVE,
            CapabilityName.skills: CapabilitySupport.NATIVE,
            CapabilityName.lifecycle_hooks: CapabilitySupport.NATIVE,
            CapabilityName.mcp: CapabilitySupport.NATIVE,
            CapabilityName.permission_enforcement: CapabilitySupport.NATIVE,
            CapabilityName.session_protocol: CapabilitySupport.EMULATED,
        },
        notes={
            CapabilityName.instruction_files: "CLAUDE.md imports AGENTS.md.",
            CapabilityName.session_protocol: "Instructions only; nothing enforces it.",
        },
    )

    def render(self, ws: "Workspace", root: Path) -> dict[str, Desired]:
        """The bridge file plus both merged settings files."""
        settings, local = root / SETTINGS, root / SETTINGS_LOCAL
        return {
            "CLAUDE.md": BRIDGE,
            SETTINGS: render_settings_json(ws, read_text(settings), settings),
            SETTINGS_LOCAL: render_settings_local(ws, read_text(local), local),
        }

    def gitignore(self, ws: "Workspace") -> list[str]:
        """Local settings hold absolute repo paths."""
        return [SETTINGS_LOCAL]

    def owns(self, rel: str) -> bool:
        """The bridge and the two settings files."""
        return rel in ("CLAUDE.md", SETTINGS, SETTINGS_LOCAL)

    def release(self, rel: str, current: str, ws: "Workspace") -> str | None:
        """Drop our keys; hand-written CLAUDE.md text and other settings stay."""
        if rel == "CLAUDE.md":
            return None if current.strip() == BRIDGE.strip() else current
        data = load_json_object(current, rel)
        permissions = _permissions(data)
        if rel == SETTINGS_LOCAL:
            permissions.pop("additionalDirectories", None)
        else:
            data.pop("enableAllProjectMcpServers", None)
            ours = _write_rules(ws)
            deny = [e for e in permissions.get("deny", []) if e not in ours]
            permissions.pop("deny", None)
            if deny:
                permissions["deny"] = deny
        if not permissions:
            data.pop("permissions", None)
        return remainder(data)
