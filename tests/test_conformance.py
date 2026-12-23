"""``dev-standards validate``: rollup, checks, formats, detection and exit codes."""

import json
import subprocess
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError
from typer.testing import CliRunner

from dev_standards.adapters import ADAPTERS
from dev_standards.conformance.checks import detect_agent
from dev_standards.conformance.models import (
    CheckResult,
    CheckStatus,
    ConformanceLevel,
    ConformanceReport,
    EnvironmentReport,
    rollup,
)
from dev_standards.main import app

runner = CliRunner()
P, W, F, U = (
    CheckStatus.PASS,
    CheckStatus.WARN,
    CheckStatus.FAIL,
    CheckStatus.UNKNOWN,
)
BOOT = {"modules": ["neo4j"], "layout": "bootstrap"}
WRITES = {"database": "neo4j", "read_only": False, "allow_writes": True}
SECRET = "hunter2-very-secret"
ENV = (
    "NEO4J_MCP_URI=bolt://x\nexport NEO4J_MCP_USERNAME=u\n"
    f"NEO4J_MCP_PASSWORD='{SECRET}'\n"
)


# --- Models ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("statuses", "level"),
    [
        ([P, P], ConformanceLevel.CONFORMANT),
        ([P, W], ConformanceLevel.PARTIALLY_CONFORMANT),
        ([P, U], ConformanceLevel.PARTIALLY_CONFORMANT),
        ([P, W, U, F], ConformanceLevel.NON_CONFORMANT),
    ],
)
def test_rollup(statuses, level):
    assert rollup(statuses) is level


def _report(*statuses):
    return EnvironmentReport(
        workspace="w",
        agent="claude",
        adapter_version="1",
        declared=True,
        timestamp=datetime.now(UTC),
        checks=[
            CheckResult(check_id=f"c{i}", status=s, message="m")
            for i, s in enumerate(statuses)
        ],
    )


def test_json_round_trip_keeps_the_derived_overall():
    report = ConformanceReport(reports=[_report(P, F)])
    text = report.model_dump_json()
    assert json.loads(text)["reports"][0]["overall"] == "NON-CONFORMANT"
    assert ConformanceReport.model_validate_json(text) == report


def test_a_report_needs_checks_with_unique_ids():
    with pytest.raises(ValidationError):
        _report()
    check = CheckResult(check_id="same", status=P, message="m")
    with pytest.raises(ValidationError, match="duplicate check ids"):
        EnvironmentReport(**(_report(P).model_dump() | {"checks": [check, check]}))


# --- The command -------------------------------------------------------------


class Env:
    """A generated workspace with fake runtimes on PATH and its own home."""

    def __init__(self, tmp_path, make_yaml):
        self.root, self.bin = tmp_path / "ws", tmp_path / "bin"
        self.home = tmp_path / "home"
        for folder in (self.root, self.bin, self.home):
            folder.mkdir()
        self._make = make_yaml
        self.exe("uvx", "exit 0")
        self.exe("claude", f"echo '{ADAPTERS['claude'].spec.tested_version} (x)'")
        self.agy()

    def exe(self, name, body):
        path = self.bin / name
        path.write_text(f"#!/bin/sh\n{body}\n")
        path.chmod(0o755)

    def agy(self, version=ADAPTERS["agy"].spec.tested_version, plugin_rc=0):
        self.exe(
            "agy",
            f'[ "$1" = --version ] && echo {version} && exit 0\n'
            f"echo 'plugin: some problem'; exit {plugin_rc}",
        )

    def generate(self, *agents, **overrides):
        overrides.setdefault("standards", BOOT)
        overrides["agents"] = {"enabled": list(agents)}
        text = self._make(**overrides).read_text()
        (self.root / "workspace.yaml").write_text(text)
        (self.root / ".env").write_text(ENV)
        result = runner.invoke(app, ["generate", str(self.root)])
        assert result.exit_code == 0, result.output
        return self

    def rules(self, **permissions):
        path = self.home / ".gemini/antigravity-cli/settings.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"permissions": permissions}))

    def run(self, *args, code=0):
        result = runner.invoke(app, ["validate", str(self.root), *args])
        assert result.exit_code == code, result.output
        return result

    def checks(self, agent, code=0):
        """``{check_id: check}`` from the JSON report."""
        out = self.run("--agent", agent, "--format", "json", code=code).stdout
        (report,) = json.loads(out)["reports"]
        return {c["check_id"]: c for c in report["checks"]}

    def files(self):
        return {
            p: (p.lstat().st_mtime_ns, p.read_bytes() if p.is_file() else b"")
            for p in self.root.rglob("*")
        }


@pytest.fixture
def env(tmp_path, make_yaml, monkeypatch):
    made = Env(tmp_path, make_yaml)
    monkeypatch.setenv("PATH", f"{made.bin}:/usr/bin:/bin")
    monkeypatch.setenv("HOME", str(made.home))
    for adapter in ADAPTERS.values():
        if adapter.spec.env_marker:
            monkeypatch.delenv(adapter.spec.env_marker, raising=False)
    for name in ("URI", "USERNAME", "PASSWORD"):
        monkeypatch.delenv(f"NEO4J_MCP_{name}", raising=False)
    return made


def _not_passing(checks):
    return {i: c["status"] for i, c in checks.items() if c["status"] != "PASS"}


@pytest.mark.parametrize("agent", ["claude", "agy"])
def test_clean_workspace_leaves_only_ingestion_unverified(env, agent):
    env.generate("claude", "agy")
    before = env.files()
    checks = env.checks(agent)
    assert _not_passing(checks) == {"instructions.ingestion": "UNKNOWN"}
    assert checks["standard.std-neo4j"]["standard_id"] == "std-neo4j"
    assert env.files() == before  # read-only


def test_undeclared_agent_fails(env):
    env.generate("claude")
    checks = env.checks("agy", code=1)
    assert _not_passing(checks) == {
        "agent.declared": "FAIL",
        "instructions.ingestion": "UNKNOWN",
    }


def test_missing_and_edited_files(env):
    env.generate("claude", "agy")
    (env.root / "docs/standards/neo4j.md").unlink()
    (env.root / "CLAUDE.md").unlink()
    (env.root / ".env.example").write_text("edited\n")
    checks = env.checks("claude", code=1)
    bad = _not_passing(checks)
    bad.pop("instructions.ingestion")
    # The missing standard is reported once, by its own check.
    assert bad == {
        "standard.std-neo4j": "FAIL",
        "sync.CLAUDE.md": "FAIL",
        "sync..env.example": "WARN",
    }
    # Another agent's missing file is not this agent's failure.
    assert "sync.CLAUDE.md" not in env.checks("agy", code=1)


@pytest.mark.parametrize(
    ("text", "message"),
    [("x" * 24_000, "over the 24,000-byte cap"), ("# short\n", "incomplete")],
)
def test_agents_md_size_and_truncation(env, text, message):
    env.generate("claude")
    (env.root / "AGENTS.md").write_text(text)
    check = env.checks("claude", code=1)["instructions.agents_md"]
    assert check["status"] == "FAIL" and message in check["message"]


def test_missing_shared_files_are_failures_not_crashes(env):
    env.generate("claude")
    (env.root / "AGENTS.md").unlink()
    (env.root / ".mcp.json").unlink()
    checks = env.checks("claude", code=1)
    assert checks["instructions.agents_md"]["status"] == "FAIL"
    assert checks["mcp.config"]["status"] == "FAIL"
    assert "sync.AGENTS.md" not in checks


@pytest.mark.parametrize("text", ["{", "[]", '{"mcpServers": []}', '{"inputs": 1}'])
def test_invalid_mcp_json(env, text):
    env.generate("claude")
    (env.root / ".mcp.json").write_text(text)
    assert env.checks("claude", code=1)["mcp.config"]["status"] == "FAIL"


def test_mcp_command_and_credentials(env, monkeypatch):
    env.generate("claude")
    (env.root / ".env").write_text(
        f"NEO4J_MCP_URI=\n#NEO4J_MCP_USERNAME=u\nNEO4J_MCP_PASSWORD={SECRET}\n"
    )
    (env.bin / "uvx").unlink()
    monkeypatch.setenv("PATH", str(env.bin))
    message = env.checks("claude", code=1)["mcp.server.neo4j"]["message"]
    assert "'uvx' is not on PATH" in message
    assert "does not set NEO4J_MCP_URI, NEO4J_MCP_USERNAME" in message
    (env.root / ".env").unlink()
    message = env.checks("claude", code=1)["mcp.server.neo4j"]["message"]
    assert "cannot read .env" in message


def test_secret_values_are_never_printed(env):
    env.generate("claude", "agy", "copilot")
    for args in ([], ["--format", "json"], ["--debug"]):
        assert SECRET not in env.run(*args).output


def test_missing_repo_is_a_failed_check(env, repos_root):
    env.generate("claude")
    (repos_root / "repo-b").rmdir()
    assert env.checks("claude", code=1)["workspace.repos"]["status"] == "FAIL"


def test_required_capabilities_map_to_statuses(env):
    needs = {
        name: {"required": True}
        for name in ("mcp", "permission_enforcement", "session_protocol")
    }
    env.generate("claude", "agy", "copilot", capabilities=needs)

    def statuses(agent):
        checks = env.checks(agent)
        return [checks[f"capability.{name}"]["status"] for name in needs]

    assert statuses("claude") == ["PASS", "PASS", "UNKNOWN"]
    assert statuses("agy") == ["PASS", "UNKNOWN", "UNKNOWN"]
    assert statuses("copilot") == ["PASS", "WARN", "UNKNOWN"]


def test_copilot_write_policy_is_flagged_unless_the_server_is_read_only(env):
    env.generate("copilot", graph=WRITES)
    checks = env.checks("copilot")
    assert checks["copilot.mcp_write_policy"]["status"] == "WARN"
    assert checks["agent.runtime"]["status"] == "UNKNOWN"
    env.generate("copilot")  # read-only graph
    assert "copilot.mcp_write_policy" not in env.checks("copilot")


def test_claude_fails_when_the_write_deny_rule_is_gone(env):
    env.generate("claude")
    path = env.root / ".claude/settings.json"
    path.write_text("{}")
    check = env.checks("claude", code=1)["claude.mcp_write_policy"]
    assert check["status"] == "FAIL" and "mcp__neo4j__write-cypher" in check["message"]
    path.write_text("{broken")
    checks = env.checks("claude", code=1)
    assert checks["sync"]["status"] == "FAIL"


def test_agy_plugin_and_version(env):
    env.generate("agy")
    env.agy(version="9.9.9", plugin_rc=1)
    checks = env.checks("agy", code=1)
    assert checks["agent.runtime"]["status"] == "UNKNOWN"
    assert checks["agy.plugin"]["status"] == "FAIL"
    assert "some problem" in checks["agy.plugin"]["message"]
    (env.bin / "agy").unlink()
    checks = env.checks("agy")
    assert checks["agent.runtime"]["status"] == checks["agy.plugin"]["status"]
    assert checks["agy.plugin"]["status"] == "UNKNOWN"


def test_agy_global_rules_with_the_wrong_server_name(env):
    env.generate("agy", graph=WRITES)
    bare, real = "mcp(neo4j/read-cypher)", "mcp(workspace-mcp_neo4j/read-cypher)"
    env.rules(allow=[bare, "command(ls)", 7])
    check = env.checks("agy")["agy.global_rules.neo4j"]
    assert check["status"] == "WARN" and f"allow {bare}" in check["message"]
    for good in (real, "mcp(workspace-mcp_neo4j/*)"):
        env.rules(allow=[bare, good])
        assert env.checks("agy")["agy.global_rules.neo4j"]["status"] == "PASS"
    # The right name under another effect does not help.
    env.rules(deny=[bare], allow=[real])
    assert env.checks("agy")["agy.global_rules.neo4j"]["status"] == "WARN"


def test_agy_global_deny_that_defeats_ask(env):
    env.generate("agy", graph=WRITES)
    env.rules(deny=["mcp(workspace-mcp_neo4j/write-cypher)"])
    assert env.checks("agy")["agy.global_deny.neo4j"]["status"] == "WARN"
    env.rules(deny=[])
    assert "agy.global_deny.neo4j" not in env.checks("agy")


def test_unreadable_agy_settings_are_unknown(env):
    env.generate("agy")
    env.rules()
    (env.home / ".gemini/antigravity-cli/settings.json").write_text("{")
    assert env.checks("agy")["agy.global_rules"]["status"] == "UNKNOWN"


# --- Detection, formats, exit codes ------------------------------------------


@pytest.mark.parametrize(
    ("markers", "agent"),
    [
        ({"CLAUDECODE": "1"}, "claude"),
        ({"ANTIGRAVITY_AGENT": "1"}, "agy"),
        ({"CLAUDECODE": "1", "ANTIGRAVITY_AGENT": "1"}, None),
        # Set by the IDE in every terminal, so they identify nobody.
        ({"GEMINI_CLI_IDE_SERVER_PORT": "1", "COPILOT_DEBUG_NONCE": "x"}, None),
        ({}, None),
    ],
)
def test_detect_agent(markers, agent):
    assert detect_agent(markers) == agent


def test_agent_defaults_to_the_detected_one_then_to_all(env, monkeypatch):
    env.generate("claude", "agy")

    def agents():
        reports = json.loads(env.run("--format", "json").stdout)["reports"]
        return [r["agent"] for r in reports]

    assert agents() == ["claude", "agy"]
    monkeypatch.setenv("ANTIGRAVITY_AGENT", "1")
    assert agents() == ["agy"]


def test_text_report_shows_every_status(env):
    env.generate("claude", "copilot", graph=WRITES)
    (env.root / "docs/standards/neo4j.md").unlink()
    out = env.run("--agent", "copilot", code=1).stdout
    for tag in ("[PASS]", "[WARN]", "[FAIL]", "[UNKNOWN]"):
        assert tag in out
    assert "Overall: NON-CONFORMANT" in out
    assert out.count("detailed standard(s) available") == 1


def test_exit_codes(env):
    env.generate("claude", "copilot", graph=WRITES)
    env.run("--agent", "copilot")  # WARN and UNKNOWN do not block
    env.run("--agent", "copilot", "--strict", code=1)
    env.run("--agent", "claude", "--strict")  # UNKNOWN only
    env.run("--agent", "claude", "--fail-on-unknown", code=1)
    (env.root / "CLAUDE.md").unlink()
    env.run("--agent", "claude", code=1)


def test_errors_keep_json_stdout_empty(env):
    (env.root / "workspace.yaml").write_text("name: [\n")
    assert env.run("--format", "json", code=1).stdout == ""
    assert "Invalid YAML" in env.run(code=1).output
    env.generate("claude")
    assert "--agent 'nope'" in env.run("--agent", "nope", code=1).output


def test_out_writes_a_report_and_overwrites_only_reports(env, tmp_path):
    env.generate("claude")
    out = tmp_path / "report.json"
    for _ in range(2):  # replacing an earlier report is fine
        env.run("--out", str(out))
    assert ConformanceReport.model_validate_json(out.read_text()).reports
    other = tmp_path / "package.json"
    other.write_text('{"name": "mine"}')
    env.run("--out", str(other), code=1)
    assert other.read_text() == '{"name": "mine"}'
    env.run("--out", str(tmp_path / "notes.txt"), code=1)
    link = tmp_path / "link.json"
    link.symlink_to(tmp_path / "elsewhere.json")
    env.run("--out", str(link), code=1)
    assert not (tmp_path / "elsewhere.json").exists()


# --- The startup protocol ----------------------------------------------------


def test_bootstrap_carries_the_protocol_and_the_check_is_pre_approved(env):
    env.generate("claude", "agy")
    text = (env.root / "AGENTS.md").read_text()
    section = text.split("## 1. Environment validation")[1].split("## 2.")[0]
    assert "dev-standards validate" in section and "does not exist" not in section
    assert [f"\n{n}. **" in section for n in range(1, 7)] == [True] * 5 + [False]
    assert len(text.encode()) < 18_000
    claude = json.loads((env.root / ".claude/settings.json").read_text())
    assert claude["permissions"]["allow"] == [
        "Bash(dev-standards validate)",
        "Bash(dev-standards validate --agent claude)",
    ]
    agy = json.loads((env.root / ".agents/agy/settings.json").read_text())
    assert agy["permissions"]["allow"] == ["command(dev-standards validate)"]


def test_agy_launcher_adds_to_the_users_own_rules(env):
    """agy's --settings replaces whole lists, so the launcher must pass the union."""
    env.generate("agy", graph=WRITES)
    env.exe("agy", 'while [ "$1" != --settings ]; do shift; done; echo "$2"')
    launch = env.root / ".agents/agy/launch.sh"

    def permissions():
        done = subprocess.run([launch], capture_output=True, text=True, check=True)
        return json.loads(done.stdout)["permissions"]

    ask = ["mcp(workspace-mcp_neo4j/write-cypher)"]
    validate = "command(dev-standards validate)"
    assert permissions() == {"allow": [validate], "ask": ask}  # no user settings
    env.rules(allow=["command(ls)", validate], ask=["command(rm)"], deny=["x"])
    # `deny` is not passed, so the user's own list stays in force.
    assert permissions() == {
        "allow": ["command(ls)", validate],
        "ask": ["command(rm)", *ask],
    }
    (env.home / ".gemini/antigravity-cli/settings.json").write_text("{")
    done = subprocess.run([launch], capture_output=True, text=True)
    assert done.returncode != 0 and not done.stdout  # never start with rules missing
