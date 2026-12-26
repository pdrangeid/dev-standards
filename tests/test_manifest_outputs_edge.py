"""Cases of the output hashes that are easy to miss."""

import json
import shutil

import pytest

from dev_standards.standards.library import default_root
from dev_standards.workspace.generate import load_target
from dev_standards.workspace.manifest import MANIFEST_NAME, digest, load_manifest
from dev_standards.workspace.models import WorkspaceError
from dev_standards.workspace.render import apply_plan, diff_plan, plan_render

NEO4J = "docs/standards/neo4j.md"


@pytest.fixture
def ws(tmp_path, make_yaml):
    root = tmp_path / "ws"
    root.mkdir()

    def write(agents=("claude", "agy"), **overrides):
        made = make_yaml(agents={"enabled": list(agents)}, **overrides)
        shutil.copy(made, root / "workspace.yaml")
        return root

    write.root = root
    write()
    apply_plan(root, plan(root))
    return write


def plan(root, agents=None):
    return plan_render(load_target(root), root, default_root(), agents)


def drift(root):
    return {d.path: d for d in diff_plan(root, plan(root))}


def edit(path):
    path.write_text(path.read_text() + "\nmine\n")


def test_an_edited_file_that_would_be_deleted_is_reported(ws):
    edit(ws.root / NEO4J)
    ws(standards={"modules": []})
    found = drift(ws.root)[NEO4J]
    assert (found.kind, found.hand_edited) == ("stale", True)
    assert found.cause == (
        "workspace.yaml no longer selects these standards; "
        "edited by hand since the last generate"
    )


def test_an_unedited_stale_file_keeps_its_cause(ws):
    ws(standards={"modules": []})
    found = drift(ws.root)[NEO4J]
    assert (found.kind, found.hand_edited) == ("stale", False)
    assert found.cause == "workspace.yaml no longer selects these standards"


def test_hashes_of_agents_left_out_of_a_run_are_kept(ws):
    before = load_manifest(ws.root).outputs
    apply_plan(ws.root, plan(ws.root, ["agy"]))
    after = load_manifest(ws.root).outputs
    assert after["CLAUDE.md"] == before["CLAUDE.md"]
    edit(ws.root / "CLAUDE.md")
    assert drift(ws.root)["CLAUDE.md"].hand_edited is True


def test_an_edit_to_a_kept_file_is_not_adopted_as_the_baseline(ws):
    edit(ws.root / "CLAUDE.md")
    apply_plan(ws.root, plan(ws.root, ["agy"]))
    assert drift(ws.root)["CLAUDE.md"].hand_edited is True


def test_a_removed_region_is_a_hand_edit(ws):
    path = ws.root / "AGENTS.md"
    text = path.read_text()
    start = text.index("<!-- BEGIN GENERATED: repo-map -->")
    end = "<!-- END GENERATED: repo-map -->"
    path.write_text(text[:start] + text[text.index(end) + len(end) :])
    assert drift(ws.root)["AGENTS.md"].hand_edited is True


def test_a_new_dev_standards_version_is_not_called_a_hand_edit(ws):
    """The file is what the last generate wrote, but the code now renders another."""
    path, manifest = ws.root / NEO4J, ws.root / MANIFEST_NAME
    path.write_text("as an older version rendered it\n")
    data = json.loads(manifest.read_text())
    data["outputs"][NEO4J] = digest(path.read_text())
    manifest.write_text(json.dumps(data))
    found = drift(ws.root)[NEO4J]
    assert found.hand_edited is False
    assert found.cause.startswith("sources unchanged and no hand edit, so dev-")


def test_a_merged_file_is_unknown(ws):
    (ws.root / ".claude/settings.json").write_text("{}")
    assert drift(ws.root)[".claude/settings.json"].hand_edited is None


@pytest.mark.parametrize(
    "change", [{"version": 3}, {"outputs": {"../x.md": "0"}}, {"outputs": {"/x": "0"}}]
)
def test_a_bad_manifest_is_refused(ws, change):
    manifest = ws.root / MANIFEST_NAME
    manifest.write_text(json.dumps(json.loads(manifest.read_text()) | change))
    with pytest.raises(WorkspaceError):
        load_manifest(ws.root)
