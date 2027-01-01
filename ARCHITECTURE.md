# Architecture: dev-standards

dev-standards holds the coding standards for the ecosystem as agent-neutral Markdown
(`standards/`) and compiles them into single repos and multi-repo workspaces, for each agent
runtime that is enabled there. Around that core sit `validate`, the repo registry, the session-file
schema and `project new`, which chains them into one bootstrap command.

## Overview

A target folder has one config file: `workspace.yaml` (a workspace) or `repo-standards.yaml` (a single
repo). Both load into a `Target`, and one plan engine turns it into files. A repo is the
same thing with no sibling repos, graph or managed MCP servers (see ADR-0006). There is one
layout: a compact `AGENTS.md` that every session loads, and `docs/standards/` read on demand.

## Data Flow (generate)

```
workspace.yaml ────────┐
repo-standards.yaml ───┴─load_target─▶ Workspace | RepoTarget
                                           │ base, modules, scope, graph
standards/** ──load_library (validate)──▶ select
    load_mode: bootstrap ──▶ AGENTS.bootstrap.md.j2 ──▶ AGENTS.md `standards` region ─┐
    load_mode: on-demand ──▶ docs/standards/<name>.md + a pointer row in AGENTS.md ───┤
adapters (each enabled agent) ──▶ that runtime's files ───────────────────────────────┤
existing files (read, to preserve) ───────────────────────────────────────────────────┤
.dev-standards-manifest.json (last generate) ─────────────────────────────────────────┤
                                                                                      ▼
                                                             plan_render ─▶ {relpath: content}
                                                                 ├─▶ apply_plan (generate, new, migrate)
                                                                 └─▶ diff_plan  (generate --check, validate)
```

Because generate and check share the plan, a generate followed by a check cannot disagree, and a
second generate is a no-op. A plan value is text, a `Link`, a `Script`, or `None` for a file that must
not exist; only files that start with the generated marker are removed as deselected standards.
`release` says what stays of a file when its agent is turned off. The manifest supplies
the stale files and the cause of each difference (see ADR-0004).

## Data Flow (migrate)

```
old AGENTS.md ─▶ header ──────────────▶ repo-standards.yaml
              └▶ ## Project-Specific ─▶ Next Steps, Technical Debt ─▶ docs/STATUS.md
                                     ├▶ dated Review Log entries ───▶ .session/archive/review-log-<year>.md
                                     └▶ everything else ────────────▶ stays, below the generated regions
clean git tree? ─▶ render in a scratch folder ─▶ write ─▶ generate
```

## Data Flow (validate)

```
config file ─▶ Target ───────┐
files on disk ───────────────┼─▶ conformance/checks ─▶ CheckResult… ─▶ EnvironmentReport ─▶ text / JSON
plan_render + diff_plan ─────┤     (per agent)                          (overall is derived)
AgentAdapter.validate, spec ─┘
```

`validate` reuses the generate plan, so it cannot disagree with `generate --check`. Checks that
only one runtime needs live in that runtime's adapter. Text and JSON render the same models, which
carry stable ids for a later graph ingestion (see ADR-0005).

## Data Flow (project new)

```
cli.new ─▶ _build_options (validate args, resolve repos_root / hub / standards)
        ─▶ plan pass:  every step with dry_run=True  ─▶ print plan ─▶ confirm outward steps
        ─▶ run pass:   step_github ─▶ step_scaffold ─▶ step_registry ─▶ step_workspace ─▶ step_session
                          gh            ops: native files     RepoEntry from    existing: add_repo text
                                         + plan engine        --purpose, commit  insert, render, check
                                                              link_repo,         new: create_workspace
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
| `scripts/setup-project.sh` | Scaffold a new Python project | venv, package, config; writes `repo-standards.yaml` and runs `generate` from its own checkout; `PROJECTS_DIR` overridable |
| `scripts/refresh-dev-standards.sh` | Legacy: refresh an unmigrated repo | Reads the frozen fragments at the tag `legacy-claude-v1`; refuses a repo with `repo-standards.yaml` |
| `dev_standards/main.py` | CLI entry point | Typer app; registers `generate`, `migrate`, `validate` and the `workspace`, `registry`, `project`, `standards` and `refresh` sub-apps (`session-lint` / `session-schema` are separate console scripts) |
| `standards/` (repo root) | Canonical standards library | Agent-neutral Markdown + YAML frontmatter; `agent-specific/` for one runtime; Jinja2 bootstrap template |
| `standards/models.py` | Standard metadata schema | Pydantic `StandardMeta`: 4-tier `classification`, `load_mode`, `base`/`module` selection; bootstrap must be mandatory and have a `section`, on-demand needs `read_when` |
| `standards/library.py` | Load and lint the library | Folder vs. metadata, agent names in canonical text, tier markers; `resolve_library` (option → `$DEV_STANDARDS_DIR` → checkout); templates |
| `standards/render.py` | Bootstrap renderer and size budget | Five-section body + `docs/standards/` files; warn > 18,000 bytes, fail >= 24,000 |
| `standards/rules.py` | The rule list, `standards/rules.yaml` | Where each rule is enforced and whether that works today; opening words must match the standard exactly once; run by `lint_library` |
| `standards/triggers.py` | Resolver: files in, matching standards out | The `trigger` of each standard (paths, imports, shebangs, dependencies, `always`, `manual`); names no agent runtime |
| `standards/preview.py` | What a repo has against what its files ask for | Behind `standards triggers`; writes nothing |
| `standards/rules_for.py`, `rule_text.py`, `rules_cli.py` | `rules --for`: the rules of a file, in full text | Same resolver as `generate`; the wording is cut out of the standard, `rules.yaml` only holds the opening words; honors `standards.exclude`; a repeated rule is printed once |
| `standards/cli.py` | `standards lint/size/triggers` | Exit 1 on problems; plain `SUMMARY` log line |
| `workspace/models.py` | Validate the config files | `Target` → `Workspace` / `RepoTarget`, exactly one file per folder. Workspace: absolute `repos_root`, optional `graph` (required when a Neo4j MCP server is listed), `standards.base` (default `python`), `graph.database` (default `neo4j`) vs. informational `graph.profile`, `allow_writes` needs `read_only: false`, repo dirs exist, pinned MCP version; `KNOWN_SERVERS` env/tool contract |
| `workspace/migrate.py` | `migrate` | Legacy header → config; fence-aware section split; verbatim moves; clean-tree check and a scratch render before any write |
| `adapters/` | One module per agent runtime | `AdapterSpec` (native / emulated / unsupported, tested version, `run` or `docs` evidence); `render`, `gitignore`, `owns`, `hashable`, `merges`, `release`, `validate`; `capability_gaps`; the agy launcher merges the user's permission lists |
| `conformance/models.py` | Report schema | `CheckStatus`, `CheckResult`, `EnvironmentReport` (unique check ids, derived `overall`), `ConformanceReport` envelope |
| `conformance/checks.py` | The checks | Declaration, runtime version, repos, `AGENTS.md`, standards, MCP, drift, capabilities, then the adapter's own; agent detection from verified env markers |
| `conformance/cli.py` | `validate` | Text / JSON output, exit codes, guarded `--out`; plain `SUMMARY` log line |
| `workspace/manifest.py` | `.dev-standards-manifest.json` | Relative paths, source hashes and output hashes; paths outside the workspace rejected |
| `workspace/generate.py` | `generate [--agents] [--check]` | Shared by `workspace render/check`; `.mcp.json` portability, size budget, capability gaps; plain `SUMMARY` log line |
| `workspace/registry.py` | Repo descriptions | `<repo>_registry.yaml` then aggregate `registry.yaml`, field `purpose` |
| `workspace/selection.py` | Which standards a target gets | Config (base, modules) plus the matches of the repo's tracked files, minus `standards.exclude`; the one selector behind `generate`, `--check`, `refresh` and `validate`; a folder without `.git` only follows its config |
| `workspace/render.py` | Desired-state engine | Plan without writes; marker-region merge; agent files from the adapters; stale files and drift causes from the manifest; `.session/` scaffold (templates owned, ADR index + archive create-only); plan → apply / diff; `docs/standards/` and a create-only `docs/STATUS.md` |
| `workspace/cli.py` | `workspace new/render/check` | `new` validates first, then `create_workspace`: git init on `main`, render, commit, check out `develop` |
| `project/cli.py` | `project new` | Validates arguments; plan pass (dry run) then confirmation for GitHub / hub / existing-workspace changes (`--yes` skips); run pass stops at the first failed step; plain `SUMMARY` log line |
| `project/steps.py` | The five bootstrap steps | Done-state check first (D6); `Runner.run` never executes in a dry run; commits only on `develop` / `feature/*`; ops scaffold runs the plan engine; python delegates to `setup-project.sh` with `PROJECTS_DIR` |
| `project/ops_scaffold.py` | Ops repo file contents | `AGENTS.md` Project-Specific seed, `docs/STATUS.md`, README Quick Start, ARCHITECTURE component table (Component \| Host \| Responsibility), `.gitignore`, `.env.example` |
| `project/yaml_edit.py` | Add a repo to `workspace.yaml` | Line-anchored insert after the last `repos:` item; verified by parsing old and new (only the new repo may differ); `None` = fall back to printing the snippet (D11) |
| `registry/models.py` | Registry file schema | Pydantic `RepoEntry` (`repo`, `purpose` required); lenient list coercion; deterministic YAML |
| `registry/generate.py` | Produce one repo's registry file | Prompt on stdin to an LLM CLI run from an empty temp dir; validate before write; `generated_from` hash skips unchanged repos |
| `registry/hub.py` | Machine-local hub | One symlink per repo in `~/.repository_registry/`; generated `registry.yaml` rollup; conflict guards |
| `registry/cli.py` | `registry generate/add/refresh/rollup/check` | `refresh` continues past per-repo failures, exits 1 on any |
| `refresh/managed.py` | The managed list | `managed.yaml` in the hub (`--managed` overrides): `schema_version: 1`, one or more absolute target paths, `enabled` flag; unknown keys rejected; duplicates and relative paths refused |
| `refresh/git_state.py` | Read-only git eligibility | `--no-optional-locks`, no inherited `GIT_*` repo pointers, no prompts; top folder, branch, dirty tree, `origin/develop` via `ls-remote` (never fetches); `GitError` on failure |
| `refresh/check.py` | `refresh check` logic, shared with `refresh run` | Per target: eligibility, plan, size budget, drift; a file needing a person makes the target `REVIEW_REQUIRED`; the dev-standards checkout sorts last; nothing is written |
| `refresh/run.py` | `refresh run` engine | Checks each target right before writing it; `apply_plan`, then stages the changed paths git tracks (`check-ignore` filters the `agy` files), commits `chore: refresh generated standards`, pushes a repo's `develop` only; a failure is `FAILED` with the commit kept, never undone or retried; `NotReady` when the checkout is not ready |
| `refresh/models.py` | Report schema | `Outcome` enum, `Change`, `TargetResult` (with `commit` and `pushed`), `RefreshReport` with `counts()` and `exit_code` (0 iff every target is current, updated or disabled) |
| `refresh/store.py` | The stored result | `refresh-report.json` next to the managed list, never inside a target: last check, last run, per-target history (`last_seen`, `last_current`, `last_current_revision`); a broken file is kept aside as `refresh-report.json.bad`; atomic write; `StoreError` |
| `refresh/cli.py` | `refresh check`, `refresh run` and `refresh report` | Rich table plus per-change listing; plain `SUMMARY action=refresh-check …` / `action=refresh-run …` log line; `run` asks first unless `--yes`, `--dry-run` writes nothing; both store their report for `refresh report`; `report` reads only the stored file (`--format json` prints it as-is) and exits 2 when nothing is recorded yet; exit 2 when a run cannot start or the checkout is not ready |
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
│   ├── workspace/           # models, registry (consumer), manifest, render, generate, migrate, cli
│   ├── conformance/         # models, checks, cli (`validate`)
│   ├── registry/            # models, generate, hub, cli (the producer side)
│   ├── refresh/             # managed, git_state, check, run, models, store, cli (`refresh check` / `run` / `report`)
│   ├── standards/           # models, library, render, cli (canonical standards)
│   ├── project/             # cli, steps, ops_scaffold, yaml_edit (`project new`)
│   └── session_schema/      # models, parse, lint, export, cli
├── standards/               # canonical/{bootstrap,detailed}, agent-specific, templates
├── schemas/                 # generated session JSON Schemas (committed, drift-tested)
├── scripts/                 # setup-project.sh, refresh-dev-standards.sh
├── project-templates/       # pyproject / config / ARCHITECTURE / workspace.yaml templates
├── docs/
│   ├── usage_instructions.md
│   ├── dev-notes.md
│   ├── STATUS.md
│   ├── standards/           # generated for this repo
│   └── registry-schema.md
└── tests/                   # workspace, registry and session-schema tests; fixtures/sessions/
```
