# dev-standards

Coding-agent standards for the graph analytics ecosystem, and the tools that put them into
repos and workspaces. Provides:

- **`dev-standards project new`** — one command from nothing to a pushed, registered repo in a workspace with a first session file (Python or ops base)
- **`setup-project.sh`** — scaffold a new Python project (repo, venv, structure, `AGENTS.md`)
- **`dev-standards generate`** — compile the standards into a repo or a workspace, or check it for drift
- **`dev-standards migrate`** — move a repo from the old inline `AGENTS.md` to the compact layout
- **`dev-standards validate`** — check that a repo or workspace is set up for the agent using it
- **`standards/`** — the rules themselves, agent-neutral, one file per topic
- **`refresh-dev-standards.sh`** — legacy: refresh a repo that has not been migrated yet
- **`project-templates/`** — reusable config and architecture stubs

---

## Recommended Setup (One-Time)

Clone this repo and install its commands once per machine. The install is editable, so
`git pull` is all an update takes:

```sh
git clone https://github.com/pdrangeid/dev-standards.git ~/develop/dev-standards
uv tool install --editable ~/develop/dev-standards
```

---

## Bootstrapping a New Project (`project new`)

`dev-standards project new` takes a new project from nothing to a repo that is pushed to
GitHub, registered in the hub, part of a workspace, and has a draft first session file. It
is the recommended way to start a project; the sections below describe the pieces it chains.

```sh
# Preferred: an ops repo added to an existing workspace
uv run dev-standards project new llm-stack --base ops --modules infra-ops \
    --purpose "Local LLM serving on cranston-llm." \
    --workspace ~/workspaces/llm-infra --dry-run        # show the plan, change nothing
uv run dev-standards project new llm-stack --base ops --modules infra-ops \
    --purpose "Local LLM serving on cranston-llm." \
    --workspace ~/workspaces/llm-infra

# A python repo in a new workspace that shares a sibling's graph and credentials
uv run dev-standards project new graph-tool --base python --modules neo4j \
    --purpose "Export X as a property graph." \
    --new-workspace ~/workspaces/graph-tool \
    --graph-from ~/workspaces/lifeos-jobs --env-from ~/workspaces/lifeos-jobs

# Fallback (venv activated)
dev-standards project new graph-tool --base python --purpose "..." --workspace ~/workspaces/x
```

It runs five steps in order. Each checks first whether its work is already done, so after
a failure you fix the cause and run the same command again; a finished project re-runs as a
no-op.

| Step | Skipped when | Otherwise |
|---|---|---|
| github | `gh repo view OWNER/NAME` succeeds | `gh repo create OWNER/NAME --private` (empty; `--public` to opt out) |
| scaffold | `<repos_root>/NAME` has `.git` and `AGENTS.md` | **ops**: native scaffold (`repo-standards.yaml`, then the same code as `generate`; README / ARCHITECTURE stubs, `.gitignore`, `.env.example`), commit on `main`, `develop` created, both pushed. **python**: `setup-project.sh` with `PROJECTS_DIR=<repos_root>` |
| registry | the hub link exists and the file is valid | write `<name>_registry.yaml` from `--purpose` (`--generate-registry` uses the LLM), commit and push on `develop`, link it into the hub, rebuild the rollup |
| workspace | the repo is already in `workspace.yaml` | **existing**: insert `- name: NAME` under `repos:` keeping every comment, render, check, commit. **new**: write `workspace.yaml`, `workspace new`, copy `.env` only with `--env-from` |
| session | `.session/*-<topic>.md` exists in the workspace | copy the workspace's `_template.md` to `<today>-NAME-kickoff.md` (`--session-topic` to change), fill the frontmatter (workspace primary, repo secondary, `draft`), `session-lint`, commit |

Notes:

- Before a step changes anything outside the new repo (GitHub, the registry hub, an
  existing workspace) the command prints the plan and asks. `--yes` skips the question;
  without a terminal and without `--yes` it stops. `--dry-run` runs no commands at all,
  not even `gh repo view`.
- Commits into the repo and the workspace happen only on `develop` or a `feature/*` branch.
  On any other branch the change is left in the working tree with a warning. Only the new
  repo is pushed; workspace commits stay local.
- If `workspace.yaml` has an unusual layout (flow-style `repos: [...]`, comments between
  items), nothing is written: the command prints the line to add plus the render/check
  commands and ends with `status=partial`.
- `.env` contents are never printed or logged. `--yes` does not copy credentials; only
  `--env-from PATH` does (mode 600).
- The GitHub owner is `--owner`, else `$DEV_STANDARDS_GITHUB_OWNER`, else `gh`'s login.
  `repos_root` comes from the target workspace, else `--repos-root`, else `--graph-from`'s,
  else the folder that holds this checkout.
- A registry file written from `--purpose` has no `generated_from` hash, so the next weekly
  `registry refresh` replaces it with an LLM-generated entry from the repo's docs.
- Adopting existing files into the new repo is out of scope: the target folder must not
  exist or be empty.

The last stderr line is a plain summary for log readers:
`SUMMARY project=NAME base=ops steps_done=4 steps_skipped=1 steps_would_do=0 steps_manual=0 status=ok`
(`status` is `ok`, `partial`, `dry_run`, `aborted` or `failed`).

---

## Scaffolding a New Project

```sh
scripts/setup-project.sh <project-name> <package_name> <repo_url> ["Description"] [--modules <list>] [--feature <branch>] [--dry-run]
```

**Example — interactive module selection:**
```sh
scripts/setup-project.sh datasource-graph-analyzer datasource_graph_analyzer \
    https://github.com/pdrangeid/datasource-graph-analyzer.git \
    "Analyze and export data warehouse metadata as a property graph."
```

**Example — non-interactive with modules pre-selected:**
```sh
scripts/setup-project.sh my-project my_project https://github.com/pdrangeid/my-project.git \
    "Description here." --modules neo4j,manifest-analyzer
```

**Example — scaffold + create a feature branch:**
```sh
scripts/setup-project.sh my-project my_project https://github.com/pdrangeid/my-project.git \
    --modules neo4j --feature schema-mapper
```

### Available Modules

When prompted (or via `--modules`), select which standards modules apply to your project:

| Module key | What it covers |
|:---|:---|
| `neo4j` | Cypher conventions, MERGE/ON CREATE patterns, node labels, relationship vocabulary |
| `manifest-analyzer` | Manifest-first philosophy, URI convention, UnresolvedAsset, TypeMapper, DataSampler |
| `live-exporter` | Strategic Exporter — driver management, amplifier payload, GraphSchema, Lesson logging |
| `ast-analyzer` | Codebase Graph Analyzer — two-pass parse, entity IDs, `has_label()`, `safe_primitive()` |
| `llm` | Two-pass LLM pipeline design, chunking discipline, config conventions for LLM calls |
| `infra-ops` | Live hosts and networks: ask-before-change, sudo limits, lockout prevention, backups, DNS / Pi-hole, verification (use with the `ops` base) |

The script writes the selection to the project's `repo-standards.yaml` and runs
`dev-standards generate` (see [Standards in a Repo](#standards-in-a-repo)). It uses the checkout
it is part of, so it cannot be downloaded and run on its own.

### What Gets Created

The project goes in `~/Projects/<project-name>` unless `PROJECTS_DIR` is set in the
environment (`project new` sets it to the workspace's `repos_root`). The venv goes in
`~/python-venvs/<package>_env`.

```
<project-name>/
├── pyproject.toml           # Python >= 3.11, black, ruff, pytest-cov configured
├── README.md
├── ARCHITECTURE.md          # Structured stub
├── .gitignore
├── .env.example
├── activate_env.sh          # Source to activate the uv venv
├── repo-standards.yaml      # Which base, modules and agents this repo uses
├── AGENTS.md                # Generated standards + your Project-Specific section
├── CLAUDE.md                # Bridge — `@AGENTS.md` import
├── .dev-standards-manifest.json
├── .claude/settings.json    # Pre-approves `dev-standards validate`
├── .session/                # Session template, ADR scaffold, Review Log archive
├── config/
│   └── config.yaml
├── docs/
│   ├── usage_instructions.md
│   ├── STATUS.md            # Next Steps and Technical Debt
│   └── standards/           # Generated: detailed standards, read on demand
├── <package_name>/
│   ├── __init__.py
│   └── main.py              # typer app + rich console + --debug flag
├── output/
│   └── .gitkeep             # gitignored output dir, tracked stub
└── tests/
    └── __init__.py
```

A virtual environment is created at `~/python-venvs/<package_name>_env` and dev
dependencies are installed in editable mode.

---

## Standards in a Repo

A repo says what it needs in `repo-standards.yaml` at its root:

```yaml
name: my-repo
description: One line for the top of AGENTS.md.
standards:
  base: python          # python (default) | ops — shell scripts, host / network config, runbooks
  modules: [neo4j]
  exclude:              # optional; drops a standard, whatever selected it
    - {standard: std-ops-shell, reason: One vendored script that is never edited here}
agents:
  enabled: [claude]     # default; also agy, copilot
```

```sh
dev-standards generate            # after editing it, or after a dev-standards update
dev-standards generate --check    # report drift and its cause, write nothing; exit 1 on drift
dev-standards validate            # is this repo set up for the agent I am using?
```

The repo's tracked files select standards too: each standard has a `trigger` (paths, imports, shebangs or
dependencies), and a repo with a `.cypher` file gets the Neo4j standard without the module. `generate --check` names the
file that brought a new standard in, and `dev-standards standards triggers <repo>` previews it. A workspace only follows
its config.

| File | Content | Yours to edit? |
|---|---|---|
| `AGENTS.md` | Compact rules every session loads, pointers to the rest, then `## Project-Specific` | Only outside the `<!-- BEGIN/END GENERATED: name -->` regions |
| `docs/standards/*.md` | Detailed standards for the base, the modules and the repo's files, read on demand | No; removed when no longer selected |
| `docs/STATUS.md` | Next Steps and Technical Debt | Yes; created if missing |
| `.session/archive/review-log-<year>.md` | Review Log, appended directly | Yes |
| `CLAUDE.md` | The `@AGENTS.md` import | Yes; only that line is ensured |
| `.claude/settings.json` | Your settings, plus the approval for `dev-standards validate` | Yes; merged |
| `.session/_template.md`, `.session/specs/adr/_template.md` | Canonical copies | No |
| `.dev-standards-manifest.json` | Managed files, source hashes and output hashes; commit it | No |

`AGENTS.md` has a size budget, because Antigravity cuts a rule file off at 24,000 bytes: above
18,000 `generate` warns, at 24,000 it exits 1. Move long hand-written notes to `docs/` and link
to them. This is the same engine and the same rules that workspaces use; a repo just gets no MCP
config, repo map, launcher or `.code-workspace`, and its own `.mcp.json` is never touched.

### Migrating a repo from the old layout

A repo whose `AGENTS.md` starts with `<!-- AUTO-GENERATED: base + modules[...] -->` has every rule
inline. Move it with:

```sh
dev-standards migrate --dry-run   # what would move, and the new size
dev-standards migrate             # needs a clean git tree; commits nothing
```

It writes `repo-standards.yaml` from the header, moves `### Next Steps` and `### Technical Debt` to
`docs/STATUS.md` and dated Review Log entries to `.session/archive/`, word for word, keeps
the rest of `## Project-Specific`, and runs `generate`. If anything is in the way it stops before
writing. A repo that is still too big afterwards is migrated, but the command lists its biggest
sections and exits 1.

If `AGENTS.md` is still too large after migration, commit the migration, then ask an LLM to
suggest what to move. Sample prompt:

```text
AGENTS.md is too large. Get it under 18,000 bytes by trimming only
## Project-Specific; don't touch the GENERATED regions.

- Keep short rules that every session needs.
- Move reference detail word for word: design and data flow to ARCHITECTURE.md,
  the rest to docs/<topic>.md. Don't summarize or drop anything.
- If the target already covers it, or the text contradicts the code, list it
  for me instead of merging or deleting it.
- Replace each moved section with one line: "Before changing X, read docs/Y.md".
- If a moved section contains a must-follow rule, keep that rule in AGENTS.md too.

Show me the plan (section, size, destination) before editing. Afterwards, check that
no text was lost, run `dev-standards generate --check` and `dev-standards validate`,
and commit on a feature branch.
```

### Repos that are not migrated yet

`scripts/refresh-dev-standards.sh` still works on them, including the older `claude.md` files. Its
rules are frozen at the git tag `legacy-claude-v1` and get no updates (see
[ADR-0006](.session/specs/adr/0006-one-compact-layout-for-repos-and-workspaces.md)). It refuses to run
in a repo that has `repo-standards.yaml`.

---

## Multi-Repo Workspaces

A **workspace** is a git-initialized folder (no remote needed) that lets one Claude Code
session work across several repos with shared graph access and one session protocol. It is
generated from a single `workspace.yaml`; nothing else is hand-maintained.

```sh
# Preferred
uv run dev-standards workspace new ~/workspaces/my-effort --from workspace.yaml
uv run dev-standards generate ~/workspaces/my-effort           # after editing workspace.yaml
uv run dev-standards generate ~/workspaces/my-effort --check   # report drift, write nothing

# Fallback (venv activated)
dev-standards generate ~/workspaces/my-effort --check
```

`workspace render` and `workspace check` still work and do exactly the same as `generate` and
`generate --check`.

The commands need a dev-standards checkout installed editable
(`uv pip install -e .[dev]`) because the workspace `AGENTS.md` is composed from the local
`standards/` folder. Point elsewhere with `--standards-dir` or `DEV_STANDARDS_DIR`.

### Creating a workspace

1. Copy [project-templates/workspace.yaml.template](project-templates/workspace.yaml.template)
   somewhere and edit it: `repos_root` (absolute, no `~`), the `repos` list, the `graph`
   section, the MCP server, and `standards` (`base: python` by default, or `base: ops` for a
   shell / config / network workspace, plus `modules`). `graph` is optional: leave it out
   (and list no Neo4j server) and the workspace gets no Graph access rules.
   `graph.database` is the Neo4j database the MCP server opens
   (default `neo4j`, the only one on Community Edition); a lifeos-neo4j profile name such as
   `lifeos-kg` goes in `graph.profile`, which only appears in the rules text.
2. `dev-standards workspace new <path> --from workspace.yaml` validates the yaml (every repo
   directory must exist), then creates the folder, runs `git init` on `main`, renders
   everything (including the `.session/` scaffold), makes the first commit, and checks out a
   new `develop` branch (`--no-commit` skips the commit and the branch).
3. Copy `.env.example` to `.env` and fill in the Neo4j credentials. `.env` is gitignored.
4. Start Claude Code in the workspace folder. `.mcp.json` launches the pinned Neo4j MCP server
   with `NEO4J_MCP_READ_ONLY=true`, and `.claude/settings.json` denies its `write-cypher` tool.
   A workspace that needs ad-hoc writes sets `graph.read_only: false` and
   `graph.allow_writes: true`, which drops the deny rule and changes the rules text.

If something only works after hand-editing a generated file, put the change in
`workspace.yaml` instead (`repos`, `graph`, or a server's `env:`), or it will be lost on the
next render. Connection details (`NEO4J_MCP_URI`, `_USERNAME`, `_PASSWORD`) belong in `.env`.

### Adding a repo

For a new repo, `dev-standards project new NAME ... --workspace <path>` does this for you
(see [Bootstrapping a New Project](#bootstrapping-a-new-project-project-new)). For an
existing repo, edit `workspace.yaml` (add an entry under `repos:`), then run
`dev-standards workspace render`.
The repo map in `AGENTS.md` and `permissions.additionalDirectories` in
`.claude/settings.local.json` update; nothing else needs touching. `check` exits non-zero
when the rendered files have drifted from the yaml, so it is safe to run in CI or by hand.

### What is safe to hand-edit

| File | Ownership | Hand-editing |
|---|---|---|
| `workspace.yaml` | You (source of truth, committed) | Yes — then `render` |
| `AGENTS.md` | Marker regions generated; rest is yours | Only **outside** `<!-- BEGIN/END GENERATED: name -->` regions (e.g. `## Notes`); edits inside regions are overwritten |
| `CLAUDE.md`, `.mcp.json`, `.env.example` | Fully generated, overwritten every render | No — change `workspace.yaml` |
| `.claude/settings.json` | Merged | Yes — only `enableAllProjectMcpServers`, this workspace's MCP write-tool deny entries and the `dev-standards validate` allow entries are managed; other keys and rules survive |
| `.claude/settings.local.json` | Merged (gitignored, machine-specific) | Yes — only `permissions.additionalDirectories` is replaced; other keys survive |
| `.dev-standards-manifest.json` | Generated, committed; records source and output hashes | No |
| `.gitignore` | Required lines appended if missing | Yes — nothing is removed |
| `.session/_template.md`, `.session/specs/adr/_template.md` | Generated from `standards/templates/` | No — canonical copies, replaced on render |
| `.session/specs/adr/index.md`, `.session/archive/` | Created if missing | Yes — never overwritten |
| `.session/YYYY-MM-DD-*.md`, ADRs | Yours | Yes — render never touches session files |
| `.env` | Yours (gitignored, holds credentials) | Yes |

The hand-written `## Notes` section at the end of `AGENTS.md` plays the role that
`## Project-Specific` plays in a repo. Next Steps and Technical Debt go in `docs/STATUS.md`, and
the Review Log in `.session/archive/review-log-<year>.md`.

`AGENTS.md` uses these regions: `header`, `standards` (from `standards/`) and `repo-map`. Each repo's
`role` in the map comes from its registry YAML `purpose` (when `registry_dir` is set), else
the `role` field in `workspace.yaml`. If a region's markers are damaged, `generate` refuses to
write rather than guess.

Workspaces made before 2026-12-23 may have the old full layout. Their next `generate` replaces the
generated regions with the compact ones and keeps `## Notes`; move the Next Steps, Technical
Debt and Review Log out of it by hand. An explicit `layout: full` is now an error.

`.mcp.json` embeds the absolute workspace path (for `--env-file`), so it changes when the
workspace is re-rendered on another machine — commit the result or leave it, as you prefer.

### Agent flavors (`generate`)

`workspace.yaml` says which agents the workspace is for. Only their files are generated:

```yaml
agents:
  enabled: [claude, agy, copilot]   # default: [claude]
  agy:
    mcp_write_policy: ask           # ask | deny; writes are always denied without graph.allow_writes
  copilot:
    emit_code_workspace: true       # <name>.code-workspace with the sibling repos
    emit_vscode_mcp_shim: false     # .vscode/mcp.json for older VS Code
    emit_instructions_pointer: false

capabilities:                       # what this workspace needs; gaps are reported, not fatal
  permission_enforcement: {required: true}
```

| Agent | Files |
|---|---|
| all | `AGENTS.md`, `docs/standards/`, `.mcp.json` |
| `claude` | `CLAUDE.md`, `.claude/settings.json`, `.claude/settings.local.json` |
| `agy` | `.agents/plugins/workspace-mcp/` (its `mcp_config.json` links to `.mcp.json`), `.agents/agy/launch.sh`, `.agents/agy/settings.json` |
| `copilot` | `<name>.code-workspace`, optionally `.vscode/mcp.json` and `.github/copilot-instructions.md` |

- **Start agy with `.agents/agy/launch.sh`.** It mounts the sibling repos and, for that session,
  adds the MCP write policy and the approved startup check to your own permission rules. agy has
  no workspace permission file, so a plain `agy` skips all of that. Your global agy settings are
  read, never changed; to put the rules there yourself, copy them from
  `.agents/agy/settings.json`. agy names the server `workspace-mcp_<server>` in rules.
- **Copilot cannot be denied an MCP tool from a workspace file.** Set `graph.read_only: true`
  when writes must be impossible.
- `--agents copilot` (or `claude,agy`) replaces `agents.enabled` for one run. It leaves the files
  of the other enabled agents alone.
- When you remove an agent from `enabled`, the next `generate` deletes its files, and takes only
  our own keys out of JSON files you share with it. `--check` lists them as `stale` first.
- `--check` never writes. It exits 1 on drift and names the canonical source that caused it.
- `.dev-standards-manifest.json` records the managed files, source hashes and output hashes.
  Commit it.
- Files with machine-specific paths are gitignored, so run `generate` once in a fresh clone.
- An `AGENTS.md` of 24,000 bytes or more is an error, above 18,000 a warning.
- In a single repo `agy` and `copilot` need no files of their own: both read `AGENTS.md`.

Each agent is one adapter in `dev_standards/adapters/`, with its capabilities pinned to a tested
version. See ADR-0004.

### Is this environment really set up? (`validate`)

`generate --check` compares files. `validate` also asks whether the agent you are using can work
with them: is it enabled, does its plugin load, are the MCP command and credentials there, do your
own global rules fit, and what can the runtime not do?

```sh
dev-standards validate                      # the agent it runs in, else every enabled one
dev-standards validate --agent agy          # one agent (claude, agy, copilot)
dev-standards validate --strict             # CI: exit 1 on WARN too
dev-standards validate --format json --out report.json
```

| Status | Meaning | Exit 1 |
|---|---|---|
| `PASS` | Checked and fine | |
| `WARN` | Partial setup, drift, or something the runtime does not support | with `--strict` |
| `FAIL` | Required configuration is missing or invalid | always |
| `UNKNOWN` | Nothing can verify it, e.g. whether the agent loaded `AGENTS.md` | with `--fail-on-unknown` |

Any `FAIL` makes the result `NON-CONFORMANT`; any `WARN` or `UNKNOWN` makes it `PARTIALLY
CONFORMANT`. That is the normal best result, because whether instructions were loaded is always
`UNKNOWN` to a tool. `AGENTS.md` tells the agent to run `validate` at
the start of a session, confirm that point itself, and report gaps before its first change.

- **Install the command once per machine,** so that agents find it:
  `uv tool install --editable ~/develop/dev-standards`.
- `generate` pre-approves `dev-standards validate` in `.claude/settings.json` and in the agy
  launcher's settings. No other command is approved.
- `validate` changes nothing in the folder. `--out` accepts only a `.json` path and replaces
  only an earlier report. MCP servers are not started, and secret values are never read out.
- Claude Code and agy are detected from the variables they set. Copilot needs `--agent copilot`.

---

## Repo Registry

Each repo describes itself in a small git-tracked file, `<repo_with_underscores>_registry.yaml`,
at its root (`purpose`, `interfaces`, `contracts`, `integration_points`, `model_prefs`). A
machine-local **hub**, `~/.repository_registry/`, holds one symlink per repo plus a generated
rollup, so every repo's registry is discoverable from one place without moving the file out of
that repo's git history. The workspace repo-map reads `purpose` from it. The full schema is in
[docs/registry-schema.md](docs/registry-schema.md).

```sh
# Preferred
uv run dev-standards registry add ~/develop/my-repo      # generate its file, link it, rebuild rollup
uv run dev-standards registry generate ~/develop/my-repo # regenerate one repo's file on demand
uv run dev-standards registry refresh                    # regenerate every linked repo, then the rollup
uv run dev-standards registry check                      # validate the hub; exit 1 on problems

# Fallback (venv activated)
dev-standards registry refresh --debug
```

Point a workspace at the hub with `registry_dir: /home/YOUR_USERNAME/.repository_registry` in
`workspace.yaml` (absolute path; `~` is rejected on purpose).

Ad hoc tools that want the whole ecosystem at once (for example a Mermaid flowchart script)
should read the hub's generated `~/.repository_registry/registry.yaml` instead of a hand-appended file.

### How generation works

- **An LLM describes the repo; it never edits files.** `generate` sends the repo's `README.md`,
  `ARCHITECTURE.md`, `AGENTS.md` (or legacy `claude.md`), `pyproject.toml` and
  `docs/usage_instructions.md` to an LLM command on stdin, validates the reply against the schema,
  and only then writes. A failed or malformed reply never touches an existing file.
- **Overwrite, never append.** Re-running replaces the repo's single file.
- **No-op when nothing changed.** The file records `generated_from`, a hash of the source docs and
  the prompt version. If it still matches, the LLM is not called and nothing is written, so
  `refresh` is cheap and a second run produces no diff. `--force` regenerates anyway. A hand edit
  survives until one of the source docs changes.
- **LLM command.** Default `claude -p`. Override with `--llm-cmd` or
  `$DEV_STANDARDS_REGISTRY_LLM_CMD` — any CLI that reads a prompt on stdin and prints the answer,
  e.g. `gemini --skip-trust -p "Respond to the request above."`. It runs from an empty temp
  directory, never from the repo, so repo-local tool config is not loaded.
- **Hub location.** `~/.repository_registry/`, or `--hub` / `$DEV_STANDARDS_REGISTRY_HUB`. The hub
  is machine-local and never git-tracked; `registry add` is how a repo joins it, and the linked
  repos are what `refresh` iterates.

### Cadence

**Weekly `dev-standards registry refresh` is the source of truth**; `generate` / `add` are
available on demand but nothing requires running them at session close. Because unchanged repos
are skipped without an LLM call, a weekly run only pays for repos whose docs changed. `refresh`
keeps going if one repo fails, reports the failures, and exits 1 so a scheduler can alert.

This repo documents the schedule but does not install it. When you schedule it, run it under the
`run_uv_script.sh` wrapper so its log carries the `>>> Executing` / `<<< Finished rc=` markers the
Logging Contract requires; `refresh` emits the plain `SUMMARY action=refresh ...` line that
contract asks for alongside its console output.

---

## Refresh Check

`dev-standards refresh check` answers "which of my folders are behind the standards?" without
writing anything. It reads a machine-local **managed list**, `managed.yaml` in the registry hub
(`--managed` overrides; the list is never committed), naming one or more repos or workspaces:

```yaml
schema_version: 1
targets:
  - {path: ~/develop/my-repo}
  - {path: ~/workspaces/my-effort, enabled: false}
```

Each target gets an outcome and a reason: `CURRENT` (nothing to do), `STALE` (n files to
refresh), `REVIEW_REQUIRED` (a generated file was edited by hand, or has no recorded hash and
the render would not keep the user's part), `SKIPPED` (disabled, missing, detached HEAD, dirty
tree, not level with `origin/develop`, …) or `FAILED`. The dev-standards checkout that holds the
standards is checked last, so a later writing command can commit to it without moving the
standards under the other targets mid-run. Exit code is 1 unless every target is current,
updated or disabled; a plain `SUMMARY action=refresh-check …` log line accompanies the table.
The result is stored for `refresh report` (see below); nothing else is written.

---

## Refresh Run

`dev-standards refresh run` takes the same managed list and acts on it: it first prints the
`refresh check` plan, then refreshes every `STALE` target — writing the generated files,
committing them with `chore: refresh generated standards`, and pushing a repo's `develop` to
`origin`. Every other target is only reported. It asks before writing unless `--yes` is given;
`--dry-run` prints the plan and writes nothing.

What it never does: write to a target that is not `STALE`, commit a file the refresh did not
write (git-ignored files, such as the `agy` adapter's, stay out), push a workspace, push any
branch but `develop`, or force, stash, reset, switch, checkout, restore, clean, pull or fetch
anything. A target that fails mid-way is reported `FAILED` with what was already done — a
commit that exists but was not pushed is kept — and the run goes on; nothing is undone or
retried, and the next run skips such a folder with a reason. Exit code is 2 when the run cannot
start or the dev-standards checkout is not ready; a plain `SUMMARY action=refresh-run …` log
line accompanies the result. The final report is stored for `refresh report`, even when
nothing was stale.

---

## Refresh Report

`dev-standards refresh check` and `refresh run` store the last result of each in a
machine-local `refresh-report.json`, in the folder of the managed list that was used (never
inside a target): the last check, the last run, and per target when it was last seen and last
up to date. A file that cannot be read or is invalid is kept aside as
`refresh-report.json.bad` and the next save starts over.

`dev-standards refresh report` shows it: the last table of each command plus one line per
target with its last up-to-date time. `--format json` prints the stored file itself, so it can
be piped. It looks at no target and not at the managed list itself, only at the stored file,
so it also works when the list is broken or gone. Exit code is 2 when no refresh has been
recorded yet or the file is unreadable; a plain `SUMMARY action=refresh-report …` log line
accompanies the text output.

---

## Session Files and `session-lint`

Every `.session/YYYY-MM-DD-topic.md` file carries YAML frontmatter (`schema_version: 1`, `id`,
`title`, `status`, `created`, `repos`, `branch`, `links`) and one `## Ledger` section holding a
single ` ```yaml session-ledger ` block: `runs`, `outcome`, `decisions`, `questions`,
`findings`, `checks`, `debt`, `blockers`, `produced`. The template is
[standards/templates/session-template.md](standards/templates/session-template.md); the rules (item IDs, qualified
cross-file refs, links pointing backward in time) are in
[session-management.md](standards/canonical/detailed/session-management.md), and the rationale is
[ADR-0001](.session/specs/adr/0001-governed-graph-extractable-session-files.md).

```sh
# From any repo (preferred) — exit 1 on any error
uvx --from git+https://github.com/pdrangeid/dev-standards@develop session-lint .session/

# No GitHub access: a local checkout
uvx --from ~/develop/dev-standards session-lint .session/

# Inside this repo
uv run session-lint .session/ --strict --format json
uv run session-schema export --out schemas/   # regenerate the JSON Schemas after a model change
```

- A directory is linted recursively (`*.md`), skipping `_template.md`, `specs/` and `archive/`.
- Files with no frontmatter, or with older frontmatter lacking `schema_version`, are **legacy**:
  reported as `info`, or as errors with `--strict`.
- Warnings (a leftover `Status:` line, the old "Decisions Made This Session" heading, `active`
  with no runs) never fail the run.
- The Pydantic models in `dev_standards/session_schema/models.py` are the source of truth.
  `schemas/session-header.v1.schema.json` and `schemas/session-ledger.v1.schema.json` are
  generated from them and committed; a test fails if they drift. External consumers (e.g.
  `codebase-graph-analyzer`) validate against those files, but the JSON Schema captures shape
  and enums only — cross-field rules are enforced by `session-lint` alone.

---

## Canonical Standards (`standards/`)

Each file in `standards/canonical/` states what must hold, without naming any agent runtime.
Runtime-specific rules go in `standards/agent-specific/`. The YAML frontmatter is validated by
a Pydantic model (`dev_standards/standards/models.py`):

| Key | Meaning |
|---|---|
| `id`, `title`, `summary`, `order` | Identity (`std-…`), one-line summary, sort order |
| `classification` | `mandatory`, `recommended`, `optional` or `agent-specific`. A rule or heading that differs from its file ends in `_(recommended)_` or `_(optional)_` |
| `load_mode` | `bootstrap` (compiled into `AGENTS.md`; must be mandatory) or `on-demand` |
| `applies_to` | `code`, `workspace` |
| `base` / `module` | Only for that base or module; neither means everyone |
| `section` / `read_when` | Bootstrap: its `AGENTS.md` section. On-demand: completes "Read before …" |

```sh
# Preferred
uv run dev-standards standards lint                  # schema, agent neutrality, tier markers, rules.yaml
uv run dev-standards standards size path/to/AGENTS.md  # warn > 18,000 bytes, exit 1 at >= 24,000

# Fallback (venv activated)
python -m dev_standards.main standards lint
```

A changed rule reaches a repo or workspace on its next `dev-standards generate`; until then
`generate --check` there reports the drift and names the changed standard.

---

## Repository Structure

```
dev-standards/
├── dev_standards/
│   ├── main.py              # typer app; generate, migrate, validate and the sub-apps
│   ├── standards/           # `dev-standards standards` lint / size; bootstrap renderer
│   ├── adapters/            # one module per agent runtime (claude, agy, copilot)
│   ├── workspace/           # `dev-standards generate` / `migrate`; `workspace` new / render / check
│   ├── conformance/         # `dev-standards validate`
│   ├── registry/            # `dev-standards registry` generate / add / refresh / rollup / check
│   ├── project/             # `dev-standards project new` (bootstrap a repo into a workspace)
│   └── session_schema/      # `session-lint` and `session-schema export`
├── standards/
│   ├── canonical/bootstrap/ # Rules compiled into the bootstrap AGENTS.md
│   ├── canonical/detailed/  # Standards copied to docs/standards/ and read on demand
│   ├── agent-specific/      # Rules for one agent runtime
│   └── templates/           # AGENTS.bootstrap.md.j2, session and ADR templates
├── schemas/                 # generated session-{header,ledger}.v1.schema.json (committed)
├── docs/
│   ├── registry-schema.md   # the registry file contract
│   ├── dev-notes.md         # detail behind the rules in AGENTS.md
│   ├── STATUS.md            # Next Steps and Technical Debt
│   └── standards/           # generated for this repo — edit standards/ instead
├── scripts/
│   ├── setup-project.sh          # New project scaffolding
│   └── refresh-dev-standards.sh  # Legacy: refresh a repo that is not migrated yet
└── project-templates/
    ├── pyproject.toml.template
    ├── config.yaml.template
    ├── workspace.yaml.template
    └── ARCHITECTURE.md.template
```

---

## License

MIT
