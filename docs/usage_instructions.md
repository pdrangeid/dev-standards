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
| `dev-standards project new <name>` | `--base python\|ops` and `--purpose` (required); exactly one of `--workspace PATH` / `--new-workspace PATH`; `--modules`, `--graph-from`, `--env-from`, `--repos-root`, `--session-topic`, `--package`, `--owner`, `--hub`, `--public`, `--no-github`, `--generate-registry`, `--standards-dir`, `--dry-run`, `--yes`, `--debug` | Create the GitHub repo, scaffold, register, add to a workspace, draft the first session file. Each step skips when already done; asks before outward changes unless `--yes` |
| `dev-standards workspace new <path>` | `--from workspace.yaml` (required), `--no-commit`, `--standards-dir`, `--debug` | Validate the yaml, create the folder, `git init` on `main`, render, copy `.session/_template.md`, make the first commit, check out `develop` |
| `dev-standards generate [<path>]` | `--agents claude,agy,copilot`, `--check`, `--standards-dir`, `--debug` | Compile `workspace.yaml` or `repo-standards.yaml` into `AGENTS.md`, `docs/standards/` and the enabled agents' files (a workspace also gets `.mcp.json`). `--check` writes nothing, names the source of each difference, and exits 1 on drift. Both fail on a non-portable `.mcp.json` or an oversized `AGENTS.md` |
| `dev-standards validate [<path>]` | `--agent claude,agy,copilot`, `--format text\|json`, `--out <file.json>`, `--strict`, `--fail-on-unknown`, `--debug` | Report whether the workspace or repo is set up for the agent using it (default: the detected one, else all enabled). Exits 1 on `FAIL`; `--strict` adds `WARN`, `--fail-on-unknown` adds `UNKNOWN` |
| `dev-standards migrate [<path>]` | `--agents` (default `claude`), `--dry-run`, `--standards-dir`, `--debug` | Move a repo from the old inline `AGENTS.md` to `repo-standards.yaml` and the compact layout. Needs a clean git tree and commits nothing. Exits 1 if it cannot start, or if the migrated `AGENTS.md` is still 24,000 bytes or more |
| `dev-standards workspace render [<path>]` | `--standards-dir`, `--debug` | Same as `generate`. Re-render generated files after editing `workspace.yaml`; hand-written `AGENTS.md` sections and unrelated `settings.local.json` keys are preserved |
| `dev-standards workspace check [<path>]` | `--standards-dir`, `--debug` | Same as `generate --check`. Validate the yaml and report drift between it and the rendered files; exits 1 on drift, or when `AGENTS.md` is 24,000 bytes or more |
| `dev-standards standards lint` | `--standards-dir`, `--debug` | Validate `standards/`: frontmatter schema, no agent names in canonical text, tier markers, and `rules.yaml` (every standard listed, every rule with a placement and status or the rule it repeats); exits 1 on problems |
| `dev-standards standards triggers REPOS...` | `--json`, `--standards-dir`, `--debug` | Read-only preview: the standards each repo has, and those its files would bring into play (`has`, `add`, `unmatched`, `manual`), with the reason and the first file; exits 1 if a folder fails |
| `dev-standards rules --for FILE...` | `--all`, `--json`, `--standards-dir`, `--debug` | Read-only: the full text of the rules that a file brings into play, also for a file that does not exist yet; standards that always apply are only named without `--all`; exits 1 if a file is in no git repo |
| `dev-standards standards size <AGENTS.md>...` | `--debug` | Byte budget: warn above 18,000, exit 1 at 24,000 or more |
| `dev-standards registry generate [<path>]` | `--llm-cmd`, `--force`, `--debug` | Generate or refresh `<repo>_registry.yaml` at the repo root (no LLM call if the source docs are unchanged) |
| `dev-standards registry add [<path>]` | `--hub`, `--llm-cmd`, `--no-generate`, `--force`, `--debug` | Register a repo in the hub: generate its file if missing, symlink it, rebuild the rollup |
| `dev-standards registry refresh` | `--hub`, `--llm-cmd`, `--force`, `--debug` | Regenerate every linked repo (skipping unchanged), then the rollup; exits 1 if any repo failed |
| `dev-standards registry rollup` | `--hub`, `--debug` | Rebuild the hub's `registry.yaml` from the linked files |
| `dev-standards registry check` | `--hub`, `--debug` | Validate every hub file against the schema and report rollup drift; exits 1 on problems |
| `dev-standards refresh check` | `--managed`, `--standards-dir`, `--debug` | Check every folder in the managed list (`managed.yaml` in the hub, `--managed` overrides) against the standards; writes nothing to the targets and stores its report for `refresh report`. Per target: `CURRENT`, `STALE`, `REVIEW_REQUIRED`, `SKIPPED` or `FAILED` with a reason; the dev-standards checkout is checked last. Exits 1 unless every target is current, updated or disabled; exits 2 if the run cannot start |
| `dev-standards refresh run` | `--managed`, `--standards-dir`, `--dry-run`, `--yes`, `--debug` | Check first, then refresh every `STALE` target: write the generated files, commit only what this refresh wrote (`chore: refresh generated standards`), and push a repo's `develop` to `origin`. Workspaces are committed but never pushed; git-ignored files stay out; nothing is ever force-pushed, stashed, reset, switched, checked out, restored, cleaned, pulled or fetched. Asks first unless `--yes`; `--dry-run` writes nothing. A failure is `FAILED` with the commit kept, never undone or retried. Stores its final report for `refresh report`, even when nothing was stale. Exits 2 if the run cannot start or the dev-standards checkout is not ready |
| `dev-standards refresh report` | `--managed`, `--format text\|json`, `--debug` | Show the stored result of the last `refresh check` and `refresh run` (`refresh-report.json` next to the managed list): the last table of each plus one line per target with its last up-to-date time. Reads only the stored file, so it works when the managed list is broken or gone; `--format json` prints the stored file itself. Exits 2 when no refresh has been recorded yet or the file is unreadable |
| `session-lint <path>...` | `--strict`, `--format text\|json`, `--debug` | Validate session files (frontmatter + `## Ledger`); directories recurse `*.md`, skipping `_template.md`, `specs/`, `archive/`; exits 1 on any error |
| `session-schema export` | `--out` (default `schemas/`), `--debug` | Write `session-header.v1.schema.json` / `session-ledger.v1.schema.json` from the Pydantic models |

`path` defaults to the current directory. The standards are read from the
`standards/` folder of an editable install, or from `--standards-dir` /
`$DEV_STANDARDS_DIR`. The registry LLM command is `--llm-cmd` /
`$DEV_STANDARDS_REGISTRY_LLM_CMD` (default `claude -p`); the hub is `--hub` /
`$DEV_STANDARDS_REGISTRY_HUB` (default `~/.repository_registry`). `refresh check` and
`refresh run` read their managed list from `--managed` / `managed.yaml` in the hub and store
their last result in `refresh-report.json` next to it, which `refresh report` reads. `project new` reads the
GitHub owner from `--owner` / `$DEV_STANDARDS_GITHUB_OWNER` (default: `gh`'s login) and the
scripts it runs from `$DEV_STANDARDS_SCRIPTS_DIR` (default: the checkout's `scripts/`).
From another repo, run the linter without installing:
`uvx --from git+https://github.com/pdrangeid/dev-standards@develop session-lint .session/`
(or `uvx --from ~/develop/dev-standards ...` for a local checkout).
See `README.md` (`## Bootstrapping a New Project`, `## Standards in a Repo`, `## Multi-Repo Workspaces`, `## Repo Registry`, `## Refresh Check`, `## Session Files and session-lint`) for the workflows, and
`docs/registry-schema.md` for the registry file contract.

## Configuration

Edit `config/config.yaml` to set paths and defaults.
Copy `.env.example` to `.env` and fill in credentials.

## Bases and Modules

A repo picks its rules with `standards.base` (`python` or `ops`) and `standards.modules` in
`repo-standards.yaml`; a workspace uses the same keys in `workspace.yaml`.
`setup-project.sh --modules <list>` (or its menu) writes them for a new Python project.

| Module key | What it covers |
|:---|:---|
| `neo4j` | Cypher conventions, MERGE/ON CREATE patterns, node labels, relationship vocabulary |
| `manifest-analyzer` | Manifest-first philosophy, URI convention, UnresolvedAsset, TypeMapper, DataSampler |
| `live-exporter` | Strategic Exporter — driver management, amplifier payload, GraphSchema, Lesson logging |
| `ast-analyzer` | Codebase Graph Analyzer — two-pass parse, entity IDs, `has_label()`, `safe_primitive()` |
| `llm` | Two-pass LLM pipeline design, chunking discipline, config conventions for LLM calls |
| `infra-ops` | Live hosts and networks: ask-before-change, sudo limits, lockout prevention, backups, DNS / Pi-hole, verification |

After changing a rule in `standards/`, run `dev-standards standards lint`, then
`dev-standards generate` in each repo or workspace that should get it.

See `README.md` for scaffolding and migration examples.
