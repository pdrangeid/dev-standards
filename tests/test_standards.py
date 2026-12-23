"""Canonical standards: schema, library lint, bootstrap rendering, size budget."""

import shutil
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError
from typer.testing import CliRunner

from dev_standards.main import app
from dev_standards.standards.library import (
    default_root,
    lint_library,
    load_library,
    load_standard,
)
from dev_standards.standards.models import StandardMeta, StandardsError
from dev_standards.standards.render import (
    FAIL_BYTES,
    GENERATED_MARK,
    WARN_BYTES,
    render_bootstrap,
    select_standards,
    size_status,
)

ROOT = default_root()
runner = CliRunner()

DETAILED = {
    "id": "std-x",
    "title": "X",
    "classification": "recommended",
    "applies_to": ["code"],
    "load_mode": "on-demand",
    "summary": "About X.",
    "order": 10,
    "read_when": "Doing X",
}
BOOTSTRAP = {
    **{k: v for k, v in DETAILED.items() if k != "read_when"},
    "classification": "mandatory",
    "load_mode": "bootstrap",
    "section": "principles",
}


# --- schema ----------------------------------------------------------------------


@pytest.mark.parametrize("tier", ["mandatory", "recommended", "optional"])
def test_valid_detailed(tier):
    meta = StandardMeta.model_validate({**DETAILED, "classification": tier})
    assert meta.classification == tier


def test_agent_specific_tier_and_label():
    meta = StandardMeta.model_validate({**DETAILED, "classification": "agent-specific"})
    assert meta.classification.label == "Agent-specific"


def test_valid_bootstrap():
    assert StandardMeta.model_validate(BOOTSTRAP).section == "principles"


@pytest.mark.parametrize(
    ("base", "change"),
    [
        (DETAILED, {"classification": "required"}),
        (DETAILED, {"load_mode": "lazy"}),
        (DETAILED, {"id": "X"}),
        (DETAILED, {"applies_to": []}),
        (DETAILED, {"unknown": 1}),
        (DETAILED, {"read_when": None}),
        (DETAILED, {"read_when": "a | b"}),
        (DETAILED, {"summary": "two\nlines"}),
        (DETAILED, {"section": "principles"}),
        (DETAILED, {"base": "python", "module": "neo4j"}),
        (DETAILED, {"sources": ["no-heading.md"]}),
        (BOOTSTRAP, {"section": None}),
        (BOOTSTRAP, {"read_when": "Doing X"}),
        (BOOTSTRAP, {"classification": "optional"}),
    ],
)
def test_invalid_metadata(base, change):
    with pytest.raises(ValidationError):
        StandardMeta.model_validate({**base, **change})


# --- library lint ------------------------------------------------------------------


def test_committed_library_is_valid():
    assert lint_library(ROOT) == []


@pytest.fixture
def repo(tmp_path):
    """A scratch copy of standards/ and the legacy claude/ fragments."""
    for name in ("standards", "claude"):
        shutil.copytree(ROOT.parent / name, tmp_path / name)
    return tmp_path


def _append(path: Path, text: str) -> None:
    path.write_text(path.read_text() + text)


@pytest.mark.parametrize("name", ["Claude Code", "agy", "Copilot", "CLAUDE.md"])
def test_agent_names_are_rejected_in_canonical_text(repo, name):
    _append(repo / "standards/canonical/detailed/neo4j.md", f"\nAsk {name}.\n")
    assert any("names an agent runtime" in p for p in lint_library(repo / "standards"))


def test_unknown_tier_marker_is_rejected(repo):
    _append(repo / "standards/canonical/detailed/neo4j.md", "\n- Rule _(maybe)_\n")
    assert any("unknown tier marker" in p for p in lint_library(repo / "standards"))


def test_file_in_wrong_folder(repo):
    std = repo / "standards"
    (std / "canonical/detailed/llm.md").rename(std / "canonical/bootstrap/llm.md")
    (std / "agent-specific/claude.md").rename(std / "canonical/detailed/claude.md")
    problems = "\n".join(lint_library(std))
    assert "needs load_mode bootstrap" in problems
    assert "go in agent-specific/" in problems


def test_duplicate_id(repo):
    detailed = repo / "standards/canonical/detailed"
    shutil.copy(detailed / "llm.md", detailed / "llm2.md")
    assert any("duplicate id" in p for p in lint_library(repo / "standards"))


def test_new_legacy_section_must_be_ported_and_locked(repo):
    fragment = repo / "claude/base-src/common.md"
    _append(fragment, "\n## Brand New Rule\n\n- x\n")
    problems = "\n".join(lint_library(repo / "standards"))
    assert "common.md#Brand New Rule: no canonical standard covers it" in problems
    assert "common.md: changed since it was ported" in problems

    args = ["standards", "lock", "--standards-dir", str(repo / "standards")]
    assert runner.invoke(app, args).exit_code == 0
    problems = "\n".join(lint_library(repo / "standards"))
    assert "changed since" not in problems and "Brand New Rule" in problems


def test_dead_source_is_reported(repo):
    path = repo / "standards/canonical/detailed/llm.md"
    path.write_text(path.read_text().replace("#Chunking Discipline", "#Gone", 1))
    assert any("does not exist" in p for p in lint_library(repo / "standards"))


@pytest.mark.parametrize(
    "text", ["# no frontmatter\n", "---\nid: [\n---\nx\n", "---\nid: std-x\n---\nx\n"]
)
def test_unloadable_standard(tmp_path, text):
    path = tmp_path / "x.md"
    path.write_text(text)
    with pytest.raises(StandardsError, match="x.md"):
        load_standard(path)


def test_lint_command_exit_codes(repo):
    args = ["standards", "lint", "--standards-dir", str(repo / "standards")]
    assert runner.invoke(app, args).exit_code == 0
    _append(repo / "standards/canonical/detailed/neo4j.md", "\nAsk Claude.\n")
    assert runner.invoke(app, args).exit_code == 1


# --- bootstrap rendering -------------------------------------------------------------

SECTIONS = [
    "## 1. Environment validation",
    "## 2. Load context first",
    "## 3. Mandatory principles",
    "## 4. Detailed standards",
    "## 5. Session protocol",
]


def _render(base="python", modules=("neo4j",), **kw):
    chosen = select_standards(ROOT, scope="workspace", base=base, modules=list(modules))
    return render_bootstrap(ROOT, chosen, **kw)


def test_bootstrap_has_the_five_sections_in_order():
    body, _ = _render()
    positions = [body.index(s) for s in SECTIONS]
    assert positions == sorted(positions)
    assert body.rstrip().endswith("End of bootstrap standards.")
    assert "\n\n\n" not in body


def test_every_pointer_resolves_and_every_file_is_pointed_at():
    body, files = _render()
    assert "docs/standards/neo4j.md" in files
    for rel in files:
        assert f"(`{rel}`)" in body or f"]({rel})" in body
    assert body.count("](docs/standards/") == len(files)


def test_selection_by_base_and_module():
    body, files = _render()
    assert "docs/standards/python-cli.md" in files
    assert "docs/standards/ops-shell.md" not in files
    assert "docs/standards/infra-ops.md" not in files
    assert "Graph write policy" in body and "Live host safety" not in body

    body, files = _render("ops", ["infra-ops"])
    assert "docs/standards/ops-shell.md" in files
    assert "docs/standards/python-cli.md" not in files
    assert "Live host safety" in body and "Graph write policy" not in body


def test_graph_access_only_when_given():
    assert "### Graph access" not in _render()[0]
    assert "### Graph access\n\nDatabase: x." in _render(graph_access="Database: x.")[0]


def test_every_combination_fits_the_design_target():
    modules = sorted({s.meta.module for s in load_library(ROOT) if s.meta.module})
    for base in ("python", "ops"):
        body, _ = _render(base, modules, graph_access="x" * 400)
        assert len(body.encode()) < 16_000


def test_unknown_base_or_module():
    with pytest.raises(StandardsError, match="base 'nope'"):
        _render("nope")
    with pytest.raises(StandardsError, match="module 'nope'"):
        _render(modules=["nope"])


def test_rendered_file_header():
    text = _render()[1]["docs/standards/python-tooling.md"]
    assert text.startswith(GENERATED_MARK)
    assert "Tier: **Mandatory**, except where" in text
    assert "read_when" not in text  # frontmatter is not copied


# --- size budget ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("size", "status"),
    [
        (WARN_BYTES, "ok"),
        (WARN_BYTES + 1, "warn"),
        (FAIL_BYTES - 1, "warn"),
        (FAIL_BYTES, "fail"),
    ],
)
def test_size_thresholds(size, status):
    assert size_status("x" * size) == (size, status)


def test_size_counts_bytes_not_characters():
    assert size_status("é" * 12_000)[1] == "fail"


def test_size_command(tmp_path):
    ok, warn, fail = (tmp_path / n for n in ("ok.md", "warn.md", "fail.md"))
    ok.write_text("x")
    warn.write_text("x" * 20_000)
    fail.write_text("x" * 24_000)
    result = runner.invoke(app, ["standards", "size", str(ok), str(warn)])
    assert result.exit_code == 0 and "⚠️" in result.output
    assert runner.invoke(app, ["standards", "size", str(fail)]).exit_code == 1
    assert runner.invoke(app, ["standards", "size", str(tmp_path)]).exit_code == 1


def test_lock_file_is_plain_yaml():
    lock = yaml.safe_load((ROOT / "legacy.lock.yaml").read_text())
    assert "claude/base-src/common.md" in lock
