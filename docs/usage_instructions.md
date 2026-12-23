# Usage Instructions: dev-standards

## Quick Start

```sh
# Preferred
uv venv && uv pip install -e .[dev]
uv run dev-standards generate ~/workspaces/my-effort --check --debug

# Fallback (traditional venv activated)
dev-standards generate ~/workspaces/my-effort --check --debug
```

## Commands

| Command | Arguments | Description |
|:---|:---|:---|
| `dev-standards project new <name>` | `--base python\|ops` and `--purpose` (required); exactly one of `--workspace PATH` / `--new-workspace PATH`; `--modules`, `--graph-from`, `--env-from`, `--repos-root`, `--session-topic`, `--package`, `--owner`, `--hub`, `--public`, `--no-github`, `--generate-registry`, `--fragments-dir`, `--dry-run`, `--yes`, `--debug` | Create the GitHub repo, scaffold, register, add to a workspace, draft the first session file. Each step skips when already done; asks before outward changes unless `--yes` |
| `dev-standards workspace new <path>` | `--from workspace.yaml` (required), `--no-commit`, `--fragments-dir`, `--debug` | Validate the yaml, create the folder, `git init` on `main`, render, copy `.session/_template.md`, make the first commit, check out `develop` |
| `dev-standards generate [<path>]` | `--agents claude,agy,copilot`, `--check`, `--fragments-dir`, `--debug` | Compile `workspace.yaml` into `AGENTS.md`, `.mcp.json` and the enabled agents' files. `--check` writes nothing, names the source of each difference, and exits 1 on drift. Both fail on a non-portable `.mcp.json` or an oversized `AGENTS.md` |
| `dev-standards validate [<path>]` | `--agent claude,agy,copilot`, `--format text\|json`, `--out <file.json>`, `--strict`, `--fail-on-unknown`, `--debug` | Report whether the workspace is set up for the agent using it (default: the detected one, else all enabled). Exits 1 on `FAIL`; `--strict` adds `WARN`, `--fail-on-unknown` adds `UNKNOWN` |
| `dev-standards workspace render [<path>]` | `--fragments-dir`, `--debug` | Same as `generate`. Re-render generated files after editing `workspace.yaml`; hand-written `AGENTS.md` sections and unrelated `settings.local.json` keys are preserved |
| `dev-standards workspace check [<path>]` | `--fragments-dir`, `--debug` | Same as `generate --check`. Validate the yaml and report drift between it and the rendered files; exits 1 on drift, or when a bootstrap-layout `AGENTS.md` is 24,000 bytes or more |
| `dev-standards standards lint` | `--standards-dir`, `--debug` | Validate `standards/`: frontmatter schema, no agent names in canonical text, tier markers, coverage of every `claude/` section; exits 1 on problems |
| `dev-standards standards size <AGENTS.md>...` | `--debug` | Byte budget: warn above 18,000, exit 1 at 24,000 or more |
| `dev-standards standards lock` | `--standards-dir`, `--debug` | Record the `claude/` fragment hashes after porting a change to `standards/` |
| `dev-standards registry generate [<path>]` | `--llm-cmd`, `--force`, `--debug` | Generate or refresh `<repo>_registry.yaml` at the repo root (no LLM call if the source docs are unchanged) |
| `dev-standards registry add [<path>]` | `--hub`, `--llm-cmd`, `--no-generate`, `--force`, `--debug` | Register a repo in the hub: generate its file if missing, symlink it, rebuild the rollup |
| `dev-standards registry refresh` | `--hub`, `--llm-cmd`, `--force`, `--debug` | Regenerate every linked repo (skipping unchanged), then the rollup; exits 1 if any repo failed |
| `dev-standards registry rollup` | `--hub`, `--debug` | Rebuild the hub's `registry.yaml` from the linked files |
| `dev-standards registry check` | `--hub`, `--debug` | Validate every hub file against the schema and report rollup drift; exits 1 on problems |
| `session-lint <path>...` | `--strict`, `--format text\|json`, `--debug` | Validate session files (frontmatter + `## Ledger`); directories recurse `*.md`, skipping `_template.md`, `specs/`, `archive/`; exits 1 on any error |
| `session-schema export` | `--out` (default `schemas/`), `--debug` | Write `session-header.v1.schema.json` / `session-ledger.v1.schema.json` from the Pydantic models |

`path` defaults to the current directory. Workspace fragments are read from the local
`claude/` directory of an editable install, or from `--fragments-dir` /
`$DEV_STANDARDS_CLAUDE_DIR`. The registry LLM command is `--llm-cmd` /
`$DEV_STANDARDS_REGISTRY_LLM_CMD` (default `claude -p`); the hub is `--hub` /
`$DEV_STANDARDS_REGISTRY_HUB` (default `~/.repository_registry`). `project new` reads the
GitHub owner from `--owner` / `$DEV_STANDARDS_GITHUB_OWNER` (default: `gh`'s login) and the
scripts it runs from `$DEV_STANDARDS_SCRIPTS_DIR` (default: the checkout's `scripts/`).
From another repo, run the linter without installing:
`uvx --from git+https://github.com/pdrangeid/dev-standards@develop session-lint .session/`
(or `uvx --from ~/develop/dev-standards ...` for a local checkout).
See `README.md` (`## Bootstrapping a New Project`, `## Multi-Repo Workspaces`, `## Repo Registry`, `## Session Files and session-lint`) for the workflows, and
`docs/registry-schema.md` for the registry file contract.

## Configuration

Edit `config/config.yaml` to set paths and defaults.
Copy `.env.example` to `.env` and fill in credentials.

## AGENTS.md Modules

`setup-project.sh --modules <list>` (or the interactive menu) composes a new
project's `AGENTS.md` from `claude/base.md` (the Python base) plus any of the modules
below, fetched from `claude/modules/`. An ops repo (shell scripts, host and network
config) uses the ops base instead: start its `AGENTS.md` header with
`<!-- AUTO-GENERATED: base:ops + modules[infra-ops] -->` and run
`refresh-dev-standards.sh`. A workspace picks its base with `standards.base` in
`workspace.yaml`.

| Module key | What it covers |
|:---|:---|
| `neo4j` | Cypher conventions, MERGE/ON CREATE patterns, node labels, relationship vocabulary |
| `manifest-analyzer` | Manifest-first philosophy, URI convention, UnresolvedAsset, TypeMapper, DataSampler |
| `live-exporter` | Strategic Exporter — driver management, amplifier payload, GraphSchema, Lesson logging |
| `ast-analyzer` | Codebase Graph Analyzer — two-pass parse, entity IDs, `has_label()`, `safe_primitive()` |
| `llm` | Two-pass LLM pipeline design, chunking discipline, config conventions for LLM calls |
| `infra-ops` | Live hosts and networks: ask-before-change, sudo limits, lockout prevention, backups, DNS / Pi-hole, verification |

After editing `claude/base-src/`, rebuild the base files with
`uv run dev-standards bases build` (`bases check` exits 1 if they are stale).

A workspace with `standards.layout: bootstrap` in `workspace.yaml` takes its rules from
`standards/` instead (see `README.md`, `### Bootstrap layout`). A changed rule in `claude/`
must also be ported there; `dev-standards standards lint` fails until it is.

See `README.md` for full scaffolding and refresh examples.
