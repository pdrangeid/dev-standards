# Status

## Next Steps

0. **Roll out `dev-standards refresh`** (session `2026-12-26-automated-standards-refresh`, Instructions 8-12): merge the branch, write `~/.repository_registry/managed.yaml` with the approved folders, run one reviewed `generate` in each so that it records output hashes, then schedule `refresh check` through lifeos-hostops
1. **Move the other repos to the compact layout**, one at a time: commit or stash, `dev-standards migrate`, review, commit. A dry run on 2026-12-23 worked for all but `llm-stack` (see Technical Debt). `lifeos-ingestor`, `lifeos-schemata` and `lifeos-synaptex` stay above 24,000 bytes until some of their own text moves to `docs/`; `lifeos-collector` and `lifeos-core` are above the 18,000 warning
2. **Run `dev-standards generate` in the six workspaces that had the full layout** and review the diff. `lifeos-jobs` will be over the limit until its Notes shrink, and `lifeos-reporting` lists the missing repo `lifeos-mcp`
3. **Move infra-dirthaven onto the ops base**: migrate it, set `standards: {base: ops, modules: [infra-ops]}` in its `repo-standards.yaml`, `generate`, then clean the Python leftovers out of its README and ARCHITECTURE
4. **Remove the `rich<14` upper-bound pin** from `pyproject.toml` and the `setup-project.sh` heredoc
5. **Adopt the registry on real repos and schedule it** — `dev-standards registry add <repo>` per repo (this regenerates via the LLM; decide whether to seed from the existing `~/Projects` files instead), point `registry_dir` at `~/.repository_registry`, then schedule a weekly `registry refresh` under `run_uv_script.sh`. Point the Mermaid flowchart script at the hub's `registry.yaml`
6. **Add automated tests for `setup-project.sh`** — `--dry-run` is covered by `tests/test_repo_target.py`; a real run (venv, `git push` to a local bare repo) is still only checked by hand
7. **Verify AGENTS.md auto-discovery** in Cursor/Windsurf/Cline/Codex before creating any tool-specific bridge file beyond `CLAUDE.md` — deferred from the `AGENTS.md` migration session, still unverified
8. **Convert legacy `[topic]-baseline.md` specs to ADRs** per downstream project, when convenient — deliberately not done in the ADR adoption session
9. **Repair `llm-stack/AGENTS.md`** (see Technical Debt), then run `project new` for the next real project and compare with the 2026-12-16 dry-run plan
10. **Ingest `validate --format json` reports into Neo4j** — no session planned yet

## Technical Debt

- Unmigrated repos get no rule updates: `refresh-dev-standards.sh` reads the frozen tag `legacy-claude-v1`. Delete the script when the last legacy header is gone
- Tools that read Next Steps or the Review Log from a repo's `AGENTS.md` (`lifeos-mcp`'s strategic review, for one) must also read `docs/STATUS.md` and `.session/archive/` once a repo is migrated
- `setup-project.sh` needs the whole checkout beside it; downloading the one file no longer works
- `scripts/setup-project.sh:236` — `git clone ... 2>/dev/null` silently swallows errors; failure and dry-run produce the same message
- `pyproject.toml:17` — `rich>=13.0,<14.0` upper-bound pin contradicts our own convention (use `>=` lower bounds only)
- `project-templates/ARCHITECTURE.md.template` — pre-fills manifest-analyzer directory structure (models/, parsers/, exporters/), too opinionated for a generic scaffold
- Two template systems exist with no sync mechanism: `project-templates/*.template` (Jinja-style `{{}}`) and heredocs in `setup-project.sh` (bash `${}`) — content has drifted between them
- `.mcp.json` rendered by `dev-standards workspace` embeds the absolute workspace path (for `uvx --env-file`), so re-rendering on another machine changes a committed file; a relative `.env` would avoid it but is unverified against Claude Code's MCP working directory
- `dev_standards/workspace/models.py` `KNOWN_SERVERS` holds the MCP env/tool contract for exactly one package (`neo4j-mcp-server`); adding another server means adding a profile
- `dev_standards/main.py`'s `run` stub is still a placeholder command
- The user's existing `~/Projects/*_registry.yaml` data has not been migrated into the repos or the hub (misnamed `lkifeos_schemata_registry.yaml`; `lifeos-embeddings`/`lifeos-jobwatch` aggregate-only; `datasource-graph-analyzer` per-repo only), and their hand-run `gemini` scripts fail because the CLI rejects their account tier (see `.session/2026-09-20-repo-registry-generator.md`)
- This repo's older `.session/` files are legacy (no frontmatter); `session-lint .session/` reports them as info. Converting them is the separate legacy-backfill project (sidecars), not a hand edit
- `lifeos-mcp/lifeos_mcp/services/strategic_review.py` `_PROJECT_CONTEXT_CYPHER` matches the project doc by `toLower(claude.name) = 'claude.md'`; the graph holds `AGENTS.md` for migrated repos, so `claudeContent` goes null for every migrated project. Fix belongs in `lifeos-mcp` (match `agents.md`, falling back to `claude.md`)
- Workspaces are only as current as their last `dev-standards generate`; nothing re-renders `~/workspaces/*` after dev-standards changes (the same pull model as `refresh-dev-standards.sh`)
- Nothing enforces `session-lint` at close (no pre-commit hook or CI); adherence relies on the Closing a Session step
- `setup-project.sh` scaffolds Python projects only, by design (ADR-0002); ops repos are scaffolded by `dev-standards project new --base ops`. Run directly, the script still defaults to `~/Projects` (set `PROJECTS_DIR` to match a workspace's `repos_root`)
- The ops layout is described twice: `standards/canonical/detailed/ops-project.md` (text) and `dev_standards/project/ops_scaffold.py` (files). Nothing checks that they agree
- A registry file written by `project new` from `--purpose` has no `generated_from` hash, so the next `registry refresh` regenerates it through the LLM. Intended (the repo's docs are richer by then), but it means `--purpose` is a seed, not a pinned value
- `tests/test_project_cli.py` fakes `setup-project.sh` for the python path; the real script was compared by hand once (session check C5). Same gap as Next Step 5
- `llm-stack/AGENTS.md` (other repo) lost its whole ops base and its `## Project-Specific` heading in its first commit `a9c472b` (line 2 is a truncated `<!-- Do not edit above ## Project-Specific` comment), so `refresh-dev-standards.sh` would abort there. Needs a hand repair in llm-stack: restore the heading, then refresh
- `standards/canonical/detailed/infra-ops.md`'s Pi-hole v6 details (`pihole.toml`, `pihole-FTL --config`) were written from knowledge, not checked against a live v6 host; the module tells agents to confirm with `pihole -v` / `pihole -h` first
- agy's MCP write policy holds only when agy is started with `.agents/agy/launch.sh`; Copilot has no workspace-level tool deny at all (ADR-0004)
- The `copilot` adapter is built from VS Code's docs and has not been run in VS Code. The docs don't say which folder's `.mcp.json` a multi-root window reads
- `dev-standards validate` needs `uv tool install --editable ~/develop/dev-standards` on each machine; nothing installs it. An agent that can't find it is told to check by hand
- Headless agy (`-p`) stops at the first command it would have to ask about, so a full startup there also needs allow rules for the commands that list files
- agy also loads the sibling repos' rule files and cuts them at a token budget (seen on 1.6.3), so a repo's `AGENTS.md` must be read from disk
