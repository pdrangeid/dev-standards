"""Adapter registry, capability gaps and each runtime's files."""

import json
import os
import subprocess

import pytest
from pydantic import ValidationError

from dev_standards.adapters import ADAPTERS, capability_gaps
from dev_standards.adapters.base import AdapterError
from dev_standards.adapters.models import (
    AdapterSpec,
    CapabilityName,
    CapabilitySupport,
    Link,
)
from dev_standards.workspace.models import WorkspaceError, load_workspace

WRITES = {"database": "neo4j", "read_only": False, "allow_writes": True}


@pytest.fixture
def plan(make_yaml, tmp_path):
    def _plan(agent, **overrides):
        ws = load_workspace(make_yaml(**overrides))
        return ADAPTERS[agent].render(ws, tmp_path)

    return _plan


@pytest.mark.parametrize("name", ["claude", "agy", "copilot"])
def test_every_adapter_declares_a_pinned_complete_spec(name):
    spec = ADAPTERS[name].spec
    assert spec.name == name and spec.tested_version
    assert set(spec.capabilities) == set(CapabilityName)


def test_spec_rejects_missing_or_unexplained_capabilities():
    native = {c: CapabilitySupport.NATIVE for c in CapabilityName}
    base = {"name": "claude", "tested_version": "1", "evidence": "run"}
    AdapterSpec(**base, capabilities=native)
    with pytest.raises(ValidationError, match="does not declare"):
        AdapterSpec(**base, capabilities={CapabilityName.mcp: "native"})
    with pytest.raises(ValidationError, match="needs a note"):
        AdapterSpec(**base, capabilities=native | {CapabilityName.mcp: "unsupported"})


def test_gaps_cover_only_required_capabilities_of_enabled_agents():
    required = {
        CapabilityName.permission_enforcement: True,
        CapabilityName.session_protocol: False,
    }
    gaps = capability_gaps(required, ["claude", "agy", "copilot"])
    assert [(g.agent, g.support.value) for g in gaps] == [
        ("agy", "emulated"),
        ("copilot", "unsupported"),
    ]
    assert all(g.note for g in gaps)


@pytest.mark.parametrize(
    "agents",
    [
        {"enabled": ["cursor"]},
        {"enabled": []},
        {"enabled": ["agy", "agy"]},
        {"agy": {"mcp_write_policy": "allow"}},
        {"copilot": {"nope": True}},
    ],
)
def test_manifest_rejects_bad_agents(make_yaml, agents):
    with pytest.raises(WorkspaceError, match="agents"):
        load_workspace(make_yaml(agents=agents))


def test_manifest_defaults_and_capabilities(make_yaml):
    ws = load_workspace(make_yaml())
    assert ws.agents.enabled == ["claude"] and ws.capabilities == {}
    ws = load_workspace(make_yaml(capabilities={"mcp": {"required": True}}))
    assert ws.capabilities[CapabilityName.mcp].required
    with pytest.raises(WorkspaceError, match="capabilities"):
        load_workspace(make_yaml(capabilities={"telepathy": {"required": True}}))


@pytest.mark.parametrize(
    ("overrides", "expected"),
    [
        (
            {},
            {"deny": ["mcp(workspace-mcp_neo4j/write-cypher)"]},
        ),  # writes off: always denied
        ({"graph": WRITES}, {"ask": ["mcp(workspace-mcp_neo4j/write-cypher)"]}),
        (
            {"graph": WRITES, "agents": {"agy": {"mcp_write_policy": "deny"}}},
            {"deny": ["mcp(workspace-mcp_neo4j/write-cypher)"]},
        ),
        ({"mcp": {"servers": []}}, {}),
    ],
)
def test_agy_write_policy(plan, overrides, expected):
    settings = json.loads(plan("agy", **overrides)[".agents/agy/settings.json"])
    allow = {"allow": ["command(dev-standards validate)"]}  # the startup check
    assert settings["permissions"] == allow | expected


def test_agy_plugin_links_to_the_shared_mcp_file(plan):
    files = plan("agy")
    folder = ".agents/plugins/workspace-mcp"
    assert json.loads(files[f"{folder}/plugin.json"]) == {
        "name": "workspace-mcp",
        "version": "1.0.0",
    }
    assert files[f"{folder}/mcp_config.json"] == Link("../../../.mcp.json")


def test_agy_launcher_runs_with_repos_settings_and_arguments(
    plan, tmp_path, repos_root
):
    root = tmp_path / "a workspace"
    script = root / ".agents/agy/launch.sh"
    script.parent.mkdir(parents=True)
    files = plan("agy")
    script.write_text(files[".agents/agy/launch.sh"])
    script.with_name("settings.json").write_text(files[".agents/agy/settings.json"])
    fake = tmp_path / "bin/agy"
    fake.parent.mkdir()
    fake.write_text('#!/bin/sh\nprintf "%s\\n" "$PWD" "$@"\n')
    fake.chmod(0o755)
    out = subprocess.run(
        ["bash", str(script), "-p", "two words"],
        env={
            "PATH": f"{fake.parent}:{os.environ['PATH']}",
            "HOME": str(tmp_path),
        },
        cwd="/",
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    assert out == [
        str(root),
        "--add-dir",
        str(repos_root / "repo-a"),
        "--add-dir",
        str(repos_root / "repo-b"),
        "--settings",
        json.dumps(json.loads(files[".agents/agy/settings.json"])),
        "-p",
        "two words",
    ]


def test_copilot_workspace_file_matches_the_repos(plan, repos_root, tmp_path):
    (tmp_path / "test-ws.code-workspace").write_text(
        json.dumps({"folders": [{"path": "old"}], "settings": {"a": 1}})
    )
    files = plan("copilot")
    assert list(files) == ["test-ws.code-workspace"]
    assert json.loads(files["test-ws.code-workspace"]) == {
        "folders": [
            {"name": "test-ws", "path": "."},
            {"name": "repo-a", "path": str(repos_root / "repo-a")},
            {"name": "repo-b", "path": str(repos_root / "repo-b")},
        ],
        "settings": {"a": 1},
    }


def test_copilot_shims_are_optional_and_keep_the_users_servers(plan, tmp_path):
    (tmp_path / ".vscode").mkdir()
    (tmp_path / ".vscode/mcp.json").write_text('{"servers": {"mine": {"url": "x"}}}')
    files = plan(
        "copilot",
        agents={
            "copilot": {
                "emit_code_workspace": False,
                "emit_vscode_mcp_shim": True,
                "emit_instructions_pointer": True,
            }
        },
    )
    assert set(files) == {".vscode/mcp.json", ".github/copilot-instructions.md"}
    servers = json.loads(files[".vscode/mcp.json"])["servers"]
    assert servers["mine"] == {"url": "x"}
    assert servers["neo4j"]["type"] == "stdio"
    assert servers["neo4j"]["command"] == "uvx"


def test_hand_written_copilot_instructions_are_never_overwritten(plan, tmp_path):
    (tmp_path / ".github").mkdir()
    (tmp_path / ".github/copilot-instructions.md").write_text("mine")
    with pytest.raises(AdapterError, match="was not generated"):
        plan("copilot", agents={"copilot": {"emit_instructions_pointer": True}})
