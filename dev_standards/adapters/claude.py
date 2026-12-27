"""Claude Code: ``CLAUDE.md`` bridge, MCP write-tool deny rules, sibling repo access."""

import logging
from pathlib import Path
from typing import TYPE_CHECKING

from dev_standards.conformance.models import CheckResult, CheckStatus

from .base import AdapterError, dump_json, load_json_object, read_text, remainder
from .models import AdapterSpec, CapabilityName, CapabilitySupport, Desired

if TYPE_CHECKING:
    from dev_standards.workspace.models import Workspace

logger = logging.getLogger(__name__)

BRIDGE = "@AGENTS.md\n"
SETTINGS = ".claude/settings.json"
SETTINGS_LOCAL = ".claude/settings.local.json"
# Exact commands, so options that write a file still ask.
VALIDATE_RULES = [
    "Bash(dev-standards validate)",
    "Bash(dev-standards validate --agent claude)",
]


def _write_rules(ws: "Workspace") -> list[str]:
    return [f"mcp__{server}__{tool}" for server, tool in ws.write_tools()]


def _permissions(data: dict) -> dict:
    permissions = data.get("permissions")
    return permissions if isinstance(permissions, dict) else {}


def render_bridge(existing: str | None) -> str:
    """A repo's ``CLAUDE.md``: the import line first, its own text kept."""
    if existing is None:
        return BRIDGE
    if BRIDGE.strip() in (line.strip() for line in existing.splitlines()):
        return existing
    return f"{BRIDGE}\n{existing}"


def render_settings_json(ws: "Workspace", existing: str | None, path: Path) -> str:
    """``.claude/settings.json`` — deny each write tool unless writes are allowed.

    Owns ``enableAllProjectMcpServers``, this workspace's write-tool deny entries and
    the allow entries for the startup check; other keys and rules survive a render.
    """
    ours = _write_rules(ws)
    data = load_json_object(existing, path)
    if not ws.is_repo:  # a repo's MCP servers are not ours to approve
        data["enableAllProjectMcpServers"] = True
    permissions = _permissions(data)
    allowed = [e for e in permissions.get("allow", []) if e not in VALIDATE_RULES]
    permissions["allow"] = allowed + VALIDATE_RULES
    kept = [e for e in permissions.get("deny", []) if e not in ours]
    if kept or not ws.is_repo:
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
        env_marker="CLAUDECODE",
        version_command=("claude", "--version"),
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
        shared = render_settings_json(ws, read_text(settings), settings)
        if ws.is_repo:
            bridge = render_bridge(read_text(root / "CLAUDE.md"))
            return {"CLAUDE.md": bridge, SETTINGS: shared}
        return {
            "CLAUDE.md": BRIDGE,
            SETTINGS: shared,
            SETTINGS_LOCAL: render_settings_local(ws, read_text(local), local),
        }

    def gitignore(self, ws: "Workspace") -> list[str]:
        """Local settings hold absolute repo paths."""
        return [] if ws.is_repo else [SETTINGS_LOCAL]

    def owns(self, rel: str) -> bool:
        """The bridge and the two settings files."""
        return rel in ("CLAUDE.md", SETTINGS, SETTINGS_LOCAL)

    def hashable(self, rel: str, ws: "Workspace") -> bool:
        """A repo's CLAUDE.md keeps the user's text; both settings files merge."""
        if rel == "CLAUDE.md":
            return not ws.is_repo
        return rel not in (SETTINGS, SETTINGS_LOCAL)

    def merges(self, rel: str, ws: "Workspace") -> bool:
        """Both settings files merge; a repo's CLAUDE.md keeps its own text."""
        if rel == "CLAUDE.md":
            return ws.is_repo
        return rel in (SETTINGS, SETTINGS_LOCAL)

    def release(self, rel: str, current: str, ws: "Workspace") -> str | None:
        """Drop our keys; hand-written CLAUDE.md text and other settings stay."""
        if rel == "CLAUDE.md":
            return None if current.strip() == BRIDGE.strip() else current
        data = load_json_object(current, rel)
        permissions = _permissions(data)
        if rel == SETTINGS_LOCAL:
            permissions.pop("additionalDirectories", None)
        else:
            if not ws.is_repo:
                data.pop("enableAllProjectMcpServers", None)
            for key, ours in (("deny", _write_rules(ws)), ("allow", VALIDATE_RULES)):
                kept = [e for e in permissions.pop(key, []) if e not in ours]
                if kept:
                    permissions[key] = kept
        if not permissions:
            data.pop("permissions", None)
        return remainder(data)

    def validate(self, ws: "Workspace", root: Path) -> list[CheckResult]:
        """The MCP write tools are denied whenever the workspace says so."""
        rules = _write_rules(ws)
        if not rules or ws.allow_writes:
            return []
        try:
            data = load_json_object(read_text(root / SETTINGS), SETTINGS)
        except AdapterError as e:
            data = {}
            logger.debug(f"Treating {SETTINGS} as empty: {e}")
        deny = _permissions(data).get("deny") or []
        missing = [r for r in rules if r not in deny]
        return [
            CheckResult(
                check_id="claude.mcp_write_policy",
                capability=CapabilityName.permission_enforcement.value,
                status=CheckStatus.FAIL if missing else CheckStatus.PASS,
                message=(
                    f"{SETTINGS} does not deny {', '.join(missing)}"
                    if missing
                    else f"MCP writes are denied in {SETTINGS}"
                ),
                evidence=SETTINGS,
            )
        ]
