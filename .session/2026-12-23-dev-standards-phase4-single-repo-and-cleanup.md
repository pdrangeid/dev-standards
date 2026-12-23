---
schema_version: 1
id: 2026-12-23-dev-standards-phase4-single-repo-and-cleanup
title: Multi-agent dev-standards, Phase 4. Single-repo compact AGENTS.md & legacy claude/ retirement
status: complete
status_reason: null
created: 2026-12-23
repos:
  - {name: dev-standards, role: primary}
branch: feature/dev-standards-single-repo-cleanup
links:
  depends_on:
    - dev-standards/2026-12-23-dev-standards-phase3-validation-and-conformance
  supersedes: []
  split_from: dev-standards/2026-12-22-dev-standards-multi-agent-architecture
  references:
    - .session/2026-12-22-dev-standards-multi-agent-architecture.md
    - .session/2026-12-22-dev-standards-phase1-canonical-and-bootstrap.md
    - .session/2026-12-22-dev-standards-phase2-adapters-and-compiler.md
    - .session/2026-12-23-dev-standards-phase3-validation-and-conformance.md
---
# Multi-agent dev-standards, Phase 4. Single-repo compact AGENTS.md & legacy claude/ retirement

## Goal

Extend the compact `<24 KB` bootstrap `AGENTS.md` + `docs/standards/` layout to
standalone single repositories (not just multi-repo workspaces) and retire the legacy
`claude/` directory and scaffolding in `dev-standards` now superseded by the Phase 2
adapter/compiler pipeline. Done when C1–C6 pass.

## Context & Constraints

Phases 1–3 established the canonical standards model, multi-agent compiler
(`dev-standards generate` / `--check`), and conformance validator (`dev-standards validate`)
for multi-repo workspaces. Two cleanup items remain:
- **Single-repo parity:** Standalone repos still use the older monolithic `AGENTS.md`
  layout, which can exceed Antigravity's 24,000-byte auto-injection cap and lacks
  compiler-managed `docs/standards/` pointers.
- **Legacy `claude/` retirement:** `dev-standards` still carries legacy `claude/`
  templates/helpers from before the adapter architecture (ADR-0004). Removing them
  eliminates dual maintenance and dead code paths.

Constraints:
- Single-repo generation must reuse the same canonical standards, `<24 KB` byte-size
  gate, and `--check` drift detection as workspaces (no parallel template system).
- Do not break existing repos that have not yet migrated; provide a clean migration
  path (e.g., `dev-standards generate` opt-in or repo manifest).
- Audit all references to `claude/` across `dev-standards` (scripts, tests, docs,
  ADRs) before deleting it.

Out of scope: migrating all 6+ existing LifeOS repos in this session (pilot on one
standalone repo, e.g., `dev-standards` itself or `lifeos-core`).

## Relevant Specs / Schemas / Examples

### Single-Repo Layout Target

```text
<repo-root>/
  AGENTS.md                        # Compact bootstrap (<18 KB warn, <24 KB hard cap)
  CLAUDE.md                        # @AGENTS.md (when claude flavor enabled)
  docs/
    STATUS.md                      # Next Steps & Technical Debt
    standards/                     # Compiler-managed on-demand standards
  .session/
    archive/review-log-<year>.md   # Append-only Review Log
```

## Instructions:

1. Create feature/dev-standards-single-repo-cleanup off develop in dev-standards.
Set this file active and add a run.
2. Settle Q1–Q2 with Paul before editing templates or deleting claude/.
3. Extend the Phase 2 compiler to support single-repo targets (omitting workspace-only
sections like multi-repo additionalDirectories, --add-dir launch helpers, and
.code-workspace while keeping bootstrap AGENTS.md, docs/standards/,
generate --check, and validate).
4. Pilot the single-repo compact layout on one standalone repo (e.g., dev-standards
itself) and verify AGENTS.md stays under 18,000 bytes, generate --check exits 0,
and validate passes.
5. Audit all references to claude/ in dev-standards, migrate any remaining active
utilities into the adapter/compiler modules, and remove the legacy claude/
directory.
6. Update dev-standards README, ARCHITECTURE, and Review Log
(.session/archive/review-log-2026.md); run full test suite and session-lint.

## Ledger

```yaml session-ledger
runs:
  - date: 2026-12-23
    surface: claude-code-cli@cranston-llm
    summary: >-
      Settled Q1-Q2, extended the compiler and validate to single repos, added migrate,
      moved this repo to the compact layout, and retired claude/ behind a git tag.
    commits:
      - dev-standards@014f1ec
outcome:
  status: met
  note: >-
    All six checks pass. The other repos and the six full-layout workspaces were not
    touched; they move when someone runs migrate or generate there.
decisions:
  - id: D1
    status: accepted
    origin: user
    text: >-
      Extend the compact bootstrap AGENTS.md + docs/standards/ layout to standalone
      single repos and retire the legacy claude/ directory in dev-standards.
  - id: D2
    status: accepted
    origin: user
    answers: ["#Q1"]
    adr: ADR-0006
    text: >-
      Every kind of repo uses `repo-standards.yaml` at its root, with the same standards
      and agents schema as a workspace and `[claude]` as the default.
  - id: D3
    status: accepted
    origin: user
    answers: ["#Q2"]
    text: >-
      The pilot is dev-standards itself. Next Steps and Technical Debt go to
      docs/STATUS.md, the Review Log to the archive, long notes to docs/.
  - id: D4
    status: accepted
    origin: user
    adr: ADR-0006
    text: >-
      Freeze claude/ in the pushed tag `legacy-claude-v1`, point
      refresh-dev-standards.sh at it, and remove claude/ from develop now.
  - id: D5
    status: accepted
    origin: user
    adr: ADR-0006
    text: >-
      The compact layout is the only workspace layout. Existing workspaces change on
      their next generate and are not touched in this session.
  - id: D6
    status: accepted
    origin: agent
    text: >-
      Migration is its own command that needs a clean git tree, renders in a scratch
      folder first and commits nothing. generate refuses an unmigrated AGENTS.md.
  - id: D7
    status: accepted
    origin: agent
    text: >-
      Two historical documents in the package folder were moved to .session/archive/
      rather than deleted.
questions:
  - id: Q1
    status: resolved
    text: >-
      How should a standalone repo declare its enabled agent flavors and standards
      profile? Proposed: a lightweight `repo-standards.yaml` (or `[tool.dev-standards]`
      in `pyproject.toml`) using the same `agents.enabled` schema as `workspace.yaml`,
      defaulting to `[claude]`.
  - id: Q2
    status: resolved
    text: >-
      Which standalone repo should serve as the Phase 4 pilot? Proposed: `dev-standards`
      itself (self-hosting the compact layout and `--check` in CI).
findings:
  - id: F1
    kind: confirmation
    text: >-
      migrate ran on scratch clones of 16 repos. A line-by-line comparison found only the
      moved section headings missing. Three repos (lifeos-ingestor, lifeos-schemata,
      lifeos-synaptex) stay above 24,000 bytes because of their own text.
  - id: F2
    kind: bug
    text: >-
      setup-project.sh wrote the description unescaped into pyproject.toml, so quotes in
      it broke the scaffold. Fixed, and confirmed with a real run against a local bare
      repo.
  - id: F3
    kind: drift
    text: >-
      On scratch clones of the workspaces, lifeos-jobs ends at 24,807 bytes on the
      compact layout, over the limit, until its Notes shrink. lifeos-reporting does not
      generate because it lists the missing repo lifeos-mcp.
  - id: F4
    kind: drift
    text: >-
      llm-stack cannot be migrated until its Project-Specific heading is restored.
checks:
  - id: C1
    result: pass
    text: >-
      `dev-standards generate` and `generate --check` support standalone single-repo
      targets with the compact <24 KB bootstrap AGENTS.md and docs/standards/ layout.
  - id: C2
    result: pass
    text: >-
      `dev-standards validate` runs cleanly on a standalone single-repo target.
  - id: C3
    result: pass
    text: >-
      Pilot standalone repo is migrated, under 18,000 bytes for AGENTS.md, and passes
      `generate --check` and `validate`.
  - id: C4
    result: pass
    text: >-
      Legacy `claude/` directory is removed with zero dangling references in code,
      tests, or docs.
  - id: C5
    result: pass
    text: >-
      Full `dev-standards` test suite passes.
  - id: C6
    result: pass
    text: >-
      README, ARCHITECTURE, and Review Log updated; session-lint passes on this file.
debt:
  - id: T1
    scope: this_repo
    text: >-
      Unmigrated repos get no rule updates. Delete refresh-dev-standards.sh when the last
      one has moved.
  - id: T2
    scope: other_repo
    target_repo: lifeos-mcp
    text: >-
      The strategic review reads Next Steps from the project document; for a migrated
      repo it must also read docs/STATUS.md.
  - id: T3
    scope: this_repo
    text: >-
      A real (not dry) run of setup-project.sh has no automated test.
blockers: []
produced:
  - {kind: ADR, ref: .session/specs/adr/0006-one-compact-layout-for-repos-and-workspaces.md, repo: dev-standards}
  - {kind: PythonModule, ref: dev_standards/workspace/migrate.py, repo: dev-standards}
```
