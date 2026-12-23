---
tags: [standards, agents-md, multi-agent, workspace]
domain: dev-standards
scope: ecosystem
created: 2026-12-22
---
# ADR-0003: Canonical agent-neutral standards behind a compact bootstrap AGENTS.md

Status: accepted
Deciders: Paul Drangeid

## Context

`AGENTS.md` inlines every rule, so it runs from 28 KB to 48 KB in the workspaces and up to
98 KB in single repos. Antigravity cuts an auto-loaded rule file off at 24,000 bytes. In a test
on 2026-12-22 it dropped 17,302 of 41,283 bytes from the lifeos-codebase-session-modeling
file, including the Cypher rules, the session protocol for workspaces and the repo map. The
rule text also mixes what must hold with how Claude does it. Decisions D1-D6 in
`.session/2026-12-22-dev-standards-phase1-canonical-and-bootstrap.md` lead here.

## Options Considered

1. Trim the existing fragments until they fit — rejected because every new module or rule
   would push some consumer over the limit again, and rarely used reference text would
   still load on every turn.
2. Point `AGENTS.md` at a dev-standards checkout or at GitHub URLs — rejected because the
   pointers break in cloud sessions, fresh clones or offline, and the text could change under
   a repo without a commit in it.
3. Rewrite `claude/` in place as canonical standards — rejected for now because every
   downstream repo refreshes from `develop`, so the merge would push pointers to files those
   repos don't have.
4. A separate `standards/` library with validated frontmatter, compiled into a small
   bootstrap `AGENTS.md` plus copied detail files, opted into per workspace — chosen.

## Decision

Write each rule once in `standards/` as Markdown with Pydantic-validated YAML frontmatter:
its tier (`mandatory`, `recommended`, `optional`, `agent-specific`) and its load mode
(`bootstrap`, `on-demand`). Canonical text never names an agent runtime; that belongs in
`standards/agent-specific/`. The bootstrap `AGENTS.md` holds only the environment check,
context loading, mandatory principles, pointers and session protocol. Details are rendered as
copies into the consumer's `docs/standards/`. Volatile text stays out of `AGENTS.md`: Next Steps
and Technical Debt go in `docs/STATUS.md`, and Review Log entries go straight into
`.session/archive/review-log-<year>.md`. Do not add reference material to a bootstrap standard;
add it to a detailed one.

## Consequences

- An agent sees a detailed rule only if it follows the pointer. The bootstrap principles
  repeat the rules whose violation is costly, so a missed pointer is not a missed guardrail.
- Until Phase 2, a rule lives in both `claude/` and `standards/`, and a change needs both edits.
  `tests/test_standards.py` enforces this through `standards lint` (section coverage and
  `legacy.lock.yaml`). It proves that someone re-locked, not that the port was right.
- `workspace render` and `workspace check` enforce the size limit for bootstrap workspaces.
  Nothing enforces it for single repos yet.
- Work this creates: the Phase 2 compiler (single repos, agent adapters, retiring `claude/`)
  and Phase 3 `dev-standards validate`, owner unassigned.

## Revisit Triggers

- A bootstrap `AGENTS.md` passes 18,000 bytes with no hand-written text beyond Notes.
- A supported agent is seen skipping a pointer and breaking a mandatory detailed rule: move
  that rule into a bootstrap standard, or load the file through an adapter.
- Phase 2 lands: `claude/`, `sources` and the lock file should then go away.
