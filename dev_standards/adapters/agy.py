"""Antigravity CLI: workspace MCP plugin, launch helper, per-session permissions."""

import logging
import shlex
from fnmatch import fnmatchcase
from pathlib import Path
from typing import TYPE_CHECKING

from dev_standards.conformance.models import CheckResult, CheckStatus

from .base import (
    GENERATED_NOTE,
    AdapterError,
    dump_json,
    load_json_object,
    read_text,
    run_command,
)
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

logger = logging.getLogger(__name__)

PLUGIN = "workspace-mcp"
PLUGIN_DIR = f".agents/plugins/{PLUGIN}"
HELPER_DIR = ".agents/agy"
LAUNCHER = f"{HELPER_DIR}/launch.sh"
SETTINGS = f"{HELPER_DIR}/settings.json"
USER_SETTINGS = ".gemini/antigravity-cli/settings.json"  # under the home folder
# A command rule also matches the command with more arguments (seen on 1.6.3).
VALIDATE_RULE = "command(dev-standards validate)"


def render_permissions(ws: "Workspace") -> str:
    """Session settings: each MCP write tool is denied, or asked about if allowed.

    The startup check may run without a prompt, which print mode could not answer.

    A plugin's server is addressed as ``<plugin>_<server>``; a rule for the bare server
    name never matches (seen on 1.6.2). The CLI resolves deny > ask > allow, so these
    win over an allow rule in the user's own settings.
    """
    policy = ws.agents.agy.mcp_write_policy if ws.allow_writes else "deny"
    rules = [f"mcp({PLUGIN}_{server}/{tool})" for server, tool in ws.write_tools()]
    permissions = {"allow": [VALIDATE_RULE]} | ({policy: rules} if rules else {})
    return dump_json({"permissions": permissions})


def _mcp_rules(settings: dict) -> dict[str, list[str]]:
    """``{allow|ask|deny: [server/tool, ...]}`` from a settings file."""
    permissions = settings.get("permissions")
    if not isinstance(permissions, dict):
        return {}
    return {
        effect: [
            rule[4:-1]
            for rule in permissions.get(effect) or []
            if isinstance(rule, str) and rule.startswith("mcp(") and rule.endswith(")")
        ]
        for effect in ("allow", "ask", "deny")
    }


def check_user_rules(ws: "Workspace", settings: dict) -> list[CheckResult]:
    """Rules in the user's own settings that miss, or override, this workspace's."""
    rules = _mcp_rules(settings)
    results = []
    for server in ws.mcp.servers:
        real = f"{PLUGIN}_{server.name}"
        dead = [
            f"{effect} mcp({rule})"
            for effect, found in rules.items()
            for rule in found
            if rule.startswith(f"{server.name}/")
            and not any(
                fnmatchcase(f"{real}/{rule.split('/', 1)[1]}", other) for other in found
            )
        ]
        if dead:
            message = (
                f"Global rules have no effect here: {', '.join(dead)}. This "
                f"workspace's server is addressed as {real}"
            )
        else:
            message = f"No global rule misses this workspace's server {real}"
        results.append(
            CheckResult(
                check_id=f"agy.global_rules.{server.name}",
                capability=CapabilityName.permission_enforcement.value,
                status=CheckStatus.WARN if dead else CheckStatus.PASS,
                message=message,
                evidence=f"~/{USER_SETTINGS}",
            )
        )
    if ws.allow_writes and ws.agents.agy.mcp_write_policy == "ask":
        for server, tool in ws.write_tools():
            target = f"{PLUGIN}_{server}/{tool}"
            if any(fnmatchcase(target, rule) for rule in rules.get("deny", [])):
                results.append(
                    CheckResult(
                        check_id=f"agy.global_deny.{server}",
                        capability=CapabilityName.permission_enforcement.value,
                        status=CheckStatus.WARN,
                        message=(
                            f"A global deny rule blocks mcp({target}), so "
                            "mcp_write_policy: ask never prompts"
                        ),
                        evidence=f"~/{USER_SETTINGS}",
                    )
                )
    return results


def check_plugin(root: Path) -> CheckResult:
    """Ask agy itself whether it would load the workspace plugin."""
    args = ["agy", "plugin", "validate", str(root / PLUGIN_DIR), "--strict"]
    done = run_command(args)
    if done is None:
        status, message = (
            CheckStatus.UNKNOWN,
            "agy could not be run to check the plugin",
        )
    elif done.returncode == 0:
        status, message = CheckStatus.PASS, f"agy accepts the plugin {PLUGIN}"
    else:
        lines = (done.stdout + done.stderr).strip().splitlines()
        detail = lines[-1].strip() if lines else f"exit code {done.returncode}"
        status = CheckStatus.FAIL
        message = f"agy rejects the plugin {PLUGIN}: {detail}"
    return CheckResult(
        check_id="agy.plugin",
        capability=CapabilityName.mcp.value,
        status=status,
        message=message,
        evidence="agy plugin validate --strict",
    )


# agy's --settings replaces each permission list of the user's own settings instead of
# adding to it (seen on 1.6.3), so the launcher passes the union.
_MERGE = f"""\
import json, pathlib, sys
user = pathlib.Path.home() / "{USER_SETTINGS}"
mine = json.loads(user.read_text()) if user.exists() else {{}}
session = json.loads(pathlib.Path(sys.argv[1]).read_text())
rules = mine.get("permissions") or {{}}
for effect, ours in session["permissions"].items():
    theirs = rules.get(effect) or []
    session["permissions"][effect] = theirs + [r for r in ours if r not in theirs]
print(json.dumps(session))
"""


def render_launcher(ws: "Workspace") -> str:
    """Shell helper that mounts every sibling repo and applies the permissions."""
    dirs = "".join(
        f"  --add-dir {shlex.quote(str(ws.repo_path(r)))} \\\n" for r in ws.repos
    )
    return (
        "#!/usr/bin/env bash\n"
        f"# {GENERATED_NOTE} from workspace.yaml. Do not edit.\n"
        "# Starts agy in this workspace with its sibling repos and MCP write policy.\n"
        "# Your own agy permission rules stay in force; these are added to them.\n"
        "# Usage: .agents/agy/launch.sh [agy arguments]\n"
        "set -euo pipefail\n"
        'cd "$(dirname "${BASH_SOURCE[0]}")/../.."\n'
        f"settings=$(python3 - {SETTINGS} <<'PY'\n{_MERGE}PY\n)\n"
        "exec agy \\\n"
        f'{dirs}  --settings "$settings" "$@"\n'
    )


class AgyAdapter:
    """agy loads AGENTS.md itself; workspace MCP servers must come from a plugin."""

    spec = AdapterSpec(
        name="agy",
        tested_version="1.6.3",
        evidence="run",
        env_marker="ANTIGRAVITY_AGENT",
        version_command=("agy", "--version"),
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
        """The MCP plugin and the launch helper with its session settings.

        A single repo needs neither: agy loads its AGENTS.md itself, and there are no
        managed MCP servers or sibling repos.
        """
        if ws.is_repo:
            return {}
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
        return [] if ws.is_repo else [f"{PLUGIN_DIR}/", f"{HELPER_DIR}/"]

    def owns(self, rel: str) -> bool:
        """Exactly the four generated files."""
        return rel in (
            f"{PLUGIN_DIR}/plugin.json",
            f"{PLUGIN_DIR}/mcp_config.json",
            SETTINGS,
            LAUNCHER,
        )

    def hashable(self, rel: str, ws: "Workspace") -> bool:
        """Never: these files hold machine-specific paths and are not committed."""
        return False

    def merges(self, rel: str, ws: "Workspace") -> bool:
        """Never: every agy file is generated whole, nothing of the user's survives."""
        return False

    def release(self, rel: str, current: str, ws: "Workspace") -> str | None:
        """Everything here is generated whole, in folders of our own: delete it."""
        return None

    def validate(self, ws: "Workspace", root: Path) -> list[CheckResult]:
        """The plugin loads, and the user's own rules fit this workspace's server."""
        if ws.is_repo:
            return []
        results = [check_plugin(root)]
        try:
            settings = load_json_object(
                read_text(Path.home() / USER_SETTINGS), f"~/{USER_SETTINGS}"
            )
        except (AdapterError, OSError, UnicodeDecodeError) as e:
            logger.debug(f"Skipping the user's agy rules: {e}")
            results.append(
                CheckResult(
                    check_id="agy.global_rules",
                    status=CheckStatus.UNKNOWN,
                    message=f"Cannot read ~/{USER_SETTINGS}",
                )
            )
            return results
        return results + check_user_rules(ws, settings)
