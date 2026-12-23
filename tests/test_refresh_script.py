"""refresh-dev-standards.sh (legacy layout): refresh plus the .session/ scaffold sync.

Runs the real script against a temp project, fetching stand-in fragments through a
file:// DEV_STANDARDS_RAW. The real ones are frozen at the legacy-claude-v1 tag.
"""

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
SCRIPT = ROOT / "scripts" / "refresh-dev-standards.sh"
CLAUDE = Path(tempfile.mkdtemp(prefix="legacy-fragments-"))
FRAGMENTS = {
    "base.md": "# Claude Standards: Base Python Conventions\n",
    "base-ops.md": "# Claude Standards: Base Ops Conventions\n",
    "modules/infra-ops.md": "# Claude Module: Infrastructure Operations\n",
    "session-template.md": "---\n---\n```yaml session-ledger\n```\n",
    "adr-template.md": "# ADR-NNNN\n",
    "adr-index-template.md": "# Index\n",
}
PROJECT_SPECIFIC = "## Project-Specific\n\nKeep me byte-for-byte.\n"
HEADER = "<!-- AUTO-GENERATED: base + modules[] -->\n"

pytestmark = pytest.mark.skipif(
    not (shutil.which("bash") and shutil.which("curl")), reason="needs bash + curl"
)


@pytest.fixture(scope="module", autouse=True)
def legacy_fragments():
    for rel, text in FRAGMENTS.items():
        (CLAUDE / rel).parent.mkdir(parents=True, exist_ok=True)
        (CLAUDE / rel).write_text(text)
    yield
    shutil.rmtree(CLAUDE)


def run(project: Path, *args: str, raw: str | None = None):
    env = {**os.environ, "DEV_STANDARDS_RAW": raw or CLAUDE.as_uri()}
    return subprocess.run(
        ["bash", str(SCRIPT), *args],
        cwd=project,
        env=env,
        capture_output=True,
        text=True,
    )


@pytest.fixture
def project(tmp_path: Path) -> Path:
    (tmp_path / "AGENTS.md").write_text(HEADER + "old standards\n\n" + PROJECT_SPECIFIC)
    return tmp_path


def snapshot(root: Path) -> dict[str, bytes]:
    return {
        p.relative_to(root).as_posix(): p.read_bytes()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


def test_refresh_creates_full_session_scaffold(project):
    result = run(project)
    assert result.returncode == 0, result.stdout + result.stderr
    session = project / ".session"
    assert (session / "_template.md").read_text() == (
        CLAUDE / "session-template.md"
    ).read_text()
    assert (session / "specs/adr/_template.md").read_text() == (
        CLAUDE / "adr-template.md"
    ).read_text()
    assert (session / "specs/adr/index.md").read_text() == (
        CLAUDE / "adr-index-template.md"
    ).read_text()
    assert (session / "archive/.gitkeep").is_file()
    agents = (project / "AGENTS.md").read_text()
    assert agents.endswith(PROJECT_SPECIFIC)
    assert (CLAUDE / "base.md").read_text() in agents


def test_refresh_replaces_templates_but_keeps_project_data(project):
    session = project / ".session"
    (session / "specs/adr").mkdir(parents=True)
    (session / "_template.md").write_text("# Session: [Topic]\nStatus: draft\n")
    (session / "specs/adr/index.md").write_text("| 0001 | mine | accepted |\n")
    (session / "specs/adr/0001-mine.md").write_text("my adr\n")
    (session / "2026-01-01-old.md").write_text("Status: complete\n")

    result = run(project)
    assert result.returncode == 0, result.stdout
    assert "Updated ./.session/_template.md" in result.stdout
    assert "```yaml session-ledger" in (session / "_template.md").read_text()
    assert (
        session / "specs/adr/index.md"
    ).read_text() == "| 0001 | mine | accepted |\n"
    assert (session / "specs/adr/0001-mine.md").read_text() == "my adr\n"
    assert (session / "2026-01-01-old.md").read_text() == "Status: complete\n"


def test_second_refresh_is_a_no_op(project):
    run(project)
    before = snapshot(project)
    result = run(project)
    assert result.returncode == 0
    assert snapshot(project) == before
    assert "[DRY-RUN]" not in result.stdout
    assert "unchanged" in result.stdout and "Created" not in result.stdout


def test_dry_run_writes_nothing(project):
    before = snapshot(project)
    result = run(project, "--dry-run")
    assert result.returncode == 0, result.stdout
    assert "[DRY-RUN] Would create: ./.session/_template.md" in result.stdout
    assert snapshot(project) == before


def test_failed_fetch_writes_nothing(project, tmp_path_factory):
    partial = tmp_path_factory.mktemp("claude")
    shutil.copy(CLAUDE / "base.md", partial / "base.md")  # templates missing
    before = snapshot(project)
    result = run(project, raw=partial.as_uri())
    assert result.returncode == 1
    assert "Failed to fetch session-template.md" in result.stdout
    assert snapshot(project) == before


def test_legacy_migration_also_syncs_scaffold(tmp_path):
    (tmp_path / "claude.md").write_text(HEADER + "old\n\n" + PROJECT_SPECIFIC)
    result = run(tmp_path)
    assert result.returncode == 0, result.stdout
    assert not (tmp_path / "claude.md").exists()
    assert (tmp_path / "AGENTS.md").read_text().endswith(PROJECT_SPECIFIC)
    assert (tmp_path / ".session/_template.md").is_file()
    assert (tmp_path / ".session/specs/adr/index.md").is_file()


def test_project_specific_trailing_blank_lines_survive(tmp_path):
    tail = PROJECT_SPECIFIC + "\n\n"
    (tmp_path / "AGENTS.md").write_text(HEADER + "old\n\n" + tail)
    assert run(tmp_path).returncode == 0
    assert (tmp_path / "AGENTS.md").read_text().endswith("\n---\n\n" + tail)


def test_migration_repoints_symlinks_at_claude_md(tmp_path):
    (tmp_path / "claude.md").write_text(HEADER + "old\n\n" + PROJECT_SPECIFIC)
    (tmp_path / "GEMINI.md").symlink_to("claude.md")
    (tmp_path / "OTHER.md").symlink_to("README.md")  # unrelated: left alone

    dry = run(tmp_path, "--dry-run")
    assert "[DRY-RUN] Would repoint: ./GEMINI.md -> AGENTS.md" in dry.stdout
    assert os.readlink(tmp_path / "GEMINI.md") == "claude.md"

    assert run(tmp_path).returncode == 0
    assert os.readlink(tmp_path / "GEMINI.md") == "AGENTS.md"
    assert (tmp_path / "GEMINI.md").read_text().endswith(PROJECT_SPECIFIC)
    assert os.readlink(tmp_path / "OTHER.md") == "README.md"


def test_refresh_repairs_symlink_left_dangling_by_earlier_migration(project):
    (project / "GEMINI.md").symlink_to("claude.md")
    result = run(project)
    assert result.returncode == 0
    assert "Repointed ./GEMINI.md -> AGENTS.md" in result.stdout
    assert os.readlink(project / "GEMINI.md") == "AGENTS.md"


def test_refresh_leaves_symlink_alone_while_claude_md_exists(project):
    (project / "claude.md").write_text("still here, not legacy-generated\n")
    (project / "GEMINI.md").symlink_to("claude.md")
    for args in ((), ("--dry-run",)):
        result = run(project, *args)
        assert result.returncode == 0, result.stdout
        assert "epoint" not in result.stdout
    assert os.readlink(project / "GEMINI.md") == "claude.md"


LEGACY_HEADER = (
    HEADER + "<!-- Do not edit above ## Project-Specific — run refresh-claude.sh -->\n"
)


def test_migration_refuses_to_overwrite_diverged_agents_md(tmp_path):
    (tmp_path / "claude.md").write_text(LEGACY_HEADER + "old\n\n" + PROJECT_SPECIFIC)
    edited = PROJECT_SPECIFIC + "Edited only in AGENTS.md.\n"
    (tmp_path / "AGENTS.md").write_text(HEADER + "newer\n\n" + edited)
    before = snapshot(tmp_path)

    result = run(tmp_path)
    assert result.returncode == 1
    assert "sections differ" in result.stdout
    assert snapshot(tmp_path) == before


def test_migration_replaces_agents_md_with_matching_project_specific(tmp_path):
    (tmp_path / "claude.md").write_text(LEGACY_HEADER + "old\n\n" + PROJECT_SPECIFIC)
    (tmp_path / "AGENTS.md").write_text(HEADER + "stale\n\n" + PROJECT_SPECIFIC)

    result = run(tmp_path)
    assert result.returncode == 0, result.stdout
    assert "safe to replace" in result.stdout
    assert not (tmp_path / "claude.md").exists()
    assert (tmp_path / "AGENTS.md").read_text().endswith(PROJECT_SPECIFIC)


def test_ops_base_header_fetches_ops_base_and_keeps_header(tmp_path):
    header = "<!-- AUTO-GENERATED: base:ops + modules[infra-ops] -->\n"
    (tmp_path / "AGENTS.md").write_text(header + "old\n\n" + PROJECT_SPECIFIC)
    result = run(tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Fetched base-ops.md" in result.stdout
    agents = (tmp_path / "AGENTS.md").read_text()
    assert agents.startswith(header)
    assert (CLAUDE / "base-ops.md").read_text() in agents
    assert (CLAUDE / "modules/infra-ops.md").read_text() in agents
    assert "Base Python Conventions" not in agents
    assert agents.endswith(PROJECT_SPECIFIC)


def test_plain_and_sha_base_headers_stay_python(tmp_path):
    for token in ("base", "base@a3f2c1"):
        (tmp_path / "AGENTS.md").write_text(
            f"<!-- AUTO-GENERATED: {token} + modules[] -->\nold\n\n" + PROJECT_SPECIFIC
        )
        assert run(tmp_path).returncode == 0
        agents = (tmp_path / "AGENTS.md").read_text()
        assert agents.startswith(HEADER)
        assert (CLAUDE / "base.md").read_text() in agents


@pytest.mark.parametrize("token", ["base:Ops", "base:../x", "standards"])
def test_bad_base_token_aborts_without_writing(tmp_path, token):
    (tmp_path / "AGENTS.md").write_text(
        f"<!-- AUTO-GENERATED: {token} + modules[] -->\nold\n\n" + PROJECT_SPECIFIC
    )
    before = snapshot(tmp_path)
    result = run(tmp_path)
    assert result.returncode == 1
    assert "Unrecognized base" in result.stdout
    assert snapshot(tmp_path) == before


def test_unknown_base_fails_fetch_and_writes_nothing(tmp_path):
    (tmp_path / "AGENTS.md").write_text(
        "<!-- AUTO-GENERATED: base:nope + modules[] -->\nold\n\n" + PROJECT_SPECIFIC
    )
    before = snapshot(tmp_path)
    result = run(tmp_path)
    assert result.returncode == 1
    assert "Failed to fetch base-nope.md" in result.stdout
    assert snapshot(tmp_path) == before


def test_default_source_is_the_frozen_tag():
    text = SCRIPT.read_text()
    assert 'LEGACY_TAG="legacy-claude-v1"' in text
    assert "/develop/claude" not in text


def test_compact_repo_is_refused(project):
    (project / "repo-standards.yaml").write_text("name: x\n")
    before = snapshot(project)
    result = run(project)
    assert result.returncode == 1 and "dev-standards generate" in result.stdout
    assert snapshot(project) == before
