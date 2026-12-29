---
schema_version: 1
id: 2026-12-22-dev-standards-multi-agent-architecture
title: Multi-agent dev-standards architecture (umbrella plan, Phases 1–3)
status: complete
status_reason: null
created: 2026-12-22
repos:
  - {name: dev-standards, role: primary}
  - {name: lifeos-codebase-session-modeling, role: secondary}
branch: develop
links:
  depends_on: []
  supersedes: []
  split_from: null
  references:
    - lifeos-codebase-session-modeling/workspace.yaml
    - lifeos-codebase-session-modeling/.mcp.json
    - lifeos-codebase-session-modeling/AGENTS.md
---
# Multi-agent dev-standards architecture (umbrella plan, Phases 1–3)

## Goal

Evolve `dev-standards` from a Claude-centric workspace setup into a multi-agent
standards compiler and validator supporting selectable agent flavors (`claude`, `agy`,
`copilot`, extensible to Cursor/Windsurf/Codex). Work is split into three focused
sessions so each coding run stays bounded and verifiable. Done when Phases 1–3 are
complete and `lifeos-codebase-session-modeling` passes conformance checks across
enabled flavors.

## Context & Constraints

Multi-agent workspaces currently suffer from three structural issues surfaced during
the `agy` v1.6.2 compatibility audit:
- **Monolithic instructions:** `AGENTS.md` is ~39 KB, which exceeds Antigravity's
  24,000-byte per-file auto-injection cap and silently drops the bottom rules (Cypher
  standards, Graph Write Policy, Session Protocol).
- **Tightly coupled tooling:** Standup assumes Claude Code, `workspace.yaml` has
  drifted from `.claude/settings.local.json`, and `agy` requires a plugin wrapper
  (`.agents/plugins/workspace-mcp/plugin.json`) rather than a bare `.agents/mcp_config.json`.
- **Silent assumptions:** Having an `AGENTS.md` on disk does not guarantee an agent
  actually loaded the standards, has the right sibling repos mounted, or has MCP tools
  wired with the intended write policy.

Constraints across all three phases:
- **Standard vs. implementation (D1):** Canonical standards state *what* must happen;
  agent adapters decide *how* each runtime implements it.
- **Opt-in flavors (D2):** Teams and customers only scaffold the agents they declare
  (`claude`, `agy`, `copilot`).
- **Derived artifacts (D3):** Generated agent files are compiler outputs, never
  hand-edited sources of truth.
- **Vendor truth in adapters (D4):** `workspace.yaml` declares workspace *requirements*;
  each adapter module declares vendor *capabilities* (`native` / `emulated` / `unsupported`)
  pinned to supported product versions.
- **Non-blocking startup warnings by default (D5):** Agents must self-validate and warn
  on gaps rather than silently assuming standards are active.

## Relevant Specs / Schemas / Examples

### Phase Breakdown

| Phase | Session ID | Scope | Primary Deliverables |
|---|---|---|---|
| **Phase 1** | `2026-12-22-dev-standards-phase1-canonical-and-bootstrap` | Canonical standards & bootstrap `AGENTS.md` | 4-tier classification (`Mandatory` / `Recommended` / `Optional` / `Agent-specific`), canonical vs. implementation split, `<24 KB` bootstrap `AGENTS.md` with progressive-disclosure pointers |
| **Phase 2** | `2026-12-22-dev-standards-phase2-adapters-and-compiler` | Capability registry, adapters & drift detection | `claude` / `agy` / `copilot` adapters, `workspace.yaml` flavor/capability schema, `dev-standards generate`, `dev-standards generate --check` |
| **Phase 3** | `2026-12-23-dev-standards-phase3-validation-and-conformance` | Startup self-validation & conformance report | `dev-standards validate`, `PASS`/`WARN`/`FAIL`/`UNKNOWN` agent self-attestation protocol, Pydantic-backed conformance report (graph-ready) |

## Instructions

1. Execute Phase 1 (`2026-12-22-dev-standards-phase1-canonical-and-bootstrap.md`) first
   so the canonical standards model and compact bootstrap layout are locked before
   building the compiler.
2. Execute Phase 2 once Phase 1 checks pass, wiring the adapter capability registry,
   flavor generators, and `generate --check` drift detector.
3. Execute Phase 3 once Phase 2 checks pass, adding `dev-standards validate`, startup
   self-attestation, and the conformance report.

## Ledger

```yaml session-ledger
runs:
  - date: 2026-12-29
    surface: claude-code-cli@cranston-llm
    summary: >-
      Closed the plan. Phases 1-3 were done in their own sessions, whose ledgers hold the commits, and
      a Phase 4 session was added for single repos.
    commits: []
outcome:
  status: met
  note: >-
    C1-C3 pass. C3 rests on check C5 of the Phase 3 session. On 2026-12-29 the pilot has no FAIL for
    claude or agy, and one WARN: a standard changed since its last generate.
decisions:
  - id: D1
    status: accepted
    origin: user
    text: >-
      Separate mandatory canonical standards (what must happen) from agent-specific
      implementations (how Claude, Antigravity, or Copilot enforces it), classified as
      Mandatory, Recommended, Optional, or Agent-specific.
  - id: D2
    status: accepted
    origin: user
    text: >-
      Support selectable agent flavors (claude, agy, copilot) via dev-standards config
      and workspace.yaml so projects only scaffold the agents they use.
  - id: D3
    status: accepted
    origin: user
    text: >-
      Treat all generated agent files (AGENTS.md, CLAUDE.md, Copilot instructions,
      Antigravity plugin/rules, skills, MCP shims) as derived compiler outputs checked
      via `dev-standards generate --check`.
  - id: D4
    status: accepted
    origin: user
    text: >-
      Keep vendor capability declarations (native/emulated/unsupported) inside versioned
      agent adapter definitions, not in workspace.yaml; workspace.yaml declares only
      workspace requirements.
  - id: D5
    status: accepted
    origin: user
    text: >-
      Require startup self-validation (static CLI check + agent self-attestation with
      PASS/WARN/FAIL/UNKNOWN outcomes), non-blocking by default, so agents never
      silently assume standards are active.
questions: []
findings: []
checks:
  - id: C1
    text: Phase 1 complete and merged to develop.
    result: pass
  - id: C2
    text: Phase 2 complete and merged to develop.
    result: pass
  - id: C3
    text: Phase 3 complete and merged to develop; pilot workspace passes conformance.
    result: pass
debt: []
blockers: []
produced: []
```