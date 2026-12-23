---
id: std-repo-context-before-edit
title: Load context before changing anything
classification: mandatory
applies_to: [code, workspace]
load_mode: bootstrap
section: context-loading
order: 10
summary: Inspect the architecture, conventions and active session before modifying a repo.
sources:
  - claude/base-src/common.md#Session Management
---
Before you modify any file:

1. Read this file to the end.
2. List `.session/`. If a dated file has `status: active` or `draft`, read it: it holds the
   goal, constraints and locked decisions. If there is none, ask whether there is a session
   to load, or proceed with the user's instructions.
3. Read `docs/STATUS.md` if it exists (Next Steps, Technical Debt).
4. Skim `.session/specs/adr/index.md` if it exists. Open only the ADRs that bear on the
   task, and skip superseded ones.
5. Read `ARCHITECTURE.md` of the repo you are about to change, if it has one.
6. Read every detailed standard whose "Read before" entry (section 4) matches the task.
7. Confirm your understanding of the goal and constraints before you start.
