"""``standards.layout: bootstrap``: compact AGENTS.md, copied details, size gate."""

import pytest
from typer.testing import CliRunner

from dev_standards.main import app
from dev_standards.standards.render import FAIL_BYTES, WARN_BYTES

runner = CliRunner()
BOOT = {"modules": ["neo4j"], "layout": "bootstrap"}


@pytest.fixture
def ws(tmp_path, make_yaml):
    """Workspace folder plus helpers to write its yaml and run a command on it."""
    root = tmp_path / "ws"
    root.mkdir()

    class Ws:
        path = root
        agents = root / "AGENTS.md"

        def yaml(self, **standards):
            source = make_yaml(standards=standards)
            (root / "workspace.yaml").write_text(source.read_text())

        def run(self, command):
            return runner.invoke(app, ["workspace", command, str(root)])

    return Ws()


def test_bootstrap_render_is_compact_idempotent_and_drift_free(ws):
    ws.yaml(**BOOT)
    assert ws.run("render").exit_code == 0
    text = ws.agents.read_text()
    assert len(text.encode()) < WARN_BYTES
    assert "BEGIN GENERATED: workspace-rules" not in text
    assert "## Repos" in text and "### Working across repos" in text
    assert "Database: `lifeos-kg`" in text
    assert "### Review Log" not in text
    assert (ws.path / "docs/standards/neo4j.md").is_file()
    assert "## Next Steps" in (ws.path / "docs/STATUS.md").read_text()
    assert (ws.path / "CLAUDE.md").read_text() == "@AGENTS.md\n"
    assert "already up to date" in ws.run("render").output
    assert ws.run("check").exit_code == 0


def test_switching_layouts_keeps_notes_and_cleans_up(ws):
    ws.yaml(modules=["neo4j"])
    ws.run("render")
    ws.agents.write_text(ws.agents.read_text() + "\nmy note\n")
    ws.yaml(**BOOT)
    ws.run("render")
    text = ws.agents.read_text()
    assert "my note" in text and "workspace-rules" not in text
    status = ws.path / "docs/STATUS.md"
    status.write_text("mine")
    ws.run("render")
    assert status.read_text() == "mine"

    ws.yaml(modules=["neo4j"])
    ws.run("render")
    text = ws.agents.read_text()
    assert "my note" in text and "BEGIN GENERATED: workspace-rules" in text
    assert list((ws.path / "docs/standards").glob("*.md")) == []
    assert status.read_text() == "mine"


def test_dropped_module_is_stale_but_hand_written_files_are_not(ws):
    ws.yaml(**BOOT)
    ws.run("render")
    mine = ws.path / "docs/standards/mine.md"
    mine.write_text("# Mine\n")
    ws.yaml(modules=[], layout="bootstrap")
    result = ws.run("check")
    assert result.exit_code == 1
    assert "docs/standards/neo4j.md: stale" in result.output
    ws.run("render")
    assert not (ws.path / "docs/standards/neo4j.md").exists()
    assert mine.read_text() == "# Mine\n"
    assert ws.run("check").exit_code == 0


def test_edited_detail_is_drift(ws):
    ws.yaml(**BOOT)
    ws.run("render")
    (ws.path / "docs/standards/neo4j.md").write_text("changed")
    assert "neo4j.md: modified" in ws.run("check").output


def test_size_gate_enforced_only_for_bootstrap(ws):
    ws.yaml(**BOOT)
    ws.run("render")
    ws.agents.write_text(ws.agents.read_text() + "x" * FAIL_BYTES)
    for command in ("check", "render"):
        result = ws.run(command)
        assert result.exit_code == 1 and "limit 24,000" in result.output

    ws.yaml(modules=["neo4j"])  # full layout: warned, not failed
    assert ws.run("render").exit_code == 0
    result = ws.run("check")
    assert result.exit_code == 0 and "limit 24,000" in result.output


def test_unknown_module_is_a_clear_error(ws):
    ws.yaml(modules=["nope"], layout="bootstrap")
    result = ws.run("render")
    assert result.exit_code == 1 and "module 'nope'" in result.output


def test_unknown_layout_is_rejected(ws):
    ws.yaml(modules=[], layout="tiny")
    assert ws.run("render").exit_code == 1
