"""``generate`` / ``generate --check``: isolation, drift causes, stale files."""

import json

import pytest
from typer.testing import CliRunner

from dev_standards.main import app
from dev_standards.workspace.generate import portability_problems
from dev_standards.workspace.manifest import MANIFEST_NAME

runner = CliRunner()
BOOT = {"modules": ["neo4j"], "layout": "bootstrap"}
CLAUDE = {"CLAUDE.md", ".claude/settings.json", ".claude/settings.local.json"}
AGY = {
    ".agents/plugins/workspace-mcp/plugin.json",
    ".agents/plugins/workspace-mcp/mcp_config.json",
    ".agents/agy/settings.json",
    ".agents/agy/launch.sh",
}
COPILOT = {"test-ws.code-workspace"}


class Ws:
    def __init__(self, root, make_yaml):
        self.root, self._make = root, make_yaml

    def yaml(self, *agents, **overrides):
        """Write workspace.yaml with these agents enabled."""
        overrides.setdefault("standards", BOOT)
        if agents:
            overrides["agents"] = {"enabled": list(agents)}
        text = self._make(**overrides).read_text()
        (self.root / "workspace.yaml").write_text(text)

    def run(self, *args, ok=True):
        result = runner.invoke(app, ["generate", str(self.root), *args])
        assert (result.exit_code == 0) is ok, result.output
        return " ".join(result.output.split())  # undo console wrapping

    def files(self):
        return {
            p.relative_to(self.root).as_posix()
            for p in self.root.rglob("*")
            if p.is_file() or p.is_symlink()
        }

    def snapshot(self):
        return {
            f: (
                (self.root / f).read_bytes(),
                (self.root / f).lstat().st_mtime_ns,
            )
            for f in self.files()
        }

    def path(self, rel):
        return self.root / rel


@pytest.fixture
def ws(tmp_path, make_yaml):
    root = tmp_path / "ws"
    root.mkdir()
    return Ws(root, make_yaml)


@pytest.mark.parametrize(
    ("flag", "present", "absent"),
    [
        ("copilot", COPILOT, CLAUDE | AGY | {"docs/standards/claude.md"}),
        ("claude,agy", CLAUDE | AGY, COPILOT),
        ("agy", AGY, CLAUDE | COPILOT),
    ],
)
def test_flavor_isolation(ws, flag, present, absent):
    ws.yaml()
    ws.run("--agents", flag)
    files = ws.files()
    assert present <= files and not absent & files
    assert "AGENTS.md" in files and "docs/standards/neo4j.md" in files
    ws.run("--agents", flag, "--check")


def test_default_is_claude_only_and_idempotent(ws):
    ws.yaml()
    ws.run()
    assert CLAUDE <= ws.files() and not (AGY | COPILOT) & ws.files()
    assert "already up to date" in ws.run()
    assert "no drift" in ws.run("--check")


def test_agy_files_on_disk(ws):
    ws.yaml("agy")
    ws.run()
    link = ws.path(".agents/plugins/workspace-mcp/mcp_config.json")
    assert link.is_symlink() and "neo4j" in json.loads(link.read_text())["mcpServers"]
    launcher = ws.path(".agents/agy/launch.sh")
    assert launcher.stat().st_mode & 0o111
    launcher.chmod(0o644)
    assert "launch.sh: modified" in ws.run("--check", ok=False)
    link.unlink()
    link.write_text("{}")  # a copy instead of the link is drift too
    assert "mcp_config.json: modified" in ws.run("--check", ok=False)
    ws.run()
    assert link.is_symlink() and "neo4j" in ws.path(".mcp.json").read_text()


def test_only_machine_specific_files_are_ignored(ws):
    ws.yaml("claude", "agy", "copilot")
    ws.run()
    assert ws.path(".gitignore").read_text().split() == [
        ".env",
        ".claude/settings.local.json",
        ".agents/plugins/workspace-mcp/",
        ".agents/agy/",
        "test-ws.code-workspace",
    ]


def test_check_never_writes(ws):
    ws.yaml("claude", "agy")
    ws.run()
    ws.path("CLAUDE.md").unlink()
    ws.path(".mcp.json").write_text("{}")
    ws.yaml("claude", "copilot")
    before = ws.snapshot()
    ws.run("--check", ok=False)
    assert ws.snapshot() == before


def test_check_attributes_each_kind_of_drift(ws, monkeypatch, tmp_path):
    ws.yaml("claude", "agy")
    ws.run()
    ws.path("CLAUDE.md").unlink()
    ws.path("docs/standards/neo4j.md").write_text("edited")
    out = ws.run("--check", ok=False)
    assert "CLAUDE.md: missing deleted since the last generate" in out
    assert "neo4j.md: modified sources unchanged, so the file was edited by hand" in out
    assert "standards/canonical/detailed/neo4j.md" in out

    ws.run()
    ws.yaml("claude", repos=[{"name": "repo-a"}])
    out = ws.run("--check", ok=False)
    assert "settings.local.json: modified changed since the last generate" in out
    assert "generate: workspace.yaml" in out
    assert "launch.sh: stale workspace.yaml no longer selects these agy files" in out


def test_a_changed_standard_is_named(ws, tmp_path):
    import shutil

    from dev_standards.workspace.fragments import resolve_fragments_dir

    source = resolve_fragments_dir().parent
    for name in ("claude", "standards"):
        shutil.copytree(source / name, tmp_path / "ds" / name)
    fragments = ("--fragments-dir", str(tmp_path / "ds/claude"))
    ws.yaml()
    ws.run(*fragments)
    std = tmp_path / "ds/standards/canonical/detailed/neo4j.md"
    std.write_text(std.read_text() + "\nOne more rule.\n")
    out = ws.run("--check", *fragments, ok=False)
    assert "docs/standards/neo4j.md: modified changed since the last generate" in out
    assert "CLAUDE.md" not in out


def test_disabled_agent_is_removed_but_user_content_stays(ws):
    ws.yaml("claude", "agy", "copilot")
    ws.run()
    settings = ws.path(".claude/settings.json")
    data = json.loads(settings.read_text())
    data["model"] = "opus"
    data["permissions"]["deny"].append("Bash(rm:*)")
    settings.write_text(json.dumps(data))
    ws.path("CLAUDE.md").write_text("@AGENTS.md\n\nmine\n")
    skill = ws.path(".agents/skills/x/SKILL.md")
    skill.parent.mkdir(parents=True)
    skill.write_text("mine")

    ws.yaml("copilot")
    assert "settings.json: stale" in ws.run("--check", ok=False)
    ws.run()
    assert not AGY & ws.files()
    assert not ws.path(".agents/agy").exists()
    assert skill.read_text() == "mine"
    assert not ws.path(".claude/settings.local.json").exists()
    assert json.loads(settings.read_text()) == {
        "permissions": {"deny": ["Bash(rm:*)"]},
        "model": "opus",
    }
    assert "mine" in ws.path("CLAUDE.md").read_text()
    ws.run("--check")


def test_renamed_workspace_drops_the_old_code_workspace(ws):
    ws.yaml("copilot")
    ws.run()
    source = ws.path("workspace.yaml")
    source.write_text(source.read_text().replace("name: test-ws", "name: renamed"))
    ws.run()
    assert ws.path("renamed.code-workspace").is_file()
    assert not ws.path("test-ws.code-workspace").exists()


def test_override_leaves_other_enabled_agents_alone(ws):
    ws.yaml("claude", "agy")
    ws.run()
    ws.run("--agents", "agy")
    assert CLAUDE | {"docs/standards/claude.md"} <= ws.files()
    ws.run("--agents", "agy", "--check")
    ws.run()
    ws.run("--check")
    ws.yaml("agy")  # still known to the manifest after the override
    ws.run()
    assert not CLAUDE & ws.files()


def test_manifest_has_no_machine_paths_and_cannot_delete_other_files(ws, tmp_path):
    ws.yaml("claude", "agy", "copilot")
    ws.run()
    path = ws.path(MANIFEST_NAME)
    assert str(tmp_path) not in path.read_text()
    data = json.loads(path.read_text())
    ws.path("src.py").write_text("mine")
    data["files"]["src.py"] = ["workspace.yaml"]
    path.write_text(json.dumps(data))
    ws.run()
    assert ws.path("src.py").read_text() == "mine"
    data["files"]["../escape.code-workspace"] = []
    path.write_text(json.dumps(data))
    assert "outside the workspace" in ws.run(ok=False)


def test_a_symlinked_output_is_replaced_not_written_through(ws):
    ws.yaml()
    ws.path("other.md").write_text("precious")
    ws.path("CLAUDE.md").symlink_to("other.md")
    ws.run()
    assert ws.path("other.md").read_text() == "precious"
    assert ws.path("CLAUDE.md").read_text() == "@AGENTS.md\n"


def test_capability_gaps_are_shown_but_do_not_fail(ws):
    ws.yaml("copilot", capabilities={"permission_enforcement": {"required": True}})
    assert "copilot: permission_enforcement is unsupported" in ws.run()
    assert "permission_enforcement is unsupported" in ws.run("--check")


def test_full_layout_over_the_limit_fails_only_with_agy(ws):
    ws.yaml("claude", standards={"modules": ["neo4j"]})
    ws.run()
    ws.yaml("claude", "agy", standards={"modules": ["neo4j"]})
    assert "agy would cut it off" in ws.run(ok=False)


def test_unknown_agent_flag(ws):
    ws.yaml()
    assert "claude, agy, copilot" in ws.run("--agents", "cursor", ok=False)
    ws.run("--agents", "", ok=False)


def test_portability():
    def problems(entry, **top):
        return portability_problems(json.dumps({"mcpServers": {"s": entry}, **top}))

    assert problems({"command": "uvx", "args": ["x"], "env": {"A": "b"}}) == []
    assert problems({"command": "uvx"}, inputs=[]) == ["top-level key 'inputs'"]
    assert problems({"command": "uvx", "envFile": ".env"}) == ["s: key 'envFile'"]
    assert problems({"command": "x", "env": {"A": "${B:-c}"}})
    assert problems({"type": "http", "url": "u"})


def test_non_portable_env_fails_generate_and_check(ws):
    server = {"name": "n", "package": "p", "version": "1.0", "env": {"A": "${HOME}"}}
    ws.yaml(mcp={"servers": [server]})
    assert "not portable" in ws.run(ok=False)
    assert "not portable" in ws.run("--check", ok=False)
    assert not ws.path("AGENTS.md").exists()
