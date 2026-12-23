# Architecture: dev-standards

dev-standards is a scaffolding and standards repo. Its original deliverables are two bash
scripts plus modular `AGENTS.md` content (`claude/`); the `workspace` module adds a Python
CLI that scaffolds multi-repo Claude Code workspaces from the same fragment library, the
`registry` module generates per-repo registry files, `session_schema` defines and lints
the `.session/` file format (see ADR-0001), and `project new` chains all of them into one
bootstrap command (see ADR-0002). `standards/` holds the same rules as agent-neutral canonical
files, behind the compact bootstrap `AGENTS.md` (see ADR-0003).

## Overview

Standards live as markdown fragments in `claude/`: one base (`base.md` for Python, or
`base-<name>.md`, currently `base-ops.md`) plus `modules/*.md`. The bases are built from
`claude/base-src/` (`<name>.md` + the shared `common.md`) by `dev-standards bases build` and
committed, so the scripts can fetch one file per base. Two consumers compose them:

- **Shell scripts** (`setup-project.sh`, `refresh-dev-standards.sh`) `curl` the fragments from
  GitHub and write a project's `AGENTS.md` (auto-generated block above `## Project-Specific`).
- **`dev-standards workspace`** reads the same fragments from a local checkout and writes a
  workspace's `AGENTS.md` (marker-delimited generated regions; hand-written text preserved).

The two share content, not transport — core improvements reach workspaces on the next
`workspace render`, exactly as they reach projects on the next refresh.

## Data Flow (workspace)

```
workspace.yaml ──load/validate──▶ Workspace (pydantic)
                                       │
claude/base[-<name>].md ─┐             ▼
claude/modules/<m>.md ───┼─▶ compose ─▶ plan_render(ws, root) ──▶ {relpath: content}
claude/modules/workspace.md ┘         ▲   ▲   ▲                      │
adapters (each enabled agent) ────────┘   │   │                      ├─▶ apply_plan (generate, new)
existing files (read, to preserve) ───────┘   │                      └─▶ diff_plan  (generate --check)
.dev-standards-manifest.json (last generate) ─┘
```

`generate` and `generate --check` (also `workspace render` / `check`) are built on the same plan,
so a generate followed by a check cannot disagree, and a second generate is a no-op. An adapter
returns text, a `Link` or a `Script`; `release` says what stays of a file when its agent is turned
off. The manifest supplies the stale files and the cause of each difference (see ADR-0004).

## Data Flow (validate)

```
workspace.yaml ─▶ Workspace ─┐
files on disk ───────────────┼─▶ conformance/checks ─▶ CheckResult… ─▶ EnvironmentReport ─▶ text / JSON
plan_render + diff_plan ─────┤     (per agent)                          (overall is derived)
AgentAdapter.validate, spec ─┘
```

`validate` reuses the generate plan, so it cannot disagree with `generate --check`. Checks that
only one runtime needs live in that runtime's adapter. Text and JSON render the same models, which
carry stable ids for a later graph ingestion (see ADR-0005).

## Data Flow (bootstrap layout)

```
workspace.yaml (standards.layout: bootstrap)
      │ base, modules, graph
      ▼
standards/canonical/**, agent-specific/*  ──load_library (validate)──▶ select by scope/base/module
                                                                          │
        load_mode: bootstrap ──▶ AGENTS.bootstrap.md.j2 ──▶ AGENTS.md `standards` region
        load_mode: on-demand ──▶ docs/standards/<name>.md + one pointer row in AGENTS.md
```

Both layouts go through the same `plan_render`. A plan value of `None` means the file must not
exist: that is how a deselected standard is removed, and only files that start with the
generated marker are ever removed. `claude/` and `standards/` hold the same rules for now; `legacy.lock.yaml` and the `sources` coverage check keep them in step (see ADR-0003).

## Data Flow (project new)

```
cli.new ─▶ _build_options (validate args, resolve repos_root / hub / fragments)
        ─▶ plan pass:  every step with dry_run=True  ─▶ print plan ─▶ confirm outward steps
        ─▶ run pass:   step_github ─▶ step_scaffold ─▶ step_registry ─▶ step_workspace ─▶ step_session
                          gh            ops: native files     RepoEntry from    existing: add_repo text
                                         + refresh-dev-       --purpose, commit  insert, render, check
                                         standards.sh         link_repo,         new: create_workspace
                                        python:               write_rollup       (+ .env with --env-from)
                                         setup-project.sh
```

Each step returns `done | skipped | would-do | manual` and checks its own done-state first,
so the run pass after a failure resumes where it stopped. In a dry run `Runner.run` refuses
to start any process; the plan pass of a real run may make read-only `gh` queries.

## Data Flow (session files)

```
.session/<id>.md ──parse──▶ frontmatter ─safe_load─▶ SessionHeader ─┐
                    └────▶ ## Ledger fence ─safe_load─▶ SessionLedger ┼─▶ lint rules ─▶ LintIssue[]
models.py ──export──▶ schemas/*.v1.schema.json ──▶ external consumers (shape/enums only)
```

## Component Specifications

| Component | Responsibility | Key Logic |
|:---|:---|:---|
| `scripts/setup-project.sh` | Scaffold a new Python project | Fetch base + modules, write `AGENTS.md`, create `.session/`; `PROJECTS_DIR` overridable from the environment |
| `scripts/refresh-dev-standards.sh` | Update a project's `AGENTS.md` and `.session/` scaffold | Header's `base` / `base:<name>` picks the base file; split on `## Project-Specific`; legacy `claude.md` migration; templates fetched before any write, replaced if different; `index.md` / `archive/` created only if missing |
| `claude/` | Fragment library | Built `base.md` / `base-ops.md`, their `base-src/` sources, `modules/*.md`, session and ADR templates |
| `dev_standards/bases.py` | Build the bases | `base-src/<name>.md` + `common.md` → `base.md` (python) or `base-<name>.md`; `bases build` / `bases check`; `base_filename()` is the one name→file map (mirrored by the refresh script) |
| `dev_standards/main.py` | CLI entry point | Typer app; registers `generate`, `validate` and the `workspace`, `registry`, `bases`, `project` and `standards` sub-apps (`session-lint` / `session-schema` are separate console scripts) |
| `standards/` (repo root) | Canonical standards library | Agent-neutral Markdown + YAML frontmatter; `agent-specific/` for one runtime; Jinja2 bootstrap template |
| `standards/models.py` | Standard metadata schema | Pydantic `StandardMeta`: 4-tier `classification`, `load_mode`, `base`/`module` selection; bootstrap must be mandatory and have a `section`, on-demand needs `read_when` |
| `standards/library.py` | Load and lint the library | Folder vs. metadata, agent names in canonical text, tier markers, legacy coverage and hash lock |
| `standards/render.py` | Bootstrap renderer and size budget | Five-section body + `docs/standards/` files; warn > 18,000 bytes, fail >= 24,000 |
| `standards/cli.py` | `standards lint/size/lock` | Exit 1 on problems; plain `SUMMARY` log line |
| `workspace/models.py` | Validate `workspace.yaml` | Pydantic; absolute `repos_root`, optional `graph` (required when a Neo4j MCP server is listed), `standards.base` (default `python`), `standards.layout` (`full` \| `bootstrap`), `graph.database` (default `neo4j`) vs. informational `graph.profile`, `allow_writes` needs `read_only: false`, repo dirs exist, pinned MCP version; `KNOWN_SERVERS` env/tool contract |
| `workspace/fragments.py` | Compose standards | Resolve `claude/` (option → `$DEV_STANDARDS_CLAUDE_DIR` → checkout); selected base + modules; workspace rules (Graph access section only when `graph` is set) |
| `adapters/` | One module per agent runtime | `AdapterSpec` (native / emulated / unsupported, tested version, `run` or `docs` evidence); `render`, `gitignore`, `owns`, `release`, `validate`; `capability_gaps`; the agy launcher merges the user's permission lists |
| `conformance/models.py` | Report schema | `CheckStatus`, `CheckResult`, `EnvironmentReport` (unique check ids, derived `overall`), `ConformanceReport` envelope |
| `conformance/checks.py` | The checks | Declaration, runtime version, repos, `AGENTS.md`, standards, MCP, drift, capabilities, then the adapter's own; agent detection from verified env markers |
| `conformance/cli.py` | `validate` | Text / JSON output, exit codes, guarded `--out`; plain `SUMMARY` log line |
| `workspace/manifest.py` | `.dev-standards-manifest.json` | Relative paths + source hashes; paths outside the workspace rejected |
| `workspace/generate.py` | `generate [--agents] [--check]` | Shared by `workspace render/check`; `.mcp.json` portability, size budget, capability gaps; plain `SUMMARY` log line |
| `workspace/registry.py` | Repo descriptions | `<repo>_registry.yaml` then aggregate `registry.yaml`, field `purpose` |
| `workspace/render.py` | Desired-state engine | Plan without writes; marker-region merge; agent files from the adapters; stale files and drift causes from the manifest; `.session/` scaffold (templates owned, ADR index + archive create-only); plan → apply / diff; bootstrap layout adds `docs/standards/` and a create-only `docs/STATUS.md` |
| `workspace/cli.py` | `workspace new/render/check` | `new` validates first, then `create_workspace`: git init on `main`, render, commit, check out `develop` |
| `project/cli.py` | `project new` | Validates arguments; plan pass (dry run) then confirmation for GitHub / hub / existing-workspace changes (`--yes` skips); run pass stops at the first failed step; plain `SUMMARY` log line |
| `project/steps.py` | The five bootstrap steps | Done-state check first (D6); `Runner.run` never executes in a dry run; commits only on `develop` / `feature/*`; ops scaffold reuses `refresh-dev-standards.sh` with `DEV_STANDARDS_RAW=file://…` (D7); python delegates to `setup-project.sh` with `PROJECTS_DIR` |
| `project/ops_scaffold.py` | Ops repo file contents | `AGENTS.md` header stub + Project-Specific seed, README Quick Start, ARCHITECTURE component table (Component \| Host \| Responsibility), `.gitignore`, `.env.example` |
| `project/yaml_edit.py` | Add a repo to `workspace.yaml` | Line-anchored insert after the last `repos:` item; verified by parsing old and new (only the new repo may differ); `None` = fall back to printing the snippet (D11) |
| `registry/models.py` | Registry file schema | Pydantic `RepoEntry` (`repo`, `purpose` required); lenient list coercion; deterministic YAML |
| `registry/generate.py` | Produce one repo's registry file | Prompt on stdin to an LLM CLI run from an empty temp dir; validate before write; `generated_from` hash skips unchanged repos |
| `registry/hub.py` | Machine-local hub | One symlink per repo in `~/.repository_registry/`; generated `registry.yaml` rollup; conflict guards |
| `registry/cli.py` | `registry generate/add/refresh/rollup/check` | `refresh` continues past per-repo failures, exits 1 on any |
| `session_schema/models.py` | Session-file schema (source of truth) | Pydantic `SessionHeader` / `SessionLedger`; `extra="forbid"`; cross-field rules as model validators |
| `session_schema/parse.py` | Locate frontmatter + ledger | Fence-aware line scan (quoted examples ignored), then `yaml.safe_load`; `yaml.compose` for error line numbers |
| `session_schema/lint.py` | `validate_session` | Model errors + filename/id, ledger placement, status-vs-ledger rules, legacy warnings |
| `session_schema/export.py` | Published JSON Schemas | `model_json_schema()` + `$id` and a "necessary but not sufficient" description; drift-tested |
| `session_schema/cli.py` | `session-lint`, `session-schema export` | Separate console scripts; rich table plus a plain `SUMMARY` log line |

## Directory Structure

```
dev-standards/
├── dev_standards/
│   ├── main.py
│   ├── adapters/            # base (protocol), models, claude, agy, copilot
│   ├── workspace/           # models, fragments, registry (consumer), manifest, render, generate, cli
│   ├── conformance/         # models, checks, cli (`validate`)
│   ├── registry/            # models, generate, hub, cli (the producer side)
│   ├── standards/           # models, library, render, cli (canonical standards)
│   ├── project/             # cli, steps, ops_scaffold, yaml_edit (`project new`)
│   └── session_schema/      # models, parse, lint, export, cli
├── standards/               # canonical/{bootstrap,detailed}, agent-specific, templates, lock
├── schemas/                 # generated session JSON Schemas (committed, drift-tested)
├── claude/                  # fragment library (base, modules/, templates)
├── scripts/                 # setup-project.sh, refresh-dev-standards.sh
├── project-templates/       # pyproject / config / ARCHITECTURE / workspace.yaml templates
├── docs/
│   ├── usage_instructions.md
│   └── registry-schema.md
└── tests/                   # workspace, registry and session-schema tests; fixtures/sessions/
```
