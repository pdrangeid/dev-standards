---
schema_version: 1
id: 2026-12-22-dev-standards-phase1-canonical-and-bootstrap
title: Multi-agent dev-standards, Phase 1. Canonical standards model & bootstrap AGENTS.md
status: complete
status_reason: null
created: 2026-12-22
repos:
  - {name: dev-standards, role: primary}
  - {name: lifeos-codebase-session-modeling, role: secondary}
branch: feature/dev-standards-canonical-bootstrap
links:
  depends_on: []
  supersedes: []
  split_from: dev-standards/2026-12-22-dev-standards-multi-agent-architecture
  references:
    - .session/2026-12-22-dev-standards-multi-agent-architecture.md
    - lifeos-codebase-session-modeling/AGENTS.md
---
# Multi-agent dev-standards, Phase 1. Canonical standards model & bootstrap AGENTS.md

## Goal

Separate agent-agnostic engineering standards from agent-specific implementation details
in `dev-standards`, introduce the 4-tier requirement classification (`Mandatory`,
`Recommended`, `Optional`, `Agent-specific`), and refactor the `AGENTS.md` template into
a compact bootstrap entry point (well under Antigravity's 24,000-byte auto-injection
cap) with progressive-disclosure pointers to detailed standards. Done when C1–C6 pass.

## Context & Constraints

Today's `AGENTS.md` in `lifeos-codebase-session-modeling` is 39,425 bytes. Antigravity
truncates auto-injected rule files at 24,000 bytes (F1), silently dropping Cypher
standards, Graph Write Policy, Session Protocol, Repo Map, and Review Log. Even in
agents without a hard byte cap, loading 39 KB of reference material into every turn
wastes context.

This phase establishes the content architecture that Phase 2's standards compiler will
consume:
- **Canonical vs. implementation (D1):** Every standard states *what* must hold, with
  no hardcoded Claude/Antigravity/Copilot mechanics inside the canonical rule text.
- **Bootstrap vs. detailed split (D2):** The generated `AGENTS.md` is a compact entry
  point (target <= 16 KB, hard ceiling 24,000 bytes) containing only:
  1. Agent environment validation hook (stubbed for Phase 3's `dev-standards validate`).
  2. Required initial context-loading instructions.
  3. Mandatory engineering principles & hard guardrails (e.g., graph write policy,
     branching/promotion gates).
  4. Pointers to detailed standards (loaded on demand by task/domain).
  5. Session protocol requirements.
- **Backward compatibility:** Existing repos using `CLAUDE.md` (`@AGENTS.md`) must
  continue to work without breaking during the transition to Phase 2.

Out of scope: Agent adapters, capability registry, `dev-standards generate --check`
(Phase 2), and `dev-standards validate` / conformance reporting (Phase 3).

## Relevant Specs / Schemas / Examples

### Standard Classification Tiers

| Classification | Meaning |
|---|---|
| `Mandatory` | Must be honored by every supported agent |
| `Recommended` | Should be implemented where supported |
| `Optional` | Available as an enhancement |
| `Agent-specific` | Implementation detail for an individual runtime |

### Proposed Canonical Standard Metadata (YAML frontmatter)

```yaml
id: std-repo-context-before-edit
title: Understand architecture and session context before modifying a repo
classification: mandatory     # mandatory | recommended | optional | agent-specific
applies_to: [code, workspace]
load_mode: bootstrap          # bootstrap | on-demand
summary: >-
  Before modifying a repository, the agent must inspect the applicable project
  architecture, existing conventions, and active session context.
```

### Target Layout in dev-standards

```
standards/
  canonical/
    bootstrap/        # Compiled into AGENTS.md (Mandatory + core guardrails)
    detailed/         # Loaded on demand via pointers (Cypher, Python, Git, Neo4j, etc.)
  templates/
    AGENTS.bootstrap.md.j2
```

## Instructions

1. Create feature/dev-standards-canonical-bootstrap off develop in dev-standards
(and in lifeos-codebase-session-modeling for the pilot refactor). Set this file
active and add a run.
2. Settle Q1–Q3 with Paul before reorganizing files.
3. Audit the existing dev-standards standards files and lifeos-codebase-session-modeling/AGENTS.md
to classify every rule into Mandatory, Recommended, Optional, or Agent-specific,
and tag each as bootstrap vs. on-demand.
4. Define the canonical standard frontmatter schema (Pydantic model + unit tests in
dev-standards) so Phase 2's compiler can parse and validate standards deterministically.
5. Split the standards in dev-standards into canonical bootstrap rules vs. detailed
on-demand reference docs, removing agent-specific implementation phrasing from
canonical files.
6. Author the compact bootstrap AGENTS.md template covering the 5 required sections
(environment validation hook, initial context loading, mandatory principles,
detailed-standard pointers, session protocol) and add a byte-size check enforcing
< 24,000 bytes (warn at > 18,000 bytes).
7. Pilot the new bootstrap layout on lifeos-codebase-session-modeling/AGENTS.md,
moving volatile/reference sections (Review Log, Technical Debt, Repo Map, detailed
Cypher/domain specs) into linked files. Verify the resulting AGENTS.md is well
under 24,000 bytes and readable by both Claude Code and agy without truncation.
8. Update dev-standards README/ARCHITECTURE and run session-lint before closing.

## Ledger

```yaml session-ledger
runs:
  - date: 2026-12-22
    surface: claude-code-cli@cranston-llm
    summary: >-
      Settled Q1-Q4 with Paul. Built the standards/ library (25 files), its schema, linter and
      size check, and the opt-in bootstrap workspace layout. Piloted it on
      lifeos-codebase-session-modeling and tested it in Antigravity and Claude Code.
    commits:
      - dev-standards@40019fc
      - dev-standards@9411be4
      - dev-standards@2dbbedc
      - dev-standards@58acc0d
      - lifeos-codebase-session-modeling@2c2899c
outcome:
  status: met
  note: >-
    C1-C6 pass. Both repos are on feature/dev-standards-canonical-bootstrap; nothing is merged
    or pushed. Single repos still get the full layout until Phase 2.
decisions:
  - id: D1
    status: accepted
    origin: carried
    carried_from: dev-standards/2026-12-22-dev-standards-multi-agent-architecture#D1
    text: >-
      Separate mandatory canonical standards (what must happen) from agent-specific
      implementations, classified as Mandatory, Recommended, Optional, or Agent-specific.
  - id: D2
    status: accepted
    origin: user
    text: >-
      Establish a bootstrap vs. detailed-standards distinction: AGENTS.md is a compact
      entry point (<24,000 bytes) with 5 core sections and on-demand pointers to detailed
      standards.
  - id: D3
    status: accepted
    origin: user
    answers: ['#Q1']
    text: >-
      Review Log entries go straight into .session/archive/review-log-<year>.md (no
      rotation). Next Steps and Technical Debt go to docs/STATUS.md. The Repo Map stays in
      AGENTS.md.
  - id: D4
    status: accepted
    origin: user
    answers: ['#Q2']
    text: >-
      AGENTS.md size check warns above 18,000 bytes and fails at 24,000 bytes or more;
      16 KB is the design target.
  - id: D5
    status: accepted
    origin: user
    answers: ['#Q3']
    text: >-
      Canonical standards are Markdown files with strict, Pydantic-validated YAML
      frontmatter.
  - id: D6
    status: accepted
    origin: user
    answers: ['#Q4']
    text: >-
      Detailed standards are rendered as copies into each consumer's docs/standards/, and
      the drift check covers them.
  - id: D7
    status: accepted
    origin: agent
    adr: ADR-0003
    text: >-
      standards/ is a new library beside claude/, which stays unchanged, because every
      downstream repo refreshes from develop. Workspaces opt in with
      `standards.layout: bootstrap`. Section coverage and a hash lock keep the two in step
      until Phase 2.
  - id: D8
    status: accepted
    origin: agent
    text: >-
      Classification is per file, and a rule or heading that differs carries a _(recommended)_
      or _(optional)_ marker. Bootstrap standards must be mandatory. Agent-specific rules live
      in standards/agent-specific/, outside canonical/.
questions:
  - id: Q1
    status: resolved
    text: >-
      Where should volatile workspace-specific sections moved out of AGENTS.md live
      (Review Log, Technical Debt, Repo Map)? Proposed: `.session/review-log.md` (or
      `docs/REVIEW_LOG.md`) and `docs/REPO_MAP.md` (or generated from `workspace.yaml`
      in Phase 2).
  - id: Q2
    status: resolved
    text: >-
      Byte budget for bootstrap AGENTS.md. Antigravity truncates at 24,000 bytes.
      Proposed: soft warning at 18,000 bytes, hard lint failure at 24,000 bytes.
  - id: Q3
    status: resolved
    text: >-
      Should canonical standards live as Markdown files with YAML frontmatter (easy to
      read directly by agents on demand) or pure YAML? Proposed: Markdown with strict
      Pydantic-validated YAML frontmatter so agents can read detailed standards directly
      without a rendering step.
  - id: Q4
    status: resolved
    text: >-
      Where do on-demand detailed standards live for a consuming repo or workspace, so that
      the pointers in its AGENTS.md resolve? Proposed: rendered copies in the consumer
      (`docs/standards/`), not paths into a local dev-standards checkout.
findings:
  - id: F1
    kind: confirmation
    text: >-
      lifeos-codebase-session-modeling/AGENTS.md is 39,425 bytes; Antigravity v1.6.2
      truncates auto-injected rule files at 24,000 bytes, cutting off the bottom 15,444
      bytes.
  - id: F2
    kind: premise_invalid
    text: >-
      The pilot AGENTS.md cannot be refactored by hand. It is rendered from workspace.yaml
      by `dev-standards workspace render`, and 30,301 of its 41,283 bytes (2026-12-22) are
      the generated standards region. The hand-written Notes are about 7,900 bytes and the
      Repo Map 884, so the size fix has to land in the renderer and the standards split.
  - id: F3
    kind: drift
    text: >-
      The handoff's split_from/carried_from source,
      2026-12-22-dev-standards-multi-agent-architecture, is not in this repo or in any
      local workspace. The handoff also had an unclosed yaml fence that hid the ledger
      from session-lint, and F1 used the unknown kind `constraint`; both fixed.
  - id: F4
    kind: confirmation
    text: >-
      F1 holds in agy 1.6.2. Given the old 41,283-byte file it reported `<truncated 17302
      bytes>` (23,981 kept) and could not see the repo map, Notes or most of the Neo4j rules.
checks:
  - id: C1
    text: >-
      dev-standards has a Pydantic-validated canonical standard schema with the 4-tier
      classification (mandatory, recommended, optional, agent-specific) and load_mode
      (bootstrap, on-demand); unit tests pass.
    result: pass
    observed: >-
      dev_standards/standards/models.py; tests/test_standards.py passes (full suite 295 passed).
  - id: C2
    text: >-
      All existing dev-standards rules are classified and split cleanly into canonical
      bootstrap vs. detailed on-demand files, with no agent-specific mechanics inside
      canonical rule text.
    result: pass
    observed: >-
      standards lint passes on 25 standards: every section in claude/base-src and claude/modules is covered and no canonical text names an agent. A line-by-line comparison found only intros and deliberate rewording outside standards/.
  - id: C3
    text: >-
      Bootstrap AGENTS.md template includes all 5 required sections (validation hook,
      initial context loading, mandatory principles, detailed-standard pointers, session
      protocol).
    result: pass
    observed: >-
      test_bootstrap_has_the_five_sections_in_order passes.
  - id: C4
    text: >-
      Byte-size lint check warns above 18,000 bytes and fails at or above 24,000 bytes.
    result: pass
    observed: >-
      Boundary tests at 18,000 / 18,001 / 23,999 / 24,000 bytes pass; workspace render and check exit 1 at the limit for the bootstrap layout.
  - id: C5
    text: >-
      Pilot refactor of lifeos-codebase-session-modeling/AGENTS.md is under 18,000 bytes
      and loads without truncation in agy.
    result: pass
    observed: >-
      9,551 bytes. agy 1.6.2 (plan mode, no tools) and Claude Code both listed all 7 headings through Notes and the lifeos-synaptex path, with no truncation notice.
  - id: C6
    text: >-
      dev-standards README and ARCHITECTURE updated; session-lint passes on this file.
    result: pass
    observed: >-
      README, ARCHITECTURE and usage docs updated; session-lint passes.
debt:
  - id: T1
    scope: this_repo
    text: >-
      Each rule lives in both claude/ and standards/ until the Phase 2 compiler; the lock proves
      a change was acknowledged, not that it was ported correctly.
  - id: T2
    scope: this_repo
    text: >-
      Single repos (refresh-dev-standards.sh, setup-project.sh, project new) have no bootstrap
      layout or size gate. Most of their AGENTS.md files are above 24,000 bytes.
  - id: T3
    scope: this_repo
    text: >-
      The parent session file 2026-12-22-dev-standards-multi-agent-architecture (F3) is not in
      this repo, so split_from and D1's carried_from point at nothing.
blockers: []
produced:
  - {kind: PythonModule, ref: dev_standards/standards/models.py, repo: dev-standards}
  - {kind: PythonModule, ref: dev_standards/standards/library.py, repo: dev-standards}
  - {kind: PythonModule, ref: dev_standards/standards/render.py, repo: dev-standards}
  - {kind: PythonModule, ref: dev_standards/standards/cli.py, repo: dev-standards}
  - {kind: ADR, ref: .session/specs/adr/0003-canonical-standards-and-bootstrap-agents-md.md, repo: dev-standards}
```