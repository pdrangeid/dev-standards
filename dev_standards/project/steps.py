"""The five ``project new`` steps: github, scaffold, registry, workspace, session.

Each step looks at the current state first and returns ``skipped`` when its work is
already done, so a re-run resumes after a failure and a full re-run changes nothing
(D6). In a dry run a step only reads files and reports ``would-do`` with the actions
it would take: ``Runner.run`` refuses to start any process while ``dry_run`` is set.
"""

import logging
import os
import re
import subprocess
from dataclasses import dataclass, field
from datetime import date
from enum import StrEnum
from pathlib import Path

import yaml
from pydantic import ValidationError

from dev_standards.registry.generate import generate_entry, resolve_llm_cmd
from dev_standards.registry.hub import link_repo, link_target, write_rollup
from dev_standards.registry.models import (
    RegistryError,
    RepoEntry,
    dump_yaml,
    load_entry,
    registry_filename,
)
from dev_standards.session_schema.lint import Severity, validate_session
from dev_standards.workspace.cli import create_workspace
from dev_standards.workspace.models import (
    REPO_YAML_NAME,
    YAML_NAME,
    Workspace,
    WorkspaceError,
    load_target,
    load_workspace,
)
from dev_standards.workspace.render import apply_plan, diff_plan, plan_render

from . import ops_scaffold
from .yaml_edit import add_repo, repo_snippet

logger = logging.getLogger(__name__)

OWNER_ENV = "DEV_STANDARDS_GITHUB_OWNER"
COMMIT_BRANCHES = re.compile(r"^(develop|feature/.+)$")
REGISTRY_HEADER = (
    "# Written by `dev-standards project new` from --purpose; see "
    "docs/registry-schema.md.\n"
    "# It has no generated_from hash, so the next `registry refresh` regenerates it\n"
    "# from the repo's docs.\n"
)


class ProjectError(Exception):
    """A step failed; the message says which and why."""


class Status(StrEnum):
    done = "done"
    skipped = "skipped"
    would_do = "would-do"
    manual = "manual"  # needs a hand edit; the detail says what


@dataclass
class StepResult:
    name: str
    status: Status
    detail: str = ""
    actions: list[str] = field(default_factory=list)


@dataclass
class Options:
    """Everything a step needs, resolved by the CLI before any step runs."""

    name: str
    base: str  # python | ops
    modules: list[str]
    purpose: str
    repos_root: Path
    hub: Path
    library: Path  # dev-standards standards/ dir
    scripts_dir: Path  # dev-standards scripts/ dir
    workspace: Path | None = None  # existing workspace
    new_workspace: Path | None = None
    graph_from: Path | None = None
    env_from: Path | None = None
    session_topic: str | None = None
    package: str | None = None
    owner: str | None = None
    public: bool = False
    github: bool = True
    generate_registry: bool = False
    dry_run: bool = False
    today: date = field(default_factory=date.today)

    @property
    def repo_root(self) -> Path:
        return self.repos_root / self.name

    @property
    def ws_root(self) -> Path:
        ws = self.workspace or self.new_workspace
        assert ws is not None
        return ws

    @property
    def topic(self) -> str:
        return self.session_topic or f"{self.name}-kickoff"


class Runner:
    """Runs commands for the steps; holds state that later steps need."""

    def __init__(self, opts: Options, *, probe: bool = False):
        self.opts = opts
        # probe: the plan pass of a real run may make read-only queries (gh repo
        # view, gh api user) so the plan is accurate; --dry-run never does (C1).
        self.probe = probe
        self.remote_url: str | None = None  # set by the github step
        self.owner: str | None = opts.owner or os.environ.get(OWNER_ENV)

    def run(
        self,
        argv: list[str],
        *,
        cwd: Path | None = None,
        env: dict[str, str] | None = None,
        stdin: str | None = None,
        check: bool = True,
        read_only: bool = False,
    ) -> subprocess.CompletedProcess:
        """Run ``argv``; never in a dry run. Raises ProjectError on failure."""
        if self.opts.dry_run and not (read_only and self.probe):
            raise AssertionError(f"dry run must not execute {argv[0]}")
        logger.debug(f"run: {' '.join(argv)} (cwd={cwd})")
        try:
            proc = subprocess.run(
                argv,
                cwd=cwd,
                env={**os.environ, **(env or {})},
                input=stdin if stdin is not None else "",
                capture_output=True,
                text=True,
            )
        except FileNotFoundError as e:
            raise ProjectError(f"command not found: {argv[0]}") from e
        if proc.stdout.strip():
            logger.debug(proc.stdout.rstrip())
        if check and proc.returncode != 0:
            tail = (proc.stderr or proc.stdout or "").strip()[-600:]
            raise ProjectError(f"{' '.join(argv[:3])} exited {proc.returncode}: {tail}")
        return proc

    def git(self, root: Path, *args: str, check: bool = True) -> str:
        return self.run(["git", "-C", str(root), *args], check=check).stdout.strip()

    def gh_owner(self) -> str:
        """GitHub owner: --owner, then $DEV_STANDARDS_GITHUB_OWNER, then gh's login."""
        if self.owner is None:
            self.owner = self.run(
                ["gh", "api", "user", "-q", ".login"], read_only=True
            ).stdout.strip()
            if not self.owner:
                raise ProjectError("could not read the GitHub login from gh")
        return self.owner

    def owner_label(self) -> str:
        """Owner for dry-run text, without calling gh."""
        return self.owner or "<gh login>"

    def commit(self, root: Path, paths: list[str], message: str) -> bool:
        """Commit ``paths`` on develop or a feature branch; False if not allowed.

        Claude Code commits only on develop and feature/* (base rules); on any other
        branch the change is left uncommitted in the working tree with a warning.
        """
        branch = self.git(root, "branch", "--show-current")
        if not COMMIT_BRANCHES.match(branch):
            logger.warning(
                f"{root.name} is on {branch!r}, not develop or feature/*; "
                f"left uncommitted: {', '.join(paths)}"
            )
            return False
        # git add refuses ignored paths (e.g. .claude/settings.local.json).
        addable = [
            p
            for p in paths
            if self.run(
                ["git", "-C", str(root), "check-ignore", "-q", "--", p], check=False
            ).returncode
            != 0
        ]
        if addable:
            self.git(root, "add", "-A", "--", *addable)
        if (
            self.run(
                ["git", "-C", str(root), "diff", "--cached", "--quiet"], check=False
            ).returncode
            == 0
        ):
            logger.debug(f"{root.name}: nothing to commit for {message!r}")
            return True
        self.git(root, "commit", "-m", message)
        return True

    def push_current(self, root: Path) -> None:
        """Push the current branch when the github step is on and origin exists."""
        if not self.opts.github:
            return
        if (
            self.run(
                ["git", "-C", str(root), "remote", "get-url", "origin"], check=False
            ).returncode
            != 0
        ):
            logger.warning(f"{root.name} has no origin remote; not pushing")
            return
        branch = self.git(root, "branch", "--show-current")
        self.git(root, "push", "-u", "origin", branch)


# --- github --------------------------------------------------------------------


def step_github(r: Runner) -> StepResult:
    """Make sure OWNER/NAME exists on GitHub (created empty, private by default)."""
    o = r.opts
    if not o.github:
        return StepResult("github", Status.skipped, "--no-github")
    visibility = "--public" if o.public else "--private"
    create = f"gh repo create {r.owner_label()}/{o.name} {visibility}"
    if o.dry_run and not r.probe:
        slug = f"{r.owner_label()}/{o.name}"
        return StepResult(
            "github",
            Status.would_do,
            f"ensure {slug} exists",
            [f"gh repo view {slug}", f"{create}   (only if missing; empty repo)"],
        )
    slug = f"{r.gh_owner()}/{o.name}"
    view = ["gh", "repo", "view", slug, "--json", "url", "-q", ".url"]
    proc = r.run(view, check=False, read_only=True)
    if proc.returncode == 0 and proc.stdout.strip():
        r.remote_url = proc.stdout.strip()
        return StepResult("github", Status.skipped, f"{slug} exists")
    logger.debug(f"gh repo view {slug} failed: {proc.stderr.strip()[-200:]}")
    if o.dry_run:
        return StepResult("github", Status.would_do, f"create {slug}", [create])
    r.run(["gh", "repo", "create", slug, visibility])
    url = r.run(view).stdout.strip()
    if not url:
        raise ProjectError(f"gh repo view {slug} returned no URL after creating it")
    r.remote_url = url
    return StepResult("github", Status.done, f"{slug} created {visibility[2:]}")


# --- scaffold ------------------------------------------------------------------


def _scaffold_done(root: Path) -> bool:
    return (root / ".git").is_dir() and (root / "AGENTS.md").is_file()


def _remote_branch_missing(r: Runner, root: Path, branch: str) -> bool:
    return (
        r.run(
            [
                "git",
                "-C",
                str(root),
                "rev-parse",
                "--verify",
                "-q",
                f"refs/remotes/origin/{branch}",
            ],
            check=False,
        ).returncode
        != 0
    )


def step_scaffold(r: Runner) -> StepResult:
    """Create the repo under repos_root: native ops scaffold or setup-project.sh."""
    o = r.opts
    root = o.repo_root
    if _scaffold_done(root):
        if o.dry_run or not r.remote_url:
            return StepResult("scaffold", Status.skipped, f"{root} exists")
        # Resume a run that scaffolded but failed before the push.
        missing = [b for b in ("main", "develop") if _remote_branch_missing(r, root, b)]
        if not missing:
            return StepResult("scaffold", Status.skipped, f"{root} exists, pushed")
        _ensure_origin(r, root)
        r.git(root, "push", "-u", "origin", *missing)
        return StepResult("scaffold", Status.done, f"pushed {', '.join(missing)}")
    if root.exists() and any(root.iterdir()):
        raise ProjectError(
            f"{root} exists and is not a scaffolded repo; adopting existing files "
            "is out of scope (move them aside, or scaffold under another name)"
        )
    if o.base == "python":
        return _scaffold_python(r, root)
    return _scaffold_ops(r, root)


def _ensure_origin(r: Runner, root: Path) -> None:
    current = r.run(
        ["git", "-C", str(root), "remote", "get-url", "origin"], check=False
    )
    if current.returncode != 0:
        r.git(root, "remote", "add", "origin", r.remote_url or "")


def _scaffold_python(r: Runner, root: Path) -> StepResult:
    o = r.opts
    package = o.package or o.name.replace("-", "_")
    script = o.scripts_dir / "setup-project.sh"
    url = r.remote_url or f"https://github.com/{r.owner or 'OWNER'}/{o.name}.git"
    argv = ["bash", str(script), o.name, package, url, o.purpose]
    if o.modules:
        argv += ["--modules", ",".join(o.modules)]
    env = {
        "DEV_STANDARDS_DIR": str(o.library),
        "PROJECTS_DIR": str(o.repos_root),
        "GIT_TERMINAL_PROMPT": "0",
    }
    if o.dry_run:
        return StepResult(
            "scaffold",
            Status.would_do,
            f"python scaffold at {root}",
            [f"PROJECTS_DIR={o.repos_root} {' '.join(argv[1:])}"],
        )
    if not r.remote_url:
        logger.warning(
            f"--no-github: setup-project.sh gets {url} as origin; "
            "create that repo later or change the remote"
        )
    # No --modules means setup-project.sh shows its menu; answer it with "none".
    r.run(argv, env=env, stdin="" if o.modules else "\n")
    if not _scaffold_done(root):
        raise ProjectError(f"setup-project.sh finished but {root} has no AGENTS.md")
    return StepResult("scaffold", Status.done, f"python scaffold at {root}")


def repo_standards_yaml(name: str, purpose: str, base: str, modules: list[str]) -> str:
    """``repo-standards.yaml`` for a new repo."""
    return (
        "# repo-standards.yaml — which dev-standards this repo gets. After an edit:\n"
        "#   dev-standards generate   (--check reports drift, writes nothing)\n"
        + _dump_block(
            {
                "name": name,
                "description": purpose,
                "standards": {"base": base, "modules": list(modules)},
                "agents": {"enabled": ["claude"]},
            }
        )
    )


def _scaffold_ops(r: Runner, root: Path) -> StepResult:
    o = r.opts
    files = {
        REPO_YAML_NAME: repo_standards_yaml(o.name, o.purpose, o.base, o.modules),
        "AGENTS.md": ops_scaffold.AGENTS_MD,
        "docs/STATUS.md": ops_scaffold.status(o.name),
        "README.md": ops_scaffold.readme(o.name, o.purpose),
        "ARCHITECTURE.md": ops_scaffold.architecture(o.name, o.purpose),
        ".gitignore": ops_scaffold.GITIGNORE,
        ".env.example": ops_scaffold.ENV_EXAMPLE,
    }
    if o.dry_run:
        actions = [
            f"git init -b main {root}",
            f"write {', '.join(files)}",
            f"mkdir {', '.join(ops_scaffold.TRACKED_DIRS + ops_scaffold.IGNORED_DIRS)}",
            f"dev-standards generate {root} "
            f"(ops base, modules [{','.join(o.modules)}], seeds .session/)",
            "commit on main, create and check out develop",
        ]
        if o.github:
            actions.append("git push -u origin main develop")
        return StepResult(
            "scaffold", Status.would_do, f"ops scaffold at {root}", actions
        )

    root.mkdir(parents=True, exist_ok=True)
    r.git(root, "init", "-b", "main")
    for rel, text in files.items():
        (root / rel).parent.mkdir(exist_ok=True)
        (root / rel).write_text(text)
    for d in ops_scaffold.TRACKED_DIRS:
        (root / d).mkdir(exist_ok=True)
        (root / d / ".gitkeep").touch()
    for d in ops_scaffold.IGNORED_DIRS:
        (root / d).mkdir(exist_ok=True)
    try:
        target = load_target(root)
        apply_plan(root, plan_render(target, root, o.library))
    except WorkspaceError as e:
        raise ProjectError(str(e)) from e
    r.git(root, "add", "-A")
    r.git(root, "commit", "-m", f"chore: scaffold {o.name} (ops base) with project new")
    r.git(root, "checkout", "-b", "develop")
    if r.remote_url:
        _ensure_origin(r, root)
        r.git(root, "push", "-u", "origin", "main", "develop")
    return StepResult("scaffold", Status.done, f"ops scaffold at {root}")


# --- registry ------------------------------------------------------------------


def registry_text(name: str, purpose: str) -> str:
    """Registry file written from --purpose (D5): repo + purpose, schema-valid."""
    entry = RepoEntry(repo=name, purpose=purpose)
    return REGISTRY_HEADER + dump_yaml(entry.as_dict())


def step_registry(r: Runner) -> StepResult:
    """Write <name>_registry.yaml, commit it, link it into the hub, refresh rollup."""
    o = r.opts
    root = o.repo_root
    target = root / registry_filename(o.name)
    link = o.hub / target.name
    linked = link.is_symlink() and link_target(link) == target
    if linked and target.is_file():
        try:
            load_entry(target)
            return StepResult("registry", Status.skipped, f"{link} linked")
        except RegistryError as e:
            raise ProjectError(f"{target} is invalid: {e}") from e
    how = "generate with the LLM" if o.generate_registry else "write from --purpose"
    if o.dry_run:
        actions = []
        if not target.is_file():
            actions += [f"{how}: {target}", "commit it (develop) and push"]
        actions += [f"link {link} -> {target}", f"rewrite {o.hub / 'registry.yaml'}"]
        return StepResult("registry", Status.would_do, target.name, actions)
    try:
        if not target.is_file():
            if o.generate_registry:
                generate_entry(root, llm_cmd=resolve_llm_cmd(None))
            else:
                target.write_text(registry_text(o.name, o.purpose))
            load_entry(target)
            if r.commit(root, [target.name], "chore: add repo registry file"):
                r.push_current(root)
        link_repo(o.hub, root)
        write_rollup(o.hub)
    except RegistryError as e:
        raise ProjectError(str(e)) from e
    return StepResult("registry", Status.done, f"{link} -> {target}")


# --- workspace -----------------------------------------------------------------


def _atomic_write(path: Path, text: str) -> None:
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_text(text)
    if path.exists():
        os.chmod(tmp, path.stat().st_mode & 0o7777)
    os.replace(tmp, path)


def _validate_ws_text(text: str, source: Path) -> Workspace:
    try:
        return Workspace.model_validate(yaml.safe_load(text))
    except (ValidationError, yaml.YAMLError) as e:
        raise ProjectError(f"{source} would not validate after the edit: {e}") from e


class _IndentedDumper(yaml.SafeDumper):
    """Indent list items under their key (``  - name: x``), like the template."""

    def increase_indent(self, flow: bool = False, indentless: bool = False):
        return super().increase_indent(flow, False)


def _dump_block(data: dict) -> str:
    return yaml.dump(
        data,
        Dumper=_IndentedDumper,
        sort_keys=False,
        allow_unicode=True,
        width=88,
    )


def new_workspace_yaml(o: Options, graph_source: dict | None) -> str:
    """workspace.yaml for a new workspace, in the template's shape and order."""
    head = {
        "name": o.ws_root.name,
        "description": o.purpose,
        "repos_root": str(o.repos_root),
        "registry_dir": str(o.hub),
    }
    blocks = [
        "# workspace.yaml — single source of truth for this workspace.\n"
        "# Written by `dev-standards project new`. After editing it run:\n"
        "#   dev-standards workspace render .  &&  dev-standards workspace check .\n"
        + _dump_block(head),
        _dump_block({"repos": [{"name": o.name}]}),
    ]
    if graph_source:
        for key in ("graph", "mcp"):
            if graph_source.get(key):
                blocks.append(_dump_block({key: graph_source[key]}))
    blocks.append(
        _dump_block({"standards": {"base": o.base, "modules": list(o.modules)}})
    )
    return "\n".join(blocks)


def _load_graph_source(o: Options) -> dict | None:
    if o.graph_from is None:
        return None
    path = o.graph_from / YAML_NAME if o.graph_from.is_dir() else o.graph_from
    try:
        data = yaml.safe_load(path.read_text())
    except (OSError, yaml.YAMLError) as e:
        raise ProjectError(f"cannot read --graph-from {path}: {e}") from e
    if not isinstance(data, dict) or not data.get("graph"):
        raise ProjectError(f"--graph-from {path} has no graph: section")
    return data


def _env_source(o: Options) -> Path | None:
    if o.env_from is None:
        return None
    return o.env_from / ".env" if o.env_from.is_dir() else o.env_from


def _copy_env(src: Path, dest: Path) -> None:
    """install -m 600 src dest, without the contents ever reaching a log."""
    data = src.read_bytes()
    fd = os.open(dest, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    os.chmod(dest, 0o600)


def step_workspace(r: Runner) -> StepResult:
    """Add the repo to an existing workspace, or create a new workspace for it."""
    o = r.opts
    ws_yaml = o.ws_root / YAML_NAME
    if ws_yaml.is_file():
        return _workspace_existing(r, ws_yaml)
    return _workspace_new(r)


def _render_and_check(r: Runner, root: Path) -> list[str]:
    ws = load_workspace(root / YAML_NAME)
    plan = plan_render(ws, root, r.opts.library)
    changed = apply_plan(root, plan)
    drift = diff_plan(root, plan_render(ws, root, r.opts.library))
    if drift:
        raise ProjectError(
            f"workspace check found drift after render: {[d.path for d in drift]}"
        )
    return changed


def _workspace_existing(r: Runner, ws_yaml: Path) -> StepResult:
    o = r.opts
    root = ws_yaml.parent
    text = ws_yaml.read_text()
    data = yaml.safe_load(text) or {}
    names = [x.get("name") for x in data.get("repos") or [] if isinstance(x, dict)]
    if o.name in names:
        return StepResult("workspace", Status.skipped, f"{o.name} already in {ws_yaml}")
    new_text = add_repo(text, o.name)
    if new_text is None:
        detail = (
            f"could not edit {ws_yaml} safely; add this under repos:\n"
            f"{repo_snippet(o.name)}"
            f"then run: dev-standards workspace render {root} && "
            f"dev-standards workspace check {root}"
        )
        return StepResult("workspace", Status.manual, detail)
    _validate_ws_text(new_text, ws_yaml)
    if o.dry_run:
        return StepResult(
            "workspace",
            Status.would_do,
            f"add {o.name} to {root.name}",
            [
                f"insert `- name: {o.name}` under repos: in {ws_yaml} (comments kept)",
                f"dev-standards workspace render {root}",
                f"dev-standards workspace check {root}",
                "commit (develop or feature/* only)",
            ],
        )
    _atomic_write(ws_yaml, new_text)
    try:
        changed = _render_and_check(r, root)
    except WorkspaceError as e:
        raise ProjectError(str(e)) from e
    r.commit(root, [YAML_NAME, *changed], f"chore: add {o.name} to workspace")
    return StepResult("workspace", Status.done, f"added {o.name} to {root.name}")


def _workspace_new(r: Runner) -> StepResult:
    o = r.opts
    root = o.ws_root
    graph_source = _load_graph_source(o)
    text = new_workspace_yaml(o, graph_source)
    ws = _validate_ws_text(text, root / YAML_NAME)
    env_src = _env_source(o)
    if env_src is not None and not env_src.is_file():
        raise ProjectError(f"--env-from: {env_src} is not a file")
    needs_env = ws.mcp.servers and not (root / ".env").exists()
    if o.dry_run:
        graph_label = f"from {o.graph_from}" if graph_source else "none"
        actions = [
            f"write {root / YAML_NAME} (repos: [{o.name}], "
            f"base {o.base}, graph {graph_label})",
            f"dev-standards workspace new {root}  "
            "(git init main, render, commit, develop)",
        ]
        if needs_env and env_src:
            actions.append(f"install -m 600 {env_src} {root / '.env'}")
        elif needs_env:
            actions.append("no .env copied (pass --env-from PATH to copy credentials)")
        return StepResult(
            "workspace", Status.would_do, f"new workspace {root}", actions
        )
    try:
        create_workspace(root, text, o.library)
    except WorkspaceError as e:
        raise ProjectError(str(e)) from e
    detail = f"created {root}"
    if needs_env and env_src:
        _copy_env(env_src, root / ".env")
        detail += f"; .env copied from {env_src} (mode 600)"
    elif needs_env:
        logger.warning(
            f"{root.name} lists MCP servers but has no .env; copy one with "
            f"`install -m 600 <workspace>/.env {root}/.env`"
        )
        detail += "; no .env (see warning)"
    return StepResult("workspace", Status.done, detail)


# --- session -------------------------------------------------------------------


def session_text(template: str, o: Options) -> str:
    """First session file: the canonical template with its frontmatter filled in."""
    sid = f"{o.today.isoformat()}-{o.topic}"
    title = f"Kick off {o.name}"
    # Hand-written in the template's style; every value is a validated name.
    header = (
        "schema_version: 1\n"
        f"id: {sid}\n"
        f"title: {title}\n"
        "status: draft\n"
        "status_reason: null\n"
        f"created: {o.today.isoformat()}\n"
        "repos:\n"
        f"  - {{name: {o.ws_root.name}, role: primary}}\n"
        f"  - {{name: {o.name}, role: secondary}}\n"
        "branch: develop\n"
        "links:\n"
        "  depends_on: []\n"
        "  supersedes: []\n"
        "  split_from: null\n"
        f"  references: [{o.name}/README.md, {o.name}/ARCHITECTURE.md]\n"
    )
    parts = template.split("---\n", 2)
    if len(parts) != 3 or parts[0] != "":
        raise ProjectError("session template has no frontmatter")
    body = parts[2]
    body = body.replace("# <title>", f"# {title}", 1)
    body = re.sub(r"<!-- Copy this file to .*?-->\n\n?", "", body, count=1)
    body = re.sub(
        r"(## Goal\n\n).*?(\n## )",
        lambda m: (
            f"{m.group(1)}{o.purpose}\n\nReplace this with the first deliverable for "
            f"`{o.name}` and how done is judged (checkable parts go in the ledger "
            f"as `checks`).\n{m.group(2)}"
        ),
        body,
        count=1,
        flags=re.S,
    )
    return "---\n" + header + "---\n" + body


def _existing_session(o: Options) -> Path | None:
    pattern = re.compile(rf"^\d{{4}}-\d{{2}}-\d{{2}}-{re.escape(o.topic)}\.md$")
    session_dir = o.ws_root / ".session"
    if not session_dir.is_dir():
        return None
    return next(
        (p for p in sorted(session_dir.iterdir()) if pattern.match(p.name)), None
    )


def step_session(r: Runner) -> StepResult:
    """Copy the workspace's session template into a draft kickoff session file."""
    o = r.opts
    existing = _existing_session(o)
    if existing is not None:
        return StepResult("session", Status.skipped, f"{existing} exists")
    path = o.ws_root / ".session" / f"{o.today.isoformat()}-{o.topic}.md"
    if o.dry_run:
        return StepResult(
            "session",
            Status.would_do,
            str(path),
            [
                "copy .session/_template.md, fill frontmatter (draft)",
                "session-lint",
                "commit (develop or feature/* only)",
            ],
        )
    template_path = o.ws_root / ".session" / "_template.md"
    try:
        template = template_path.read_text()
    except OSError as e:
        raise ProjectError(f"cannot read {template_path}: {e}") from e
    path.write_text(session_text(template, o))
    errors = [i for i in validate_session(path) if i.severity == Severity.error]
    if errors:
        path.unlink()
        raise ProjectError(
            f"session-lint failed on {path.name}: "
            + "; ".join(f"{i.rule}: {i.message}" for i in errors)
        )
    r.commit(o.ws_root, [f".session/{path.name}"], f"docs(session): draft {path.stem}")
    return StepResult("session", Status.done, str(path))


STEPS = (step_github, step_scaffold, step_registry, step_workspace, step_session)
