"""Single repos: ``repo-standards.yaml``, generate, validate and migrate."""

import json
import os
import subprocess
from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from dev_standards.main import app
from dev_standards.workspace.migrate import split_log, split_sections

runner = CliRunner()
ROOT = Path(__file__).parent.parent
OLD = """\
<!-- AUTO-GENERATED: base:ops + modules[infra-ops] -->
<!-- Do not edit above ## Project-Specific -->

# Old inline rules

### Next Steps
not the repo's own

---

## Project-Specific

> This section is maintained by Claude during coding sessions.
> Run `refresh-dev-standards.sh` to update the auto-generated sections above
> without touching anything below this line.

### Overview

What it is.

```md
### Next Steps
inside a fence, so not a heading
```

### Technical Debt

- debt one

### Next Steps

1. step one

### Review Log

**2025-12-30 — First**

Old entry.

- 2026-01-02 — second, old bullet style
  continued

### Recommendations

- keep me
"""


def run(*args, ok=True):
    result = runner.invoke(app, [str(a) for a in args])
    assert (result.exit_code == 0) is ok, result.output
    return " ".join(result.output.split())


def git(root, *args):
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """A git repo folder; ``config`` writes its repo-standards.yaml."""
    root = tmp_path / "my-repo"
    root.mkdir()
    git(root, "init", "-q")
    monkeypatch.setenv("HOME", str(tmp_path))
    return root


def config(root, agents=("claude",), **standards):
    data = {
        "name": "my-repo",
        "description": "Does things.",
        "standards": standards or {"modules": ["neo4j"]},
        "agents": {"enabled": list(agents)},
    }
    (root / "repo-standards.yaml").write_text(yaml.safe_dump(data))


def files(root):
    return {
        p.relative_to(root).as_posix(): p.read_bytes()
        for p in root.rglob("*")
        if p.is_file() and ".git/" not in p.as_posix()
    }


# --- generate ------------------------------------------------------------------


def test_repo_gets_the_compact_layout_without_workspace_files(repo):
    config(repo, agents=("claude", "agy", "copilot"))
    run("generate", repo)
    made = set(files(repo))
    assert {
        "AGENTS.md",
        "CLAUDE.md",
        ".claude/settings.json",
        "docs/STATUS.md",
        "docs/standards/neo4j.md",
        ".session/_template.md",
        ".dev-standards-manifest.json",
    } <= made
    assert not [f for f in made if f.startswith(".agents/") or "workspace" in f]
    assert not made & {".mcp.json", ".env.example", ".claude/settings.local.json"}
    text = (repo / "AGENTS.md").read_text()
    assert len(text.encode()) < 18_000
    assert (
        text.index("# my-repo") < text.index("## 1. Env") < text.index("## Project-S")
    )
    assert "Working across repos" not in text and "## Repos" not in text
    before = files(repo)
    assert "already up to date" in run("generate", repo)
    assert "no drift" in run("generate", repo, "--check")
    assert files(repo) == before


def test_repos_own_files_are_merged_not_replaced(repo):
    config(repo)
    (repo / "CLAUDE.md").write_text("## Claude Code\n\nmine\n")
    (repo / ".claude").mkdir()
    settings = repo / ".claude/settings.json"
    mine = {"enableAllProjectMcpServers": False, "permissions": {"allow": ["X"]}}
    settings.write_text(json.dumps(mine))
    (repo / ".mcp.json").write_text("{}")
    (repo / "AGENTS.md").write_text("## Project-Specific\n\nmy text\n")
    run("generate", repo)
    assert (repo / "CLAUDE.md").read_text() == "@AGENTS.md\n\n## Claude Code\n\nmine\n"
    data = json.loads(settings.read_text())
    assert data["enableAllProjectMcpServers"] is False
    assert data["permissions"] == {
        "allow": [
            "X",
            "Bash(dev-standards validate)",
            "Bash(dev-standards validate --agent claude)",
        ]
    }
    assert (repo / ".mcp.json").read_text() == "{}"
    assert (repo / "AGENTS.md").read_text().endswith("## Project-Specific\n\nmy text\n")

    config(repo, agents=("agy",))  # turning claude off gives the user's own text back
    run("generate", repo)
    assert json.loads(settings.read_text()) == mine
    assert "mine" in (repo / "CLAUDE.md").read_text()


def test_drift_names_the_repo_config(repo):
    config(repo)
    run("generate", repo)
    config(repo, modules=[])
    out = run("generate", repo, "--check", ok=False)
    assert "docs/standards/neo4j.md: stale repo-standards.yaml no longer selects" in out
    assert "changed since the last generate: repo-standards.yaml" in out


def test_size_gate_applies_to_repos(repo):
    config(repo)
    (repo / "AGENTS.md").write_text("## Project-Specific\n\n" + "x" * 24_000)
    assert "limit 24,000" in run("generate", repo, ok=False)


def test_config_errors(repo, make_yaml):
    assert "dev-standards migrate" in run("generate", repo, ok=False)
    config(repo)
    (repo / "repo-standards.yaml").write_text("name: x\ngraph: {}\n")
    assert "graph" in run("generate", repo, ok=False)
    (repo / "workspace.yaml").write_text(make_yaml().read_text())
    assert "keep one" in run("generate", repo, ok=False)


def test_old_layout_is_never_generated_over(repo):
    config(repo)
    (repo / "AGENTS.md").write_text(OLD)
    before = files(repo)
    assert "dev-standards migrate" in run("generate", repo, ok=False)
    assert files(repo) == before


# --- validate ------------------------------------------------------------------


@pytest.mark.parametrize("agent", ["claude", "agy", "copilot"])
def test_validate_repo(repo, agent):
    config(repo, agents=("claude", "agy", "copilot"))
    run("generate", repo)
    result = runner.invoke(
        app, ["validate", str(repo), "--agent", agent, "--format", "json"]
    )
    assert result.exit_code == 0, result.output
    (report,) = json.loads(result.stdout)["reports"]
    assert (report["kind"], report["repositories"]) == ("repo", ["my-repo"])
    ids = {c["check_id"] for c in report["checks"]}
    assert not [i for i in ids if i.startswith(("mcp.", "agy.", "workspace."))]
    assert not [c for c in report["checks"] if c["status"] in ("FAIL", "WARN")]
    (repo / "docs/standards/neo4j.md").unlink()
    assert "Repo: my-repo" in run("validate", repo, "--agent", agent, ok=False)


# --- migrate -------------------------------------------------------------------


def test_split_sections_is_lossless_and_ignores_fences():
    sections = split_sections(OLD)
    assert "".join(block for _, block in sections) == OLD
    assert [t for t, _ in sections].count("Next Steps") == 2


def test_split_log_orders_and_refuses_undated_text():
    newest_first = "**2026-02-01 — b**\n\ntext\n\n**2025-02-01 — a**"
    assert split_log(newest_first) == {
        "2025": ["**2025-02-01 — a**"],
        "2026": ["**2026-02-01 — b**\n\ntext"],
    }
    assert split_log("some intro\n\n**2026-02-01 — b**") is None
    assert split_log("") == {}


@pytest.fixture
def old(repo):
    (repo / "AGENTS.md").write_text(OLD)
    (repo / "CLAUDE.md").write_text("@AGENTS.md\n\n## Claude Code\n")
    archive = repo / ".session/archive"
    archive.mkdir(parents=True)
    (archive / "review-log-2025.md").write_text(
        "# Review Log Archive — 2025\n\n**2025-01-01 — Older**\n\nx\n"
    )
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "old")
    return repo


def test_migrate_moves_everything_and_loses_nothing(old):
    before = files(old)
    out = run("migrate", old, "--dry-run")
    assert "Would migrate my-repo" in out and files(old) == before
    run("migrate", old)
    data = yaml.safe_load((old / "repo-standards.yaml").read_text())
    assert data["name"] == "my-repo"
    assert data["standards"] == {"base": "ops", "modules": ["infra-ops"]}
    agents = (old / "AGENTS.md").read_text()
    own = agents.split("## Project-Specific")[1]
    assert "Old inline rules" not in agents and "maintained by Claude" not in agents
    assert "What it is." in own and "inside a fence" in own and "- keep me" in own
    assert "debt one" not in agents and "step one" not in agents
    assert (old / "docs/STATUS.md").read_text() == (
        "# Status\n\n## Next Steps\n\n1. step one\n\n## Technical Debt\n\n- debt one\n"
    )
    archive = old / ".session/archive"
    assert (archive / "review-log-2025.md").read_text() == (
        "# Review Log Archive — 2025\n\n**2025-01-01 — Older**\n\nx\n\n"
        "**2025-12-30 — First**\n\nOld entry.\n"
    )
    assert (archive / "review-log-2026.md").read_text() == (
        "# Review Log Archive — 2026\n\n"
        "- 2026-01-02 — second, old bullet style\n  continued\n"
    )
    assert (old / "CLAUDE.md").read_text() == "@AGENTS.md\n\n## Claude Code\n"
    run("generate", old, "--check")
    assert "already has repo-standards.yaml" in run("migrate", old, ok=False)


@pytest.mark.parametrize(
    ("path", "text", "message"),
    [
        ("AGENTS.md", "# hand-made\n", "does not start with"),
        ("AGENTS.md", OLD.replace("## Project-S", "## S"), "no '## Project-Specific'"),
        ("AGENTS.md", OLD.replace("[infra-ops]", "[nope]"), "module 'nope'"),
        ("docs/STATUS.md", "mine\n", "merge it by hand"),
        ("docs/standards/ops-shell.md", "mine\n", "was not generated"),
        (".claude/settings.json", "{broken", "not valid JSON"),
    ],
)
def test_migrate_refuses_without_writing(old, path, text, message):
    (old / path).parent.mkdir(parents=True, exist_ok=True)
    (old / path).write_text(text)
    git(old, "add", "-A")
    git(old, "commit", "-qm", "change")
    before = files(old)
    assert message in run("migrate", old, ok=False)
    assert files(old) == before


def test_migrate_needs_a_clean_tree(old):
    (old / "scratch.txt").write_text("x")
    assert "uncommitted changes" in run("migrate", old, ok=False)


def test_migrate_reports_what_is_still_too_big(old):
    big = OLD.replace("What it is.", "y" * 24_000)
    (old / "AGENTS.md").write_text(big)
    git(old, "commit", "-qam", "big")
    out = run("migrate", old, ok=False)
    assert "Overview" in out and "Move them to docs/" in out
    assert "y" * 24_000 in (old / "AGENTS.md").read_text()


# --- setup-project.sh ----------------------------------------------------------


def test_setup_script_dry_run_uses_generate(tmp_path):
    done = subprocess.run(
        ["bash", str(ROOT / "scripts/setup-project.sh"), "demo", "demo"]
        + ["https://example.invalid/demo.git", "It's a: demo", "--modules", "neo4j"]
        + ["--dry-run"],
        env={**os.environ, "PROJECTS_DIR": str(tmp_path)},
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    assert "Would run: dev-standards generate" in done.stdout
    assert "modules: [neo4j]" in done.stdout
    assert list(tmp_path.iterdir()) == []
