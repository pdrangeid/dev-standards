---
schema_version: 1
id: 2026-12-16-project-bootstrap-command
title: One command to bootstrap a new repo into a workspace (project new)
status: complete
status_reason: null
created: 2026-12-16
repos:
  - {name: dev-standards, role: primary}
  - {name: llm-stack, role: reference}
branch: feature/project-new-command
links:
  depends_on:
    - dev-standards/2026-09-20-dev-standards-workspace-module
    - dev-standards/2026-09-20-repo-registry-generator
    - dev-standards/2026-11-15-ops-base-and-infra-ops-module
  supersedes: []
  split_from: null
  references:
    - "llm-infra/2026-12-16-llm-stack-bootstrap: T1 (this command), T3 (ops scaffold) — the manual run this spec is drawn from"
    - "AGENTS.md Technical Debt: setup-project.sh scaffolds Python projects only (also infra-dirthaven T3)"
    - "AGENTS.md Next Steps #9: give setup-project.sh a --base ops path"
    - scripts/setup-project.sh
    - dev_standards/workspace/cli.py
    - dev_standards/registry/cli.py
---
# One command to bootstrap a new repo into a workspace (project new)

## Goal

Add `dev-standards project new`, which takes a new project from nothing to a new repo
that is pushed to GitHub, registered, part of a workspace, and has a first session file
ready to work from. It does in one consistent run what the llm-stack bootstrap
(2026-12-16) did by hand in about a dozen steps. It covers both bases: `python`
delegates to `setup-project.sh`, and `ops` gets a native scaffold, which closes Next
Step #9 and the "Python only" debt item. Done when the checks below pass, including an
end-to-end run in a temp directory and a no-op second run.

## Context & Constraints

The pieces already exist but nothing chains them, and each has a gap that makes people
improvise:

- `setup-project.sh` scaffolds only Python repos. It also expects the GitHub repo to
  exist already: it takes a `repo_url` and clones or adds the remote, but never creates it.
- An ops repo is started by hand: an `AGENTS.md` stub with a `base:ops + modules[…]` header
  and a `## Project-Specific` heading, then `refresh-dev-standards.sh`, then the layout
  from `base-ops.md`.
- `registry add` generates through an LLM (`claude -p`) by default. Writing the file and
  passing `--no-generate` was faster, and more accurate for a repo the session had just
  written.
- `workspace new` takes a `workspace.yaml`, but nothing writes one. Adding a repo to an
  existing workspace means editing YAML and running `render`.
- `workspace new` writes `.env.example` but not `.env`, so the neo4j MCP server has no
  credentials until someone copies them in.
- `workspace new` commits on the git default branch (`master` on this machine), not
  `main`/`develop`.

Constraints:
- Secrets never pass through this command's arguments, logs, or the repo.
- Changes outside the scaffold (GitHub, `~/.repository_registry`, another workspace) are
  printed in `--dry-run`, and in interactive runs need a confirmation that `--yes` skips.
- Out of scope: adopting existing non-git files into the new repo (the llm-stack
  move-and-symlink step was host-specific; see Q5), and any change to the session or
  workspace schemas.

## Relevant Specs / Schemas / Examples

The manual sequence from llm-stack, which is the reference implementation:

```bash
# 1. scaffold (ops)
mkdir -p ~/develop/llm-stack/{scripts,lib,config,hosts,runbooks,backups} && cd $_ && git init -b main
printf '<!-- AUTO-GENERATED: base:ops + modules[infra-ops] -->\n\n## Project-Specific\n\nTBD\n' > AGENTS.md
printf '@AGENTS.md\n\n## Claude Code\n' > CLAUDE.md
DEV_STANDARDS_RAW=file://$HOME/develop/dev-standards/claude scripts/refresh-dev-standards.sh   # also seeds .session/
# + README.md, ARCHITECTURE.md (component table), .gitignore, .env.example
git add -A && git commit && git branch develop
# 2. GitHub
gh repo create pdrangeid/llm-stack --private --source . --remote origin
git push -u origin main develop
# 3. registry
$EDITOR llm_stack_registry.yaml          # repo, purpose, interfaces, …
dev-standards registry add ~/develop/llm-stack --no-generate && dev-standards registry check
# 4. workspace (new)
$EDITOR workspace.yaml                    # name, description, repos_root, registry_dir, repos, graph, mcp, standards
dev-standards workspace new ~/workspaces/llm-infra --from workspace.yaml
install -m 600 ~/workspaces/infra-workspace/.env ~/workspaces/llm-infra/.env
dev-standards workspace check ~/workspaces/llm-infra
# 5. first session
cp .session/_template.md .session/YYYY-MM-DD-topic.md && $EDITOR … && session-lint .session/
```

Proposed CLI (see D1 to D5; adjust as the open questions are answered):

```
dev-standards project new NAME
    --base python|ops            [--modules infra-ops,…]
    --purpose "one sentence"     # registry purpose + README/AGENTS overview seed
    (--workspace PATH | --new-workspace PATH [--graph-from PATH])
    [--session-topic TOPIC]      # first session file id suffix (default: NAME-kickoff)
    [--package NAME]             # python base only; passed to setup-project.sh
    [--env-from PATH]            # new workspace only: copy that workspace's .env (D9)
    [--public] [--no-github] [--generate-registry]
    [--dry-run] [--yes] [--debug]
```

Each step checks first whether it is already done, so a re-run resumes:

| Step | Already done when | Action |
|---|---|---|
| github (first, D10) | `gh repo view OWNER/NAME` succeeds | `gh repo create OWNER/NAME --private` (empty) |
| scaffold | `repos_root/NAME/.git` exists with `AGENTS.md` | ops: native scaffold, then push `main` + `develop`. python: `setup-project.sh … <url>` |
| registry | hub link exists and `registry check` is clean | write `<name>_registry.yaml` from `--purpose`, commit, `registry add --no-generate` |
| workspace | repo is in `workspace.yaml` | existing: `add_repo` insert (D11), `render`, `check`, commit. new: write `workspace.yaml` from `project-templates/workspace.yaml.template`, `workspace new`, `.env` copy only with `--env-from` (D9) |
| session | `.session/<date>-<topic>.md` exists | copy `_template.md`, fill the frontmatter (workspace primary, repo secondary, `status: draft`), `session-lint` |

Final stderr line: `SUMMARY project=NAME base=… steps_done=… steps_skipped=… status=ok`.

## Instructions

1. Read `AGENTS.md`, `dev_standards/workspace/cli.py`, `dev_standards/registry/cli.py`,
   `scripts/setup-project.sh` (Phase 1 and 3.5) and `project-templates/workspace.yaml.template`.
   Branch `feature/project-new-command` off `develop`.
2. Design questions Q1–Q4 and Q6 are answered (D7–D11); Q5 (adopting existing files) is
   deferred and out of scope. Re-confirm D3–D6 (proposed) with the user before writing code.
3. Add a `project` Typer sub-app (`dev_standards/project/{cli,steps,ops_scaffold}.py`) and
   register it in `main.py`. Each step is a function returning `done | skipped | would-do`
   that never shells out in dry-run.
4. Workspace YAML edit per D11: a pure function `add_repo(text, name) -> str | None`
   (None = fall back to the snippet), unit-tested on the template, both live workspace.yaml
   shapes (including trailing-whitespace lines), flow style, and a missing `repos:` key.
5. Ops scaffold: generate the `base-ops.md` layout, an `AGENTS.md` header stub plus refresh
   (reuse refresh-dev-standards.sh with `DEV_STANDARDS_RAW=file://…`, D7),
   README with a Quick Start stub, ARCHITECTURE with the component table, and the
   `.gitignore` / `.env.example`. Commit on `main`, create `develop`.
6. GitHub, registry, workspace and session steps as in the table. Workspace YAML edits
   follow D11.
7. Tests (`tests/test_project_cli.py`): run end to end in `tmp_path` with `--no-github`
   and a fake `gh` on `PATH` for the github step; check idempotency, dry-run purity, and
   that the output passes `workspace check` and `session-lint`.
8. Docs: README Quick Start, ARCHITECTURE component table, and the AGENTS.md Next Steps
   (retire #9, update the "Python only" debt line). Consider an ADR if D1 or D2 changes
   how `setup-project.sh` is positioned.
9. Dogfood: run `--dry-run` for a throwaway name against `~/workspaces/llm-infra` and
   compare its plan with the manual llm-stack sequence above.

## Ledger

```yaml session-ledger
runs:
  - date: 2026-12-16
    surface: claude-code-ide@cranston-llm
    model: claude-opus-5-5
    summary: >-
      Built dev-standards project new (python + ops), the verified workspace.yaml
      insert, ops scaffold, ADR-0002; PROJECTS_DIR override in setup-project.sh;
      workspace new starts on main and leaves develop checked out. 241 tests;
      C1-C7 pass, including a dry run against ~/workspaces/llm-infra.
    commits: [dev-standards@cb7e947, dev-standards@02561d1]
outcome:
  status: met
  note: >-
    All nine session steps done and C1-C7 pass. Nothing pushed; merging
    feature/project-new-command is a human action. The llm-stack AGENTS.md
    damage (F5/T1) is left for a session in that repo.
decisions:
  - id: D1
    text: Build a reusable dev-standards command so every new project is bootstrapped the same way (repo, GitHub, registry, workspace, first session).
    status: accepted
    origin: user
  - id: D2
    text: New GitHub repos are private by default (a --public flag opts out), matching llm-stack and infra-dirthaven.
    status: accepted
    origin: carried
    carried_from: llm-infra/2026-12-16-llm-stack-bootstrap#D2
  - id: D3
    text: Implement as a Python Typer sub-app (`dev-standards project new`) that orchestrates the existing workspace and registry code in-process and calls setup-project.sh only for the python base.
    status: accepted
    origin: user
    adr: ADR-0002
  - id: D4
    text: The ops scaffold is native in this command rather than a --base ops branch in setup-project.sh, so the Bash script stays Python-only and Next Step 9 closes here.
    status: accepted
    origin: user
    adr: ADR-0002
  - id: D5
    text: The registry file is written from --purpose by default; LLM generation is opt-in (--generate-registry).
    status: accepted
    origin: user
  - id: D6
    text: Every step checks its done-state first, so a re-run resumes after a failure and a full re-run is a no-op.
    status: accepted
    origin: user
  - id: D7
    text: The ops scaffold reuses refresh-dev-standards.sh (subprocess, DEV_STANDARDS_RAW=file://<checkout>/claude) instead of porting the fragment fetch to Python.
    status: accepted
    origin: user
    answers: ["#Q1"]
  - id: D8
    text: project new supports both adding the repo to an existing workspace (--workspace) and creating a new one (--new-workspace).
    status: accepted
    origin: user
    answers: ["#Q3"]
  - id: D9
    text: For a new workspace with a graph, offer to copy .env from a sibling workspace the user names (install -m 600; contents never printed or logged). --yes does not imply consent; the copy needs explicit --env-from PATH.
    status: accepted
    origin: user
    answers: ["#Q4"]
  - id: D10
    text: The github step always runs first, for both bases. Verify OWNER/NAME exists with gh repo view, create it empty (private) if missing, then scaffold. setup-project.sh then always gets a real URL, and the ops scaffold pushes main and develop at the end.
    status: accepted
    origin: user
    answers: ["#Q6"]
  - id: D11
    text: >-
      Add a repo to an existing workspace.yaml by a line-anchored text insert: find the
      top-level `repos:` block, insert `  - name: X` (matching the existing item indent, no
      `role:`, since the registry purpose feeds the repo map) after its last item, and change
      nothing else. Verify before writing: PyYAML-parse old and new text and require that new
      equals old with only X appended to repos, then Pydantic-validate, then write
      atomically. On any mismatch (flow-style repos, unusual layout) write nothing and fall
      back to printing the snippet plus the render/check commands. Switch to ruamel.yaml
      round-trip once a second kind of workspace.yaml edit is needed (e.g. remove-repo,
      modules).
    status: accepted
    origin: user
    answers: ["#Q2"]
  - id: D12
    text: setup-project.sh reads PROJECTS_DIR from the environment (default stays ~/Projects); project new sets it to the workspace's repos_root so python repos land beside the others.
    status: accepted
    origin: user
  - id: D13
    text: workspace new initialises on main and creates develop after the first commit, so workspaces follow the base branch rules (resolves F2). Existing workspaces are not touched.
    status: accepted
    origin: user
  - id: D14
    text: The plan pass of a real run may make read-only gh queries (repo view, api user) so a finished project re-runs without a confirmation prompt; --dry-run makes none (C1).
    status: accepted
    origin: agent
  - id: D15
    text: Commits from project new land only on develop or feature/*; on any other branch the change is left uncommitted with a warning. Only the new repo is pushed; workspace commits stay local.
    status: accepted
    origin: agent
questions:
  - id: Q1
    text: Should the ops scaffold reuse refresh-dev-standards.sh (subprocess, DEV_STANDARDS_RAW=file://) or port the fragment fetch into Python (bases.py and workspace/fragments.py already do part of it)?
    status: resolved
    required_before: Instruction 4
  - id: Q2
    text: How should a repo be added to an existing workspace.yaml without losing its comments, given that PyYAML drops them? Options are ruamel.yaml (new dependency), a line-anchored insert under `repos:`, or printing the snippet for the user to paste.
    status: resolved
    required_before: Instruction 5
  - id: Q3
    text: Should the command also add the repo to an existing workspace, or only create new workspaces? (llm-stack only needed a new one.)
    status: resolved
  - id: Q4
    text: For a new workspace with a graph, should it offer to copy .env from a named sibling workspace (install -m 600, never printed), or only print the instruction?
    status: resolved
  - id: Q5
    text: Is adopting existing non-git files (move plus symlink back, as llm-stack did) worth a later --adopt step, or does it stay a manual runbook?
    status: deferred
  - id: Q6
    text: For the python base, setup-project.sh needs the remote before it runs. Should the github step run first for python and last for ops, or should setup-project.sh gain a --no-remote mode?
    status: resolved
    required_before: Instruction 5
findings:
  - id: F1
    kind: confirmation
    text: Running refresh-dev-standards.sh with DEV_STANDARDS_RAW=file://…/claude against a header-only AGENTS.md fully renders an ops repo and seeds .session/ (verified on llm-stack 2026-12-16).
  - id: F2
    kind: drift
    text: workspace new commits on git's default branch (master here), while the base standards name main/develop. Decide whether workspaces follow the branch rules.
  - id: F3
    kind: confirmation
    text: setup-project.sh never creates the GitHub repo; it only clones or adds an existing remote (lines 233-259).
  - id: F4
    kind: premise_invalid
    text: setup-project.sh hardcoded PROJECTS_DIR=~/Projects, while every live workspace.yaml has repos_root /home/llmadmin/develop, so delegating the python base as written would have put the repo outside the workspace. Fixed by D12.
  - id: F5
    kind: bug
    text: llm-stack/AGENTS.md has no ops base and no `## Project-Specific` heading since its first commit a9c472b (line 2 is a truncated `<!-- Do not edit above ## Project-Specific` comment), so refresh-dev-standards.sh would abort there. Refresh itself renders a header-only stub correctly (re-verified, F1 holds); the damage happened after the refresh. Not fixed here (other repo).
    refs: [T1]
  - id: F6
    kind: drift
    text: C4's wording (`repo create --private --source --remote origin`) predates D10. The implemented and tested sequence is `gh repo create OWNER/NAME --private` (empty), then the scaffold pushes main and develop.
  - id: F7
    kind: confirmation
    text: A registry file written from --purpose has no generated_from hash, so the next `registry refresh` regenerates it through the LLM. Documented as intended (README, AGENTS Technical Debt).
  - id: F8
    kind: confirmation
    text: C5 compared a real setup-project.sh run with a real `project new --base python` run (isolated HOME, --no-github). Trees match except the HOME-specific venv path in gitignored activate_env.sh and the coverage files setup-project.sh's own validation writes; the registry commit sits on develop.
checks:
  - id: C1
    text: --dry-run prints every step's plan and changes nothing (no files, no gh calls, no hub link)
    result: pass
  - id: C2
    text: End-to-end in tmp_path (ops base, new workspace, --no-github) yields a repo, hub link, workspace and session file that pass registry check, workspace check and session-lint
    result: pass
  - id: C3
    text: An immediate second run reports every step as skipped and exits 0
    result: pass
  - id: C4
    text: The github step with a fake gh issues `repo create --private --source --remote origin` and pushes main and develop
    result: pass
  - id: C5
    text: Python base still produces the same scaffold as setup-project.sh run directly
    result: pass
  - id: C6
    text: Full pytest suite and ruff pass
    command: uv run pytest && uv run ruff check .
    result: pass
  - id: C7
    text: Dogfood dry-run against ~/workspaces/llm-infra matches the manual llm-stack sequence
    result: pass
debt:
  - id: T1
    text: Repair llm-stack/AGENTS.md (restore the `## Project-Specific` heading and header comment, then refresh-dev-standards.sh) — see F5.
    scope: other_repo
    target_repo: llm-stack
  - id: T2
    text: The ops layout lives in both claude/base-src/ops.md and dev_standards/project/ops_scaffold.py with nothing checking they agree.
    scope: this_repo
  - id: T3
    text: The python path is tested against a fake setup-project.sh; the real comparison (C5) was manual. Fold into Next Step 5 (setup-project.sh tests).
    scope: this_repo
blockers: []
produced:
  - {kind: PythonModule, ref: dev_standards/project/cli.py, repo: dev-standards}
  - {kind: PythonModule, ref: dev_standards/project/steps.py, repo: dev-standards}
  - {kind: PythonModule, ref: dev_standards/project/ops_scaffold.py, repo: dev-standards}
  - {kind: PythonModule, ref: dev_standards/project/yaml_edit.py, repo: dev-standards}
  - {kind: ADR, ref: .session/specs/adr/0002-project-new-is-the-bootstrap-entry-point.md, repo: dev-standards}
```
