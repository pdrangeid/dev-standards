"""Output hashes in the manifest, and hand edits that a changed source used to hide."""

import json
import shutil

import pytest
import yaml
from typer.testing import CliRunner

from dev_standards.main import app
from dev_standards.standards.library import default_root
from dev_standards.workspace.generate import load_target
from dev_standards.workspace.manifest import MANIFEST_NAME, digest, load_manifest
from dev_standards.workspace.render import diff_plan, plan_render

runner = CliRunner()
NEO4J = "docs/standards/neo4j.md"
NEO4J_SOURCE = "standards/canonical/detailed/neo4j.md"
BOTH = "edited by hand since the last generate, and its sources changed too: "


class Target:
    """A generated folder with its own copy of the standards library."""

    def __init__(self, root, library):
        self.root, self.library = root, library

    def generate(self, *args, ok=True):
        command = ["generate", str(self.root), "--standards-dir", str(self.library)]
        result = runner.invoke(app, [*command, *args])
        assert (result.exit_code == 0) is ok, result.output
        return " ".join(result.output.split())

    def drift(self):
        plan = plan_render(load_target(self.root), self.root, self.library)
        return {d.path: d for d in diff_plan(self.root, plan)}

    def append(self, rel, text="\nmine\n"):
        path = self.root / rel
        path.write_text(path.read_text() + text)

    def change_source(self, rel="canonical/detailed/neo4j.md"):
        path = self.library / rel
        path.write_text(path.read_text() + "\nOne more rule.\n")

    @property
    def manifest(self):
        return self.root / MANIFEST_NAME

    def outputs(self):
        return json.loads(self.manifest.read_text())["outputs"]


@pytest.fixture
def library(tmp_path):
    return shutil.copytree(default_root(), tmp_path / "library")


@pytest.fixture
def ws(tmp_path, make_yaml, library):
    root = tmp_path / "ws"
    root.mkdir()
    agents = {"enabled": ["claude", "agy", "copilot"]}
    shutil.copy(make_yaml(agents=agents), root / "workspace.yaml")
    target = Target(root, library)
    target.generate()
    return target


@pytest.fixture
def repo(tmp_path, library):
    root = tmp_path / "my-repo"
    root.mkdir()
    data = {
        "name": "my-repo",
        "description": "Does things.",
        "standards": {"modules": ["neo4j"]},
        "agents": {"enabled": ["claude"]},
    }
    (root / "repo-standards.yaml").write_text(yaml.safe_dump(data))
    target = Target(root, library)
    target.generate()
    return target


def test_a_workspace_manifest_records_whole_outputs(ws):
    data = json.loads(ws.manifest.read_text())
    outputs = data["outputs"]
    assert data["version"] == 2 and list(outputs) == sorted(outputs)
    standards = {f for f in data["files"] if f.startswith("docs/standards/")}
    assert NEO4J in standards
    assert set(outputs) == standards | {
        "AGENTS.md",
        "CLAUDE.md",
        ".mcp.json",
        ".env.example",
        ".session/_template.md",
        ".session/specs/adr/_template.md",
    }
    assert outputs[NEO4J] == digest((ws.root / NEO4J).read_text())


def test_a_repo_manifest_leaves_out_merged_files(repo):
    outputs = repo.outputs()
    assert "AGENTS.md" in outputs and NEO4J in outputs
    assert "CLAUDE.md" not in outputs and ".claude/settings.json" not in outputs


def test_a_second_generate_changes_nothing(ws):
    before = ws.manifest.read_bytes()
    assert "already up to date" in ws.generate()
    assert ws.manifest.read_bytes() == before
    assert ws.drift() == {}


def test_a_hand_edit_is_reported_when_its_source_changed_too(ws):
    ws.append(NEO4J)
    ws.change_source()
    drift = ws.drift()[NEO4J]
    assert (drift.kind, drift.hand_edited) == ("modified", True)
    assert drift.cause == BOTH + NEO4J_SOURCE
    assert BOTH + NEO4J_SOURCE in ws.generate("--check", ok=False)


def test_a_hand_edit_alone(ws):
    ws.append(NEO4J)
    drift = ws.drift()[NEO4J]
    assert drift.hand_edited is True
    assert drift.cause == (
        "sources unchanged, so the file was edited by hand; "
        f"generated from {NEO4J_SOURCE}"
    )


def test_a_changed_source_alone(ws):
    ws.change_source()
    drift = ws.drift()[NEO4J]
    assert drift.hand_edited is False
    assert drift.cause == f"changed since the last generate: {NEO4J_SOURCE}"


def test_a_missing_file_is_not_a_hand_edit(ws):
    (ws.root / NEO4J).unlink()
    drift = ws.drift()[NEO4J]
    assert (drift.kind, drift.hand_edited) == ("missing", False)


@pytest.mark.parametrize("name", ["ws", "repo"])
def test_agents_md_is_compared_by_its_generated_regions(name, request):
    target = request.getfixturevalue(name)
    before = target.outputs()["AGENTS.md"]
    target.append("AGENTS.md", "\nMy own notes.\n")
    assert target.drift() == {}
    target.change_source("canonical/bootstrap/repo-context.md")
    assert target.drift()["AGENTS.md"].hand_edited is False

    path = target.root / "AGENTS.md"
    end = "<!-- END GENERATED: standards -->"
    path.write_text(path.read_text().replace(end, f"sneaky\n{end}"))
    drift = target.drift()["AGENTS.md"]
    assert drift.hand_edited is True and drift.cause.startswith(BOTH)
    target.generate()
    assert "My own notes." in path.read_text() and "sneaky" not in path.read_text()
    assert target.outputs()["AGENTS.md"] != before and target.drift() == {}


def test_a_version_1_manifest_is_read_and_upgraded(ws):
    data = json.loads(ws.manifest.read_text())
    del data["outputs"]
    ws.manifest.write_text(json.dumps(data | {"version": 1}))
    ws.append(NEO4J)
    ws.change_source()
    assert load_manifest(ws.root).outputs == {}
    drift = ws.drift()[NEO4J]
    assert drift.hand_edited is None
    assert drift.cause == f"changed since the last generate: {NEO4J_SOURCE}"
    ws.generate()
    assert json.loads(ws.manifest.read_text())["version"] == 2 and NEO4J in ws.outputs()


def test_no_manifest_means_unknown(ws):
    ws.manifest.unlink()
    ws.append(NEO4J)
    drift = ws.drift()[NEO4J]
    assert drift.hand_edited is None and drift.cause.startswith("no manifest yet")
