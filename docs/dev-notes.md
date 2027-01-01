# Developer Notes

Detail behind the short rules in `AGENTS.md`, `## Project-Specific`. Read the part for the
module you are changing.

## Generating files

- Workspaces: `workspace.yaml` is the source of truth; `render`/`check` share one desired-state plan (`workspace/render.py`), so re-render is idempotent and drift reporting matches render. `render` is a workspace's `refresh`: it also syncs the `.session/` scaffold. A hand edit to a generated file is a missing yaml option; add the option instead (that is how `graph.profile`, `graph.allow_writes` and the `settings.json` merge came about). `graph.database` is the Neo4j database the MCP server opens (`neo4j` on CE), never a lifeos-neo4j profile name. The workspace `AGENTS.md` is marker-delimited (`<!-- BEGIN/END GENERATED: name -->`). Damaged markers stop the write
- Targets: `workspace/models.py` `Target` has two subclasses, `Workspace` (`workspace.yaml`) and `RepoTarget` (`repo-standards.yaml`). `RepoTarget` answers the workspace-only questions with fixed empty values, so the plan engine, adapters and `validate` need few `is_repo` branches. A folder has exactly one of the two files
- A repo's own files are not ours: for a `RepoTarget`, `CLAUDE.md` keeps its text (only the import line is ensured), `.claude/settings.json` gets only the `validate` allow rules, and `.mcp.json` is never touched
- Agent adapters: a runtime's files are written only by its module in `dev_standards/adapters/`. A capability is declared from a real run or the vendor's docs (`evidence`), never from memory. A plan value is text, `Script`, `Link`, `Remainder` or None. agy addresses a plugin's MCP server as `<plugin>_<server>` in permission rules; a rule for the bare name silently never matches. agy's `--settings` replaces each permission list of the user's settings, so the launcher passes the union; a command rule also matches the command with more arguments

## Migrating and the legacy layout

- `dev-standards migrate` reads the `<!-- AUTO-GENERATED: base + modules[...] -->` header, renders in a scratch folder first, and refuses before writing if anything is in the way. Review Log entries move word for word; a log with undated text stays where it is
- `generate` refuses an `AGENTS.md` that starts with the legacy header, so it can never leave two sets of rules in one file
- `refresh-dev-standards.sh` reads the frozen fragments from the git tag `legacy-claude-v1` and refuses a repo that has `repo-standards.yaml`. Never move that tag. Delete the script once no repo has the legacy header

## Other modules

- Registry: an LLM only *describes* a repo (prompt on stdin, run from an empty temp dir); Python validates and writes. Idempotency is a `generated_from` source-doc hash, not LLM determinism, so unchanged repos cost no LLM call. The workspace consumer contract in `workspace/registry.py` (per-repo dict with `purpose`, aggregate list of `{repo, purpose}`) is locked; the hub needs no consumer changes because symlinks resolve transparently
- Session schema: the Pydantic models are the source of truth; `schemas/*.json` are generated (`uv run session-schema export --out schemas/`) and `tests/test_schema_drift.py` fails if they're stale — regenerate and commit both after any model change. Parsing locates blocks with a fence-aware line scan, then `yaml.safe_load`; a schema change means `schema_version: 2` and new files, unless it only widens v1 so that every valid file stays valid with the same meaning (as `runs[].surface` was widened to any agent on 2026-12-29)
- `project new`: every step checks its own done-state first, so re-running resumes and a finished project is a no-op. `Runner.run` refuses to start a process in a dry run (the plan pass of a real run may make read-only `gh` queries). Commits land only on `develop` / `feature/*`; only the new repo is pushed. Workspace YAML edits are the verified line insert in `project/yaml_edit.py` (D11); a second kind of edit means switching to ruamel.yaml, not more regexes. `workspace new` now starts on `main` and leaves `develop` checked out

## Architecture notes

- **Migration is pull-based, not pushed.** Each repo or workspace changes only when someone runs `migrate` or `generate` there
- **Two template systems.** `project-templates/*.template` and the heredocs in `setup-project.sh` serve the same purpose and drift independently. Either make the script read the templates, or document them as reference only
- **`ARCHITECTURE.md.template` is biased towards manifest analyzers**: the folders it suggests (models/, parsers/, exporters/) fit one project type
