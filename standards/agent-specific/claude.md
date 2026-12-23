---
id: std-agent-claude
title: Claude surfaces
classification: agent-specific
applies_to: [code, workspace]
load_mode: on-demand
order: 900
summary: How Claude Code and Claude web load these standards and hand work over.
read_when: You are running as Claude Code or Claude web
sources:
  - claude/base-src/common.md#Working Conventions (Claude Collaboration)
  - claude/base-src/common.md#What NOT to Do (Base Rules)
  - claude/base-src/common.md#Session Management
---
# Claude surfaces

- **Loading.** Claude Code reads `CLAUDE.md`, a bridge file whose `@AGENTS.md` line imports
  `AGENTS.md`. Put shared rules in the standards, never in `CLAUDE.md`.
- **Claude Code (CLI)** is preferred for active coding sessions: it has direct filesystem
  access, with no upload/download cycle. _(recommended)_
- **Claude web** is the usual planning surface. It drafts the `.session/` file that a Claude
  Code session then implements. _(recommended)_
- **Without filesystem access** (files uploaded to a chat), return complete ready-to-save
  files, not diffs, for any change larger than about 10 lines.
- **Editor and hosting.** VSCode is the primary editor, and all repos are on GitHub.
  _(recommended)_
