---
id: std-repo-context-before-edit
title: Load context before changing anything
classification: mandatory
applies_to: [code, workspace]
load_mode: bootstrap
section: context-loading
order: 10
summary: Inspect the architecture, conventions and active session before modifying a repo.
trigger: always
---
Before you modify any file:

1. Read this file to the end.
2. If you have a `get_briefing` tool (MCP server `lifeos-synaptex`), call it once with this
   folder's repo or workspace name as `scope`. The default is brief; ask for other sections
   by name only when the task needs them, and do not brief every repo. If its `version` is
   not git HEAD, the graph is behind: say so and trust the files. If the tool is missing or
   does not know the scope, say so in one line and go on.
3. List `.session/`. If a dated file has `status: active` or `draft`, read it: it holds the
   goal, constraints and locked decisions. If there is none, ask whether there is a session
   to load, or proceed with the user's instructions.
4. Read `docs/STATUS.md` if it exists (Next Steps, Technical Debt).
5. Skim `.session/specs/adr/index.md` if it exists. Open only the ADRs that bear on the
   task, and skip superseded ones.
6. Read `ARCHITECTURE.md` of the repo you are about to change, if it has one.
7. Read every detailed standard whose "Read before" entry (section 4) matches the task.
   Before you add a kind of file that this repo does not have yet, also run
   `dev-standards rules --for <file>`: it prints the rules for that file.
8. Confirm your understanding of the goal and constraints before you start.
