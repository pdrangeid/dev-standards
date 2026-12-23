"""End-to-end ``dev-standards project new`` in tmp_path (C1-C5).

GitHub is a fake ``gh`` on PATH whose repos are local bare git repos, so the real
pushes happen, just not to the network. The python base runs a fake
``setup-project.sh`` that records what it was called with.
"""

import os
import stat
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from dev_standards.main import app
from dev_standards.registry.hub import link_target
from dev_standards.session_schema.lint import Severity, validate_session

runner = CliRunner()
TODAY = date.today().isoformat()

FAKE_GH = r"""#!PYTHON
import os, subprocess, sys
from pathlib import Path
root = Path(os.environ["FAKE_GH_ROOT"])
with open(root / "gh.log", "a") as f:
    f.write(" ".join(sys.argv[1:]) + "\n")
a = sys.argv[1:]
if a[:2] == ["api", "user"]:
    print("tester")
elif a[:2] == ["repo", "view"]:
    bare = root / (a[2].split("/")[1] + ".git")
    if not bare.is_dir():
        sys.stderr.write("GraphQL: Could not resolve to a Repository")
        sys.exit(1)
    print(f"file://{bare}")
elif a[:2] == ["repo", "create"]:
    bare = root / (a[2].split("/")[1] + ".git")
    subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True)
else:
    sys.exit(2)
"""

FAKE_SETUP = r"""#!/bin/bash
set -euo pipefail
printf '%s\n' "$@" > "$FAKE_SETUP_LOG"
echo "PROJECTS_DIR=$PROJECTS_DIR" >> "$FAKE_SETUP_LOG"
echo "DEV_STANDARDS_DIR=$DEV_STANDARDS_DIR" >> "$FAKE_SETUP_LOG"
read -r answer || true
echo "MENU=[$answer]" >> "$FAKE_SETUP_LOG"
d="$PROJECTS_DIR/$1"
mkdir -p "$d" && cd "$d" && git init -q -b main
echo "# $1" > README.md && git add . && git commit -qm init
git checkout -qb develop
printf '<!-- AUTO-GENERATED: base + modules[] -->\n## Project-Specific\n' > AGENTS.md
mkdir -p "$2" && touch "$2/__init__.py"
git add . && git commit -qm scaffold
"""


def _git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(root), *args], check=True, capture_output=True, text=True
    ).stdout.strip()


@pytest.fixture
def env(tmp_path, monkeypatch):
    """Isolated repos_root, hub and fake gh; returns a helper namespace."""

    class Env:
        develop = tmp_path / "develop"
        hub = tmp_path / "hub"
        gh_root = tmp_path / "gh"
        ws = tmp_path / "workspaces" / "demo-ws"

        def args(self, name="demo-ops", *extra, base="ops", github=False, ws=None):
            out = [
                "project",
                "new",
                name,
                "--base",
                base,
                "--purpose",
                f"Purpose of {name}.",
                "--hub",
                str(self.hub),
                "--yes",
            ]
            if ws is None:
                out += [
                    "--new-workspace",
                    str(self.ws),
                    "--repos-root",
                    str(self.develop),
                ]
            else:
                out += ["--workspace", str(ws)]
            if not github:
                out.append("--no-github")
            return out + list(extra)

        def gh_log(self):
            log = self.gh_root / "gh.log"
            return log.read_text().splitlines() if log.exists() else []

    e = Env()
    e.develop.mkdir(parents=True)
    e.gh_root.mkdir()
    bindir = tmp_path / "bin"
    bindir.mkdir()
    gh = bindir / "gh"
    gh.write_text(FAKE_GH.replace("PYTHON", sys.executable))
    gh.chmod(gh.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("FAKE_GH_ROOT", str(e.gh_root))
    monkeypatch.delenv("DEV_STANDARDS_GITHUB_OWNER", raising=False)
    return e


def _invoke(args):
    return runner.invoke(app, args)


@pytest.fixture
def logs(caplog):
    """Log text (SUMMARY lines, warnings): CliRunner does not capture logging."""
    caplog.set_level("INFO")
    return caplog


def _snapshot(*roots: Path) -> dict[str, tuple]:
    """Every path under ``roots`` with its mtime and size (detects any change)."""
    snap = {}
    for root in roots:
        if root.exists():
            for p in root.rglob("*"):
                st = p.lstat()
                snap[str(p)] = (st.st_mtime_ns, st.st_size)
    return snap


# --- C2 / C3: ops end to end, then a no-op re-run ------------------------------


def test_ops_new_workspace_end_to_end(env):
    result = _invoke(env.args())
    assert result.exit_code == 0, result.output
    assert "✅ demo-ops: ok" in result.output

    repo = env.develop / "demo-ops"
    agents = (repo / "AGENTS.md").read_text()
    assert "docs/standards/ops-shell.md" in agents and "python-tooling" not in agents
    assert "Purpose of demo-ops." in agents
    assert "### Layout" in agents.split("## Project-Specific", 1)[1]
    assert _invoke(["generate", str(repo), "--check"]).exit_code == 0
    for rel in (
        "CLAUDE.md",
        "repo-standards.yaml",
        "docs/STATUS.md",
        "README.md",
        "ARCHITECTURE.md",
        ".gitignore",
        ".env.example",
        "scripts/.gitkeep",
        "runbooks/.gitkeep",
        ".session/_template.md",
        ".session/specs/adr/index.md",
    ):
        assert (repo / rel).is_file(), rel
    assert (
        "| Component | Host | Responsibility |"
        in (repo / "ARCHITECTURE.md").read_text()
    )
    assert _git(repo, "branch", "--show-current") == "develop"
    assert _git(repo, "status", "--porcelain") == ""
    assert "registry" in _git(repo, "log", "-1", "--format=%s")
    assert "scaffold" in _git(repo, "log", "-1", "--format=%s", "main")

    # registry: file in the repo, link in the hub, rollup current
    reg = repo / "demo_ops_registry.yaml"
    entry = yaml.safe_load(reg.read_text())
    assert (entry["repo"], entry["purpose"]) == ("demo-ops", "Purpose of demo-ops.")
    assert "generated_from" not in entry
    assert link_target(env.hub / reg.name) == reg
    check = _invoke(["registry", "check", "--hub", str(env.hub)])
    assert check.exit_code == 0, check.output

    # workspace: valid, no drift, main + develop
    ws_check = _invoke(["workspace", "check", str(env.ws)])
    assert ws_check.exit_code == 0, ws_check.output
    data = yaml.safe_load((env.ws / "workspace.yaml").read_text())
    assert data["repos"] == [{"name": "demo-ops"}]
    assert data["registry_dir"] == str(env.hub)
    assert data["standards"] == {"base": "ops", "modules": []}
    assert "graph" not in data
    assert _git(env.ws, "branch", "--show-current") == "develop"
    assert _git(env.ws, "status", "--porcelain") == ""

    # session: draft, lint-clean, committed in the workspace
    session = env.ws / ".session" / f"{TODAY}-demo-ops-kickoff.md"
    errors = [i for i in validate_session(session) if i.severity == Severity.error]
    assert errors == []
    text = session.read_text()
    assert "status: draft" in text
    assert "{name: demo-ws, role: primary}" in text
    assert "{name: demo-ops, role: secondary}" in text
    assert "Purpose of demo-ops." in text
    assert "session" in _git(env.ws, "log", "-1", "--format=%s")

    assert env.gh_log() == []  # --no-github: gh never called


def test_second_run_skips_every_step(env, logs):
    assert _invoke(env.args()).exit_code == 0
    before = _snapshot(env.develop, env.hub, env.ws)
    result = _invoke(env.args())
    assert result.exit_code == 0, result.output
    assert "every step already done" in result.output
    assert "steps_done=0 steps_skipped=5" in logs.text
    assert "status=ok" in logs.text
    assert _snapshot(env.develop, env.hub, env.ws) == before


# --- C1: dry run is pure -------------------------------------------------------


def test_dry_run_changes_nothing_and_calls_no_gh(env, logs):
    result = _invoke(env.args(github=True) + ["--dry-run"])
    assert result.exit_code == 0, result.output
    for step in ("github", "scaffold", "registry", "workspace", "session"):
        assert f"{step}:" in result.output
    assert (
        "gh repo create <gh login>/demo-ops --private   (only if missing"
        in result.output
    )
    assert "status=dry_run" in logs.text
    assert not (env.develop / "demo-ops").exists()
    assert not env.hub.exists()
    assert not env.ws.exists()
    assert env.gh_log() == []


def test_dry_run_against_existing_workspace_leaves_it_untouched(env):
    assert _invoke(env.args()).exit_code == 0
    before = _snapshot(env.develop, env.hub, env.ws)
    result = _invoke(env.args("second", ws=env.ws) + ["--dry-run"])
    assert result.exit_code == 0, result.output
    assert "insert `- name: second` under repos:" in result.output
    assert _snapshot(env.develop, env.hub, env.ws) == before


# --- C4: GitHub via a fake gh --------------------------------------------------


def test_github_step_creates_private_repo_and_pushes(env):
    result = _invoke(env.args(github=True))
    assert result.exit_code == 0, result.output
    log = env.gh_log()
    assert "repo create tester/demo-ops --private" in log
    assert log.count("repo create tester/demo-ops --private") == 1
    bare = env.gh_root / "demo-ops.git"
    branches = set(_git(bare, "branch", "--format=%(refname:short)").split())
    assert branches == {"main", "develop"}
    repo = env.develop / "demo-ops"
    # the registry commit on develop was pushed too
    assert _git(bare, "rev-parse", "develop") == _git(repo, "rev-parse", "develop")
    assert _git(repo, "remote", "get-url", "origin") == f"file://{bare}"

    # Re-run: the plan pass may look (repo view) but nothing is created or pushed.
    again = _invoke(env.args(github=True))
    assert again.exit_code == 0, again.output
    assert "every step already done" in again.output
    assert env.gh_log().count("repo create tester/demo-ops --private") == 1


def test_public_and_owner_flags(env):
    result = _invoke(env.args(github=True) + ["--public", "--owner", "acme"])
    assert result.exit_code == 0, result.output
    assert "repo create acme/demo-ops --public" in env.gh_log()
    assert not any(line.startswith("api user") for line in env.gh_log())


def test_resume_pushes_after_a_failed_push(env, monkeypatch):
    # First run without GitHub leaves an unpushed repo; enabling GitHub resumes.
    assert _invoke(env.args()).exit_code == 0
    result = _invoke(env.args(github=True))
    assert result.exit_code == 0, result.output
    assert "pushed main, develop" in result.output
    bare = env.gh_root / "demo-ops.git"
    assert set(_git(bare, "branch", "--format=%(refname:short)").split()) == {
        "main",
        "develop",
    }


# --- existing workspace (D8, D11) -------------------------------------------------


def test_add_to_existing_workspace_keeps_comments(env):
    assert _invoke(env.args()).exit_code == 0
    ws_yaml = env.ws / "workspace.yaml"
    ws_yaml.write_text(ws_yaml.read_text() + "# trailing comment kept\n")
    _git(env.ws, "commit", "-qam", "comment")

    result = _invoke(env.args("second", ws=env.ws))
    assert result.exit_code == 0, result.output
    text = ws_yaml.read_text()
    assert "# trailing comment kept" in text
    assert "# workspace.yaml — single source of truth" in text
    assert yaml.safe_load(text)["repos"] == [{"name": "demo-ops"}, {"name": "second"}]
    assert _invoke(["workspace", "check", str(env.ws)]).exit_code == 0
    assert "second" in (env.ws / "AGENTS.md").read_text()
    assert _git(env.ws, "status", "--porcelain") == ""
    assert (env.ws / ".session" / f"{TODAY}-second-kickoff.md").is_file()


def test_existing_workspace_flow_style_falls_back_to_snippet(env, logs):
    assert _invoke(env.args()).exit_code == 0
    ws_yaml = env.ws / "workspace.yaml"
    data = yaml.safe_load(ws_yaml.read_text())
    flow = ws_yaml.read_text().replace(
        "repos:\n  - name: demo-ops\n", "repos: [{name: demo-ops}]\n"
    )
    ws_yaml.write_text(flow)
    _git(env.ws, "commit", "-qam", "flow style")
    assert yaml.safe_load(flow) == data

    result = _invoke(env.args("second", ws=env.ws))
    assert result.exit_code == 0, result.output
    assert "- name: second" in result.output
    assert "status=partial" in logs.text
    assert ws_yaml.read_text() == flow  # nothing written


def test_existing_workspace_on_main_is_left_uncommitted(env, logs):
    assert _invoke(env.args()).exit_code == 0
    _git(env.ws, "checkout", "-q", "main")
    result = _invoke(env.args("second", ws=env.ws))
    assert result.exit_code == 0, result.output
    assert "left uncommitted" in logs.text
    assert _git(env.ws, "status", "--porcelain") != ""
    assert _git(env.ws, "log", "-1", "--format=%s") == (
        "chore: scaffold workspace demo-ws from workspace.yaml"
    )


def test_outward_changes_need_yes_when_not_interactive(env):
    args = [a for a in env.args(github=True) if a != "--yes"]
    result = _invoke(args)
    assert result.exit_code == 1
    assert "--yes" in result.output
    assert not (env.develop / "demo-ops").exists()
    assert not any(line.startswith("repo create") for line in env.gh_log())


# --- new workspace: graph and .env (D9) --------------------------------------------


@pytest.fixture
def sibling(tmp_path, env):
    """A sibling workspace with a graph and a .env holding a secret."""
    sib = tmp_path / "workspaces" / "sibling"
    sib.mkdir(parents=True)
    (env.develop / "other").mkdir()
    (sib / "workspace.yaml").write_text(
        yaml.safe_dump(
            {
                "name": "sibling",
                "repos_root": str(env.develop),
                "repos": [{"name": "other"}],
                "graph": {"database": "neo4j", "read_only": True},
                "mcp": {
                    "servers": [
                        {
                            "name": "neo4j",
                            "package": "neo4j-mcp-server",
                            "version": "1.6.0",
                        }
                    ]
                },
            }
        )
    )
    (sib / ".env").write_text("NEO4J_MCP_PASSWORD=s3cret-value\n")
    return sib


def test_graph_from_and_env_from(env, sibling):
    result = _invoke(
        env.args() + ["--graph-from", str(sibling), "--env-from", str(sibling)]
    )
    assert result.exit_code == 0, result.output
    data = yaml.safe_load((env.ws / "workspace.yaml").read_text())
    assert data["graph"] == {"database": "neo4j", "read_only": True}
    assert data["mcp"]["servers"][0]["package"] == "neo4j-mcp-server"
    env_file = env.ws / ".env"
    assert env_file.read_text() == "NEO4J_MCP_PASSWORD=s3cret-value\n"
    assert stat.S_IMODE(env_file.stat().st_mode) == 0o600
    assert "s3cret" not in result.output
    assert ".env" not in _git(env.ws, "ls-files").split()
    assert _invoke(["workspace", "check", str(env.ws)]).exit_code == 0


def test_graph_without_env_from_warns_and_copies_nothing(env, sibling, logs):
    result = _invoke(env.args() + ["--graph-from", str(sibling)])
    assert result.exit_code == 0, result.output
    assert not (env.ws / ".env").exists()
    assert "no .env" in result.output
    assert "install -m 600" in logs.text


# --- C5: python base delegates to setup-project.sh ------------------------------


def test_python_base_calls_setup_project(env, tmp_path, monkeypatch):
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    (scripts / "setup-project.sh").write_text(FAKE_SETUP)
    log = tmp_path / "setup.log"
    monkeypatch.setenv("DEV_STANDARDS_SCRIPTS_DIR", str(scripts))
    monkeypatch.setenv("FAKE_SETUP_LOG", str(log))

    result = _invoke(
        env.args("py-thing", base="python", github=True) + ["--modules", "neo4j"]
    )
    assert result.exit_code == 0, result.output
    lines = log.read_text().splitlines()
    bare = env.gh_root / "py-thing.git"
    assert lines[:6] == [
        "py-thing",
        "py_thing",
        f"file://{bare}",
        "Purpose of py-thing.",
        "--modules",
        "neo4j",
    ]
    assert f"PROJECTS_DIR={env.develop}" in lines
    assert any(
        line.startswith("DEV_STANDARDS_DIR=") and line.endswith("/standards")
        for line in lines
    )
    repo = env.develop / "py-thing"
    assert (repo / "py_thing_registry.yaml").is_file()
    assert link_target(env.hub / "py_thing_registry.yaml") == (
        repo / "py_thing_registry.yaml"
    )
    data = yaml.safe_load((env.ws / "workspace.yaml").read_text())
    assert data["standards"] == {"base": "python", "modules": ["neo4j"]}


def test_python_base_without_modules_answers_the_menu(env, tmp_path, monkeypatch):
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    (scripts / "setup-project.sh").write_text(FAKE_SETUP)
    log = tmp_path / "setup.log"
    monkeypatch.setenv("DEV_STANDARDS_SCRIPTS_DIR", str(scripts))
    monkeypatch.setenv("FAKE_SETUP_LOG", str(log))
    result = _invoke(env.args("py-thing", base="python", github=True))
    assert result.exit_code == 0, result.output
    assert "MENU=[]" in log.read_text()
    assert "--modules" not in log.read_text()


# --- argument validation -------------------------------------------------------------


@pytest.mark.parametrize(
    "extra, message",
    [
        (["--base", "rust"], "--base must be python or ops"),
        (["--modules", "nope"], "unknown module"),
        (["--package", "x"], "--package applies to --base python only"),
        (["--session-topic", "Bad Topic"], "invalid --session-topic"),
    ],
)
def test_bad_arguments_fail_before_any_change(env, extra, message):
    result = _invoke(env.args() + extra)
    assert result.exit_code == 1
    assert message in result.output
    assert not (env.develop / "demo-ops").exists()


def test_needs_exactly_one_workspace_option(env):
    args = [a for a in env.args() if a not in ("--new-workspace", str(env.ws))]
    result = _invoke(args)
    assert result.exit_code == 1
    assert "exactly one of --workspace or --new-workspace" in result.output


def test_refuses_existing_non_repo_dir(env):
    (env.develop / "demo-ops").mkdir()
    (env.develop / "demo-ops" / "stray.txt").write_text("x")
    result = _invoke(env.args())
    assert result.exit_code == 1
    assert "out of scope" in result.output
