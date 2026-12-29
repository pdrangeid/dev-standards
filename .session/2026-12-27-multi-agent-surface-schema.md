---
schema_version: 1
id: 2026-12-27-multi-agent-surface-schema
title: Support non-Claude runtimes in session-ledger runs[].surface schema
status: complete
status_reason: null
created: 2026-12-27
repos:
  - {name: dev-standards, role: primary}
  - {name: llm-infra, role: reference}
branch: feature/multi-agent-surface-schema
links:
  depends_on: []
  supersedes: []
  split_from: null
  references:
    - dev-standards/.session/specs/adr/0001-governed-graph-extractable-session-files.md
    - llm-infra/.session/2026-12-24-muse-glimmer-onboarding.md
---
# Support non-Claude runtimes in session-ledger runs[].surface schema

## Goal

Update `Surface` in `dev_standards/session_schema/models.py` (and the exported JSON Schema,
tests, and docs) so `session-lint` accepts multi-agent runtimes such as `agy-cli@cranston-llm`,
`agy-ide@<host>`, `agy-app@<host>`, `copilot-ide@<host>`, `copilot-cloud`, and future
agent adapters alongside existing Claude surfaces, while continuing to reject unstructured
values like bare `"vim"` or `"agy"`. Done = `pytest`, `ruff`, `black --check`, schema drift
test, and `session-lint` against both `dev-standards/.session/` and
`llm-infra/.session/2026-12-24-muse-glimmer-onboarding.md` all pass.

## Context & Constraints

- **Origin (`llm-infra/2026-12-24-muse-glimmer-onboarding#F8`, `#T2`):** During the first
  end-to-end `agy` multi-agent test in `llm-infra`, closing the session failed `session-lint`
  with 1 error (`ledger-schema`, `runs.0.surface`) because the v1 pattern only permits
  `claude-code-cloud`, `web`, `human`, and `claude-code-(?:ide|cli)@[a-z0-9.-]+`.
- **Versioning rule (`AGENTS.md`, ADR-0001):** ADR-0001 states that a schema change is a
  versioned event (`schema_version: 2`, keeping v1 readable). However, widening `Surface` is
  strictly backwards-compatible, and closed `schema_version: 1` files such as
  `llm-infra/2026-12-24-muse-glimmer-onboarding` cannot be edited after close. Resolve
  **Q1** before changing models or exporting schemas.
- **Keep negative validation intact:** `tests/test_session_models.py` expects bare values
  like `"vim"` to fail. Any updated pattern must enforce `<agent>-(cli|ide|app)@<host>` or
  `<agent>-cloud` (plus `web` and `human`).
- **Single source of truth:** Never hand-edit `schemas/session-ledger.v1.schema.json`;
  update `dev_standards/session_schema/models.py` and run
  `uv run session-schema export --out schemas/`.
- **Out of scope:** Changing `dev_standards/adapters/`, adding new agent adapters, or
  modifying closed session files in other repos.

## Relevant Specs / Schemas / Examples

Current definition in `dev_standards/session_schema/models.py` (lines 29–34):

```python
Surface = Annotated[
    str,
    StringConstraints(
        pattern=r"^(?:claude-code-cloud|web|human|claude-code-(?:ide|cli)@[a-z0-9.-]+)$"
    ),
]
```

Candidate patterns (decide in **Q2**):

1. **Generic agent slug (recommended — zero schema churn per new adapter):**
   ```regex
   ^(?:web|human|[a-z][a-z0-9-]*-cloud|[a-z][a-z0-9-]*-(?:cli|ide|app)@[a-z0-9.-]+)$
   ```
   - Accepts: `web`, `human`, `claude-code-cloud`, `claude-code-cli@pmd-office`,
     `claude-code-ide@cranston-llm`, `agy-cli@cranston-llm`, `agy-ide@cranston-llm`,
     `agy-app@workstation`, `copilot-ide@cranston-llm`, `copilot-cloud`,
     `opencode-cli@cranston-llm`.
   - Rejects: `vim`, `agy`, `agy@cranston-llm`, `agy-cli@`, `AGY-cli@host`, `-cli@host`,
     `agy-web@host`.

2. **Strict allowlist tied to known agent prefixes:**
   ```regex
   ^(?:web|human|(?:claude-code|agy|copilot)-(?:cloud|(?:cli|ide|app)@[a-z0-9.-]+))$
   ```

Affected files:
- `dev_standards/session_schema/models.py` (`Surface` pattern, plus v2 handling if Q1 picks v2)
- `schemas/session-ledger.v1.schema.json` (exported via `uv run session-schema export --out schemas/`)
- `tests/test_session_models.py` (positive + negative `Surface` cases)
- `tests/test_schema_drift.py` (verify committed schema matches models)
- `standards/` (only if canonical docs mention the surface format; verify with grep)

## Instructions

1. Run `dev-standards validate` and read `AGENTS.md`, `docs/STATUS.md`,
   `docs/standards/python-tooling.md`, and `.session/specs/adr/0001-governed-graph-extractable-session-files.md`.
   Branch `feature/multi-agent-surface-schema` off `develop`. Pause to resolve **Q1** and **Q2**.
2. Update `Surface` in `dev_standards/session_schema/models.py` per the accepted decisions
   for Q1 and Q2. Check `standards/` and `docs/` for any stale Claude-only `surface` examples
   and update them (running `dev-standards standards lint` and `dev-standards generate` if
   `standards/` changed).
3. Re-export the JSON Schema with `uv run session-schema export --out schemas/` (C1).
4. Add unit tests in `tests/test_session_models.py` covering `agy-cli@cranston-llm`,
   `agy-ide@cranston-llm`, `agy-app@workstation`, `copilot-ide@host`, `copilot-cloud`, and
   negative cases (`vim`, `agy`, `agy@host`, `agy-cli@`, `AGY-cli@host`) (C2).
5. Run `uv run pytest`, `uv run ruff check .`, and `uv run black --check .` (C2, C3).
6. Run `uv run session-lint .session/` in `dev-standards` and
   `uv run session-lint ~/workspaces/llm-infra/.session/` to confirm
   `2026-12-24-muse-glimmer-onboarding.md` now passes with 0 errors (C4).
7. Offer an ADR update or addendum if Q1 amends ADR-0001's versioning rule for strictly
   additive pattern widenings, update the Review Log and `docs/STATUS.md`, close this
   session ledger, and commit on `feature/multi-agent-surface-schema`.

## Ledger

```yaml session-ledger
runs:
  - date: 2026-12-29
    surface: claude-code-cli@cranston-llm
    summary: >-
      Widened Surface in v1 to any agent slug, exported the schema, added accepted and rejected
      cases, and updated the versioning rule in AGENTS.md and docs/dev-notes.md.
    commits: [dev-standards@c612b69]
outcome:
  status: met
  note: C1-C4 pass.
decisions:
  - id: D1
    text: Preserve all existing valid v1 surfaces (web, human, claude-code-cloud, claude-code-(ide|cli)@<host>) and continue rejecting unstructured bare strings like 'vim' or 'agy'.
    status: accepted
    origin: user
  - id: D2
    text: >-
      The wider pattern is made in v1. Every valid v1 file stays valid with the same meaning, so it
      needs no schema_version 2. Any other schema change still does.
    status: accepted
    origin: user
    answers: ["#Q1"]
  - id: D3
    text: Any agent slug that fits the pattern is accepted. There is no list of known agents.
    status: accepted
    origin: user
    answers: ["#Q2"]
questions:
  - id: Q1
    text: Should widening Surface be a strictly additive backwards-compatible v1 update (re-exporting session-ledger.v1.schema.json so existing v1 multi-agent sessions pass), or a schema_version 2 bump per ADR-0001?
    status: resolved
    required_before: Instruction 2
  - id: Q2
    text: Use the generic agent-slug regex (future-proof for any adapter) or a strict allowlist of known agent prefixes (claude-code|agy|copilot)?
    status: resolved
    required_before: Instruction 2
findings:
  - id: F1
    kind: bug
    text: "Carried from llm-infra/2026-12-24-muse-glimmer-onboarding#F8: session-lint rejects runs.0.surface 'agy-cli@cranston-llm' under v1 ledger-schema because Surface only allows Claude surfaces, web, and human."
  - id: F2
    kind: confirmation
    text: >-
      codebase-graph-analyzer, lifeos-core, lifeos-schemata, lifeos-synaptex and lifeos-ingestor hold no
      copy of the old pattern in code or schemas. One analyzer test fixture quotes it as text.
  - id: F3
    kind: drift
    text: >-
      The commands in C2 and C3 need the dev extra when the venv lacks it (uv run --extra dev pytest).
      They were run that way.
checks:
  - id: C1
    text: Exported JSON Schema matches Pydantic models (no schema drift)
    command: uv run session-schema export --out schemas/ && uv run pytest tests/test_schema_drift.py
    result: pass
  - id: C2
    text: Full pytest suite passes including new multi-agent positive and negative surface tests
    command: uv run pytest
    result: pass
  - id: C3
    text: Ruff and Black checks pass cleanly
    command: uv run ruff check . && uv run black --check .
    result: pass
  - id: C4
    text: session-lint passes with 0 errors on both dev-standards/.session/ and llm-infra/.session/ (including 2026-12-24-muse-glimmer-onboarding.md)
    command: uv run session-lint .session/ && uv run session-lint ~/workspaces/llm-infra/.session/
    result: pass
debt: []
blockers: []
produced: []
```
