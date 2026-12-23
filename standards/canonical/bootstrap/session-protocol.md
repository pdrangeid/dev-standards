---
id: std-session-protocol
title: Session protocol
classification: mandatory
applies_to: [code, workspace]
load_mode: bootstrap
section: session-protocol
order: 10
summary: What every session records at start, during work, and at close.
sources:
  - claude/base-src/common.md#Session Management
  - claude/base-src/common.md#Session Close Checklist
---
Session files are `.session/YYYY-MM-DD-topic.md`, copied from `.session/_template.md`
(never edit the template). Read the session management standard (section 4) before you
create, update or close one.

- **Start:** set the file's `status: active` and add a `runs` entry.
- **During:** record decisions, questions, findings, checks, debt and blockers in the
  `## Ledger` block as they happen. Never edit a closed session file.
- **Close**, when the user signals the end:
  1. Complete the ledger (`runs`, check results, `outcome`, final `status`) and run
     `session-lint` on the file until it passes.
  2. Offer an ADR for each durable decision, and add it to `.session/specs/adr/index.md`.
  3. Append a Review Log entry to `.session/archive/review-log-<year>.md`. Update Next
     Steps and Technical Debt in `docs/STATUS.md`.
  4. Offer README / ARCHITECTURE updates if behavior changed, then commit it all together.
