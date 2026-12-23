"""Antigravity CLI: workspace MCP plugin, launch helper, per-session permissions."""

import shlex
from pathlib import Path
from typing import TYPE_CHECKING

from .base import GENERATED_NOTE, dump_json
from .models import (
    AdapterSpec,
    CapabilityName,
    CapabilitySupport,
    Desired,
    Link,
    Script,
)

if TYPE_CHECKING:
    from dev_standards.workspace.models import Workspace

PLUGIN = "workspace-mcp"
PLUGIN_DIR = f".agents/plugins/{PLUGIN}"
HELPER_DIR = ".agents/agy"
LAUNCHER = f"{HELPER_DIR}/launch.sh"
SETTINGS = f"{HELPER_DIR}/settings.json"


def render_permissions(ws: "Workspace") -> str:
    """Session settings: each MCP write tool is denied, or asked about if allowed.

    A plugin's server is addressed as ``<plugin>_<server>``; a rule for the bare server
    name never matches (seen on 1.6.2). The CLI resolves deny > ask > allow, so these
    win over an allow rule in the user's own settings.
    """
    policy = ws.agents.agy.mcp_write_policy if ws.allow_writes else "deny"
    rules = [f"mcp({PLUGIN}_{server}/{tool})" for server, tool in ws.write_tools()]
    return dump_json({"permissions": {policy: rules} if rules else {}})


def render_launcher(ws: "Workspace") -> str:
    """Shell helper that mounts every sibling repo and applies the permissions."""
    dirs = "".join(
        f"  --add-dir {shlex.quote(str(ws.repo_path(r)))} \\\n" for r in ws.repos
    )
    return (
        "#!/usr/bin/env bash\n"
        f"# {GENERATED_NOTE} from workspace.yaml. Do not edit.\n"
        "# Starts agy in this workspace with its sibling repos and MCP write policy.\n"
        "# Usage: .agents/agy/launch.sh [agy arguments]\n"
        "set -euo pipefail\n"
        'cd "$(dirname "${BASH_SOURCE[0]}")/../.."\n'
        "exec agy \\\n"
        f'{dirs}  --settings "$PWD/{SETTINGS}" "$@"\n'
    )


class AgyAdapter:
    """agy loads AGENTS.md itself; workspace MCP servers must come from a plugin."""

    spec = AdapterSpec(
        name="agy",
        tested_version="1.6.2",
        evidence="run",
        capabilities={
            CapabilityName.instruction_files: CapabilitySupport.NATIVE,
            CapabilityName.skills: CapabilitySupport.NATIVE,
            CapabilityName.lifecycle_hooks: CapabilitySupport.NATIVE,
            CapabilityName.mcp: CapabilitySupport.NATIVE,
            CapabilityName.permission_enforcement: CapabilitySupport.EMULATED,
            CapabilityName.session_protocol: CapabilitySupport.EMULATED,
        },
        notes={
            CapabilityName.instruction_files: "A rule file is cut at 24,000 bytes.",
            CapabilityName.mcp: "Needs a plugin; a root .mcp.json is not read.",
            CapabilityName.permission_enforcement: (
                f"No workspace permission file. The MCP write policy applies only when "
                f"agy is started with {LAUNCHER}."
            ),
            CapabilityName.session_protocol: "Instructions only; nothing enforces it.",
        },
    )

    def render(self, ws: "Workspace", root: Path) -> dict[str, Desired]:
        """The MCP plugin and the launch helper with its session settings."""
        return {
            f"{PLUGIN_DIR}/plugin.json": dump_json(
                {"name": PLUGIN, "version": "1.0.0"}  # --strict wants a version
            ),
            f"{PLUGIN_DIR}/mcp_config.json": Link("../../../.mcp.json"),
            SETTINGS: render_permissions(ws),
            LAUNCHER: Script(render_launcher(ws)),
        }

    def gitignore(self, ws: "Workspace") -> list[str]:
        """Only the generated folders: hand-written ``.agents/`` files stay tracked."""
        return [f"{PLUGIN_DIR}/", f"{HELPER_DIR}/"]

    def owns(self, rel: str) -> bool:
        """Exactly the four generated files."""
        return rel in (
            f"{PLUGIN_DIR}/plugin.json",
            f"{PLUGIN_DIR}/mcp_config.json",
            SETTINGS,
            LAUNCHER,
        )

    def release(self, rel: str, current: str, ws: "Workspace") -> str | None:
        """Everything here is generated whole, in folders of our own: delete it."""
        return None
