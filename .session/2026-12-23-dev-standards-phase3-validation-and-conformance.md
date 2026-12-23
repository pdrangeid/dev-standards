---
schema_version: 1
id: 2026-12-23-dev-standards-phase3-validation-and-conformance
title: Multi-agent dev-standards, Phase 3. Startup self-validation & conformance reporting
status: complete
status_reason: null
created: 2026-12-23
repos:
  - {name: dev-standards, role: primary}
  - {name: lifeos-codebase-session-modeling, role: secondary}
branch: feature/dev-standards-validation-conformance
links:
  depends_on:
    - dev-standards/2026-12-22-dev-standards-phase2-adapters-and-compiler
  supersedes: []
  split_from: dev-standards/2026-12-22-dev-standards-multi-agent-architecture
  references:
    - .session/2026-12-22-dev-standards-multi-agent-architecture.md
    - .session/2026-12-22-dev-standards-phase1-canonical-and-bootstrap.md
    - .session/2026-12-22-dev-standards-phase2-adapters-and-compiler.md
    - lifeos-codebase-session-modeling/workspace.yaml
---
# Multi-agent dev-standards, Phase 3. Startup self-validation & conformance reporting

## Goal

Implement static workspace environment validation (`dev-standards validate`), wire the
agent startup self-attestation protocol into the bootstrap `AGENTS.md` template, and
emit a lightweight conformance report (human-readable and JSON) backed by Pydantic
models ready for future Neo4j graph ingestion. Done when C1–C7 pass and both Claude
Code and Antigravity execute startup validation cleanly on
`lifeos-codebase-session-modeling`.

## Context & Constraints

Phases 1 and 2 established the canonical standards model, compact `<24 KB` bootstrap
`AGENTS.md`, versioned agent adapters (`claude`, `agy`, `copilot`), and drift detection
(`dev-standards generate --check`). Phase 3 closes the loop so an agent never silently
assumes standards are active simply because an `AGENTS.md` file exists on disk.

Core constraints carried from the umbrella plan (see D1–D3):
- **Two complementary checks (D1):**
  1. **Static environment validation (`dev-standards validate --agent <name>`):**
     Deterministic CLI check verifying agent declaration in `workspace.yaml`,
     agent-specific config presence, required generated instruction files, MCP
     definitions and accessibility, required plugins/symlinks/shims (e.g., `agy`
     workspace plugin), drift consistency with canonical sources (reusing Phase 2's
     `generate --check`), and known runtime limitations from the adapter spec.
  2. **Agent self-attestation (in `AGENTS.md`):** Instructs the agent at session start
     to identify its runtime, run `dev-standards validate`, identify applicable
     standards and supporting instructions, report missing or unsupported capabilities,
     and warn the user before substantive work if the environment is not fully
     configured.
- **Explicit 4-state outcomes (D2):** Every check resolves to `PASS`, `WARN`, `FAIL`,
  or `UNKNOWN` (when the runtime cannot independently verify whether a requirement is
  active, such as silent instruction ingestion).
- **Non-blocking by default (D3):** Startup warnings inform the developer before
  substantive edits without hard-blocking the session unless `--strict` is passed (for
  CI).
- **Graph-ready data model:** Structure validation results in Pydantic so a later
  ingestion pipeline can map `Standard`, `AgentAdapter`, `Workspace`, `Repository`,
  `ValidationResult`, and compliance evidence into Neo4j without redesigning the schema.

Out of scope: Neo4j graph ingestion of conformance reports (future phase) and runtime
IDE plugin development.

## Relevant Specs / Schemas / Examples

### Check Outcome Enum

| Status | Meaning |
|---|---|
| `PASS` | Configuration and required artifacts validated |
| `WARN` | Partial configuration, emulated capability, or optional item missing |
| `FAIL` | Required configuration or artifact is missing or invalid |
| `UNKNOWN` | Runtime cannot independently establish whether a requirement is active |

### Sample Conformance Report (`dev-standards validate --agent claude`)

```text
DEV-STANDARDS ENVIRONMENT REPORT
Workspace: lifeos-codebase-session-modeling
Agent: Claude Code (claude)
Declared: Enabled

[PASS]    AGENTS.md present (14,820 bytes; within 24,000-byte cap)
[PASS]    Canonical MCP configuration valid (.mcp.json)
[PASS]    Workspace configuration synchronized (generate --check clean)
[PASS]    Required session standards available (docs/standards/)
[WARN]    Optional skill not installed
[UNKNOWN] Runtime instruction ingestion not independently verifiable

Overall: PARTIALLY CONFORMANT
```

### Pydantic Conformance Model (Graph-Ready)
```python
class CheckStatus(str, Enum):
    PASS = "PASS"
    WARN = "WARN"
    FAIL = "FAIL"
    UNKNOWN = "UNKNOWN"

class ConformanceLevel(str, Enum):
    CONFORMANT = "CONFORMANT"
    PARTIALLY_CONFORMANT = "PARTIALLY CONFORMANT"
    NON_CONFORMANT = "NON-CONFORMANT"

class CheckResult(BaseModel):
    check_id: str
    standard_id: str | None = None
    capability: str | None = None
    status: CheckStatus
    message: str
    evidence: str | None = None

class EnvironmentReport(BaseModel):
    workspace: str
    agent: str
    adapter_version: str
    declared: bool
    timestamp: datetime
    checks: list[CheckResult]
    overall: ConformanceLevel
```

## Instructions: 

1. Create feature/dev-standards-validation-conformance off develop in dev-standards
(and in lifeos-codebase-session-modeling for the pilot verification). Set this
file active and add a run.
2. Settle Q1–Q3 with Paul before implementing the validator and report formatters.
3. Add the Pydantic validation models (CheckStatus, ConformanceLevel, CheckResult,
EnvironmentReport) in dev-standards with unit tests covering overall rollup logic
(FAIL -> NON-CONFORMANT, any WARN/UNKNOWN without FAIL ->
PARTIALLY CONFORMANT, all PASS -> CONFORMANT).
4. Implement dev-standards validate --agent <claude|agy|copilot> [--format text|json] [--strict]:
Check agent declaration in workspace.yaml.
Check agent-specific config, plugins, symlinks, and shims via the Phase 2 adapter
(including agy plugin validate --strict when agy is installed).
Check required generated instruction files (AGENTS.md size + docs/standards/).
Check .mcp.json validity and command/env accessibility.
Invoke Phase 2's generate --check in-process to verify canonical-to-generated
sync.
Surface known runtime limitations and emulated/unsupported capabilities from
the adapter spec as WARN or UNKNOWN (or FAIL if required: true and
unsupported).
5. Replace the Phase 1 validation stub in AGENTS.bootstrap.md.j2 with the concise
5-step agent self-attestation protocol (identify runtime, run dev-standards validate,
identify applicable standards, report missing/unsupported capabilities, warn user
non-blockingly before proceeding). Re-check that AGENTS.md stays well under
18,000 bytes.
6. validate and explicitly flag mismatched global agy plugin prefixes and Copilot workspace-level write-policy limitations as WARN / UNKNOWN
7. Leave single-repo compact AGENTS.md layout and retiring claude/ for Phase 4
8. Regenerate lifeos-codebase-session-modeling via dev-standards generate and
verify dev-standards validate for both claude and agy (and --format json).
Test a live session startup in Claude Code and agy to confirm both agents run the
self-attestation check and report accurately.
9. Update dev-standards README, ARCHITECTURE, and Review Log
(.session/archive/review-log-2026.md); run unit tests and session-lint.

## Ledger

```yaml session-ledger
runs:
  - date: 2026-12-23
    surface: claude-code-cli@cranston-llm
    summary: >-
      Built the conformance package, `validate`, the startup protocol and adapter checks;
      verified live in Claude Code and agy; fixed the agy launcher's rule handling.
    commits: [dev-standards@9c94a82, lifeos-codebase-session-modeling@e63252b]
outcome:
  status: met
  note: >-
    C1-C7 pass. Copilot was checked through its report only, not in VS Code.
decisions:
  - id: D1
    status: accepted
    origin: carried
    carried_from: dev-standards/2026-12-22-dev-standards-multi-agent-architecture#D5
    text: >-
      Pair static CLI environment validation (`dev-standards validate`) with an
      AGENTS.md startup self-attestation protocol so agents never silently assume
      standards are active.
  - id: D2
    status: accepted
    origin: user
    text: >-
      Every validation check resolves to PASS, WARN, FAIL, or UNKNOWN, rolling up to
      CONFORMANT, PARTIALLY CONFORMANT, or NON-CONFORMANT.
  - id: D3
    status: accepted
    origin: user
    text: >-
      Startup validation warnings are non-blocking by default for interactive
      development; CI can opt into failing exit codes via `--strict`.
  - id: D4
    status: accepted
    origin: user
    answers: ['#Q1']
    adr: ADR-0005
    text: >-
      Exit 1 on FAIL; --strict adds WARN; --fail-on-unknown adds UNKNOWN. Emulated
      capabilities are UNKNOWN, so --strict can pass.
  - id: D5
    status: accepted
    origin: user
    answers: ['#Q2']
    adr: ADR-0005
    text: >-
      Detect only claude (CLAUDECODE) and agy (ANTIGRAVITY_AGENT). With neither or both
      set, validate every enabled agent. Copilot passes --agent copilot.
  - id: D6
    status: accepted
    origin: user
    answers: ['#Q3']
    adr: ADR-0005
    text: >-
      JSON goes to stdout, with an optional --out <path>.
  - id: D7
    status: accepted
    origin: user
    adr: ADR-0005
    text: >-
      A required capability that a runtime does not support is WARN, not FAIL. Settles the
      conflict between instructions 4 and 6.
  - id: D8
    status: accepted
    origin: user
    adr: ADR-0005
    text: >-
      Agents reach the command through `uv tool install --editable`, so AGENTS.md uses the
      plain command with a manual fallback.
  - id: D9
    status: accepted
    origin: user
    adr: ADR-0005
    text: >-
      generate pre-approves only `dev-standards validate` in the Claude and agy settings.
  - id: D10
    status: accepted
    origin: agent
    adr: ADR-0005
    text: >-
      --out replaces only an earlier report and needs a .json name, because the agy allow
      rule also covers extra arguments.
  - id: D11
    status: accepted
    origin: agent
    adr: ADR-0005
    text: >-
      The agy launcher passes the union of the user's permission lists and the
      workspace's.
questions:
  - id: Q1
    status: resolved
    text: >-
      Exit code behavior for `dev-standards validate`. Proposed: default mode exits 0
      on PASS/WARN/UNKNOWN and 1 on FAIL; `--strict` exits 1 on FAIL or WARN (still
      allowing UNKNOWN for runtime-unverifiable checks unless `--fail-on-unknown` is
      set).
  - id: Q2
    status: resolved
    text: >-
      Auto-detecting `--agent` when omitted. Proposed: check common runtime env vars
      (e.g., Claude Code / Antigravity / Copilot env markers) if `--agent` is omitted,
      falling back to validating all agents declared in `workspace.yaml`.
  - id: Q3
    status: resolved
    text: >-
      Should `--format json` write to stdout only, or also support `--out <path>` for
      CI artifacts and future Neo4j conformance ingestion? Proposed: stdout by default,
      with optional `--out <path>`.
findings:
  - id: F1
    kind: confirmation
    text: >-
      In the VS Code terminal, GEMINI_CLI_* and COPILOT_* variables are present in the
      shell of Claude Code, so they identify no agent.
  - id: F2
    kind: bug
    text: >-
      agy 1.6.3 --settings replaces each permission list of the user's settings. The first
      version of this session's allow rule therefore dropped the user's global allow rules
      (read-cypher was refused). Fixed by D11.
  - id: F3
    kind: confirmation
    text: >-
      agy chained the startup check with other commands, which its allow rule does not
      cover. After the text said to run it alone, both of two full startups ran it
      cleanly.
  - id: F4
    kind: confirmation
    text: >-
      Headless agy stops at the first command it would have to ask about, so its report
      was read from runs limited to the validation step. Claude Code completed the full
      startup.
  - id: F5
    kind: confirmation
    text: >-
      On agy 1.6.3 a no-op write-cypher through the launcher is still refused in headless
      mode, and the write rule still matches workspace-mcp_neo4j.
checks:
  - id: C1
    result: pass
    text: >-
      Pydantic conformance models (CheckStatus, ConformanceLevel, CheckResult,
      EnvironmentReport) exist with unit tests for rollup logic and JSON serialization.
  - id: C2
    result: pass
    text: >-
      `dev-standards validate --agent <name>` checks workspace.yaml declaration,
      adapter artifacts/symlinks/plugins, AGENTS.md size, MCP validity, drift
      (`generate --check`), and adapter capability gaps.
  - id: C3
    result: pass
    text: >-
      Human-readable text report and `--format json` output both render cleanly and
      accurately reflect PASS, WARN, FAIL, and UNKNOWN outcomes.
  - id: C4
    result: pass
    text: >-
      Bootstrap AGENTS.md includes the 5-step non-blocking self-attestation protocol
      and remains under 18,000 bytes.
  - id: C5
    result: pass
    text: >-
      Both Claude Code and agy run the startup self-validation cleanly on
      lifeos-codebase-session-modeling and surface accurate conformance status.
  - id: C6
    result: pass
    text: >-
      Exit codes behave as specified in Q1 (non-blocking warnings by default, strict
      enforcement for CI).
  - id: C7
    result: pass
    text: >-
      README, ARCHITECTURE, and Review Log updated in dev-standards; unit tests and
      session-lint pass.
debt:
  - id: T1
    scope: this_repo
    text: >-
      Nothing installs the dev-standards command on a new machine.
  - id: T2
    scope: this_repo
    text: >-
      agy also loads the sibling repos' rule files and cuts them at a token budget; Phase
      4's compact layout should help.
  - id: T3
    scope: this_repo
    text: >-
      Ingest `validate --format json` reports into Neo4j (out of scope here).
blockers: []
produced:
  - {kind: ADR, ref: .session/specs/adr/0005-environment-validation-and-self-attestation.md, repo: dev-standards}
  - {kind: PythonModule, ref: dev_standards/conformance, repo: dev-standards}
```
