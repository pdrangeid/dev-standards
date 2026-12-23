---
schema_version: 1
id: 2026-12-22-dev-standards-phase2-adapters-and-compiler
title: Multi-agent dev-standards, Phase 2. Capability registry, adapters, compiler & drift detection
status: complete
status_reason: null
created: 2026-12-22
repos:
  - {name: dev-standards, role: primary}
  - {name: lifeos-codebase-session-modeling, role: secondary}
branch: feature/dev-standards-adapters-compiler
links:
  depends_on:
    - dev-standards/2026-12-22-dev-standards-phase1-canonical-and-bootstrap
  supersedes: []
  split_from: dev-standards/2026-12-22-dev-standards-multi-agent-architecture
  references:
    - .session/2026-12-22-dev-standards-multi-agent-architecture.md
    - .session/2026-12-22-dev-standards-phase1-canonical-and-bootstrap.md
    - lifeos-codebase-session-modeling/workspace.yaml
    - lifeos-codebase-session-modeling/.mcp.json
    - lifeos-codebase-session-modeling/.claude/settings.local.json
---
# Multi-agent dev-standards, Phase 2. Capability registry, adapters, compiler & drift detection

## Goal

Build the `dev-standards` multi-agent standards compiler (`dev-standards generate`) and
drift detector (`dev-standards generate --check`) backed by versioned agent adapters
(`claude`, `agy`, `copilot`) and a capability registry. A single `workspace.yaml` and
canonical `.mcp.json` + Phase 1 standards will deterministically emit only the selected
agent flavors and detect missing, modified, or stale derived files without overwriting
anything in check mode. Done when C1–C8 pass and `lifeos-codebase-session-modeling` is
reconciled and verified with clean flavor isolation.

## Context & Constraints

Phase 1 separated canonical standards from agent-specific mechanics, established the
compact `<24 KB` bootstrap `AGENTS.md`, and locked two layout decisions this compiler
implements:
- Volatile sections live in `.session/archive/review-log-<year>.md` and `docs/STATUS.md`,
  while the Repo Map stays inline in `AGENTS.md` (now generated from `workspace.yaml`).
- Detailed on-demand standards are rendered into `docs/standards/` in each consuming
  repo/workspace and covered by drift detection.

Architectural constraints carried from the umbrella plan (see D1–D4):
- **Vendor truth lives in adapters (D2):** Each adapter module declares its own
  capabilities (`native`, `emulated`, `unsupported`) pinned to supported product
  versions. `workspace.yaml` declares only workspace *requirements* (`required: true/false`)
  and enabled flavors (`agents.enabled`).
- **Derived artifacts only (D3):** `AGENTS.md`, `docs/standards/*`, `CLAUDE.md`,
  `.claude/settings.local.json`, `.agents/plugins/workspace-mcp/*`, Copilot
  `.code-workspace` / instruction pointers / `.vscode/mcp.json` shims are all compiler
  outputs. `dev-standards generate --check` must regenerate into memory or a temp
  directory, diff against disk, report which canonical source caused any difference,
  and never write files.
- **Portable `.mcp.json` (D4):** Workspace-root `.mcp.json` (`mcpServers`, standard
  `stdio`) is the single MCP source of truth across Claude Code, Antigravity, and
  Copilot. Avoid tool-specific keys (`inputs`, `envFile`, `${VAR:-default}`).
- **Permission isolation:** Never symlink permission files across agents; each adapter
  emits its own isolated scope/permission config or snippet.
- **Antigravity plugin requirement (F2):** `agy` requires
  `.agents/plugins/workspace-mcp/plugin.json` plus symlinked
  `mcp_config.json -> ../../../.mcp.json` (validated via `agy plugin validate --strict`).

Out of scope: `dev-standards validate`, startup self-attestation (`PASS`/`WARN`/`FAIL`/`UNKNOWN`),
and the conformance report (Phase 3).

## Relevant Specs / Schemas / Examples

### Workspace Manifest (`workspace.yaml`)

```yaml
agents:
  enabled: [claude, agy, copilot]   # subset allowed, e.g. [copilot] or [claude, agy]
  copilot:
    emit_vscode_mcp_shim: false     # true emits .vscode/mcp.json ("servers") for older VS Code
    emit_code_workspace: true       # emits <workspace>.code-workspace with sibling repo folders
    emit_instructions_pointer: false
  agy:
    mcp_write_policy: ask           # deny (read-only reviewer) | ask (prompted writes)

capabilities:
  instruction_files:
    required: true
  skills:
    required: false
  lifecycle_hooks:
    required: false
  mcp:
    required: true
  permission_enforcement:
    required: true
  session_protocol:
    required: true
```

### Adapter Capability Declaration (Python / Pydantic)

Each adapter (claude.py, agy.py, copilot.py) declares its vendor support matrix:
```Python
class CapabilitySupport(str, Enum):
    NATIVE = "native"
    EMULATED = "emulated"
    UNSUPPORTED = "unsupported"

class AdapterSpec(BaseModel):
    name: Literal["claude", "agy", "copilot"]
    tested_version: str
    capabilities: dict[CapabilityName, CapabilitySupport]
    notes: dict[CapabilityName, str] = {}
```

### Compiler Pipeline & Artifact Matrix
Canonical standards (Phase 1) + .mcp.json
       |
       v
Workspace manifest (workspace.yaml)
       |
       v
Standards compiler (`dev-standards generate` / `--check`)
       |
       +---- AGENTS.md (bootstrap + generated Repo Map, <24 KB)
       +---- docs/standards/*.md (copied detailed on-demand standards)
       +---- [claude]  CLAUDE.md, .claude/settings.local.json (additionalDirectories)
       +---- [agy]     .agents/plugins/workspace-mcp/{plugin.json, mcp_config.json -> ../../../.mcp.json},
       |               generated `--add-dir` launch helper, MCP permission snippet
       +---- [copilot] <workspace>.code-workspace, optional .github/copilot-instructions.md,
                       optional .vscode/mcp.json ("servers" shim)

## Instructions:
1. Create feature/dev-standards-adapters-compiler off develop in dev-standards
(and in lifeos-codebase-session-modeling for the pilot verification). Set this
file active and add a run.
2. Settle Q1–Q3 with Paul before implementing the compiler CLI.
3. Define the Pydantic models in dev-standards:
CapabilityName, CapabilitySupport (native / emulated / unsupported), and
AdapterSpec with version-pinned vendor capability declarations.
WorkspaceManifest (workspace.yaml schema) covering repos, allow_writes,
agents.enabled, per-agent options, and capabilities requirements, plus
repo-level defaults in dev-standards.
4. Implement the three agent adapters (claude, agy, copilot) behind a common
AgentAdapter protocol so future adapters (Cursor, Windsurf, Codex) drop in cleanly:
claude: renders CLAUDE.md (@AGENTS.md) and .claude/settings.local.json
(additionalDirectories from workspace.yaml).
agy: renders .agents/plugins/workspace-mcp/plugin.json, symlinks
mcp_config.json -> ../../../.mcp.json, generates an --add-dir launch helper,
and emits the recommended ~/.gemini/antigravity-cli/settings.json permission
snippet based on allow_writes / mcp_write_policy.
copilot: renders <workspace>.code-workspace (folders from workspace.yaml),
and optionally .github/copilot-instructions.md and .vscode/mcp.json (servers
schema) when flagged.
Implement the standards compiler (dev-standards generate [--agents claude,agy]):
5. Intersect workspace.yaml capability requirements against each enabled adapter's
AdapterSpec and surface any required: true gaps (emulated or unsupported).
Render AGENTS.md (with Repo Map from workspace.yaml and Phase 1's <24 KB
byte-size check) and copy detailed standards into docs/standards/.
Run only the enabled adapters; never touch or emit files for disabled flavors.
Validate .mcp.json portability (standard stdio mcpServers, no tool-specific
keys).
6. Implement drift detection (dev-standards generate --check):
Regenerate all expected outputs in memory or a temporary directory.
Compare against existing files on disk to report missing, modified, and stale
managed files, including which canonical source (workspace.yaml, .mcp.json,
or specific standard file) caused each difference.
Exit non-zero on drift and never modify files in check mode.
Pilot on lifeos-codebase-session-modeling:
Reconcile workspace.yaml (remove stale lifeos-mcp, add lifeos-schemata and
lifeos-dashboard-builder).
Run dev-standards generate and dev-standards generate --check (expect clean
exit 0).
Run agy plugin validate --strict .agents/plugins/workspace-mcp and test flavor
isolation in a temp dir (--agents copilot only, --agents claude,agy only).
8. Update dev-standards README, ARCHITECTURE, and Review Log
(.session/archive/review-log-2026.md); run unit tests and session-lint.

## Ledger

```yaml session-ledger
runs:
  - date: 2026-12-23
    surface: claude-code-cli@cranston-llm
    summary: >-
      Settled Q1-Q4 with Paul. Built the agent adapters, capability registry, manifest and
      `dev-standards generate [--agents] [--check]`; moved the pilot onto all three agents
      and tested the agy output on agy 1.6.2.
    commits:
      - dev-standards@cfa6d65
      - lifeos-codebase-session-modeling@624e7e5
outcome:
  status: met
  note: >-
    C1-C8 pass. The copilot adapter was checked against VS Code's docs, not run in VS Code.
decisions:
  - id: D1
    status: accepted
    origin: carried
    carried_from: dev-standards/2026-12-22-dev-standards-multi-agent-architecture#D2
    text: >-
      Support selectable agent flavors (claude, agy, copilot) via dev-standards defaults,
      workspace.yaml override, and CLI flag override.
  - id: D2
    status: accepted
    origin: carried
    carried_from: dev-standards/2026-12-22-dev-standards-multi-agent-architecture#D4
    text: >-
      Maintain vendor capability declarations (native/emulated/unsupported) inside
      versioned agent adapter modules; workspace.yaml declares only workspace
      requirements.
  - id: D3
    status: accepted
    origin: carried
    carried_from: dev-standards/2026-12-22-dev-standards-multi-agent-architecture#D3
    text: >-
      Treat all generated agent files and copied docs/standards/* files as derived
      compiler outputs verified by `dev-standards generate --check` (never overwriting
      in check mode).
  - id: D4
    status: accepted
    origin: user
    text: >-
      workspace.yaml is the single source of truth for sibling repo lists and write
      policy; workspace-root .mcp.json (portable stdio mcpServers) is the single source
      of truth for MCP servers across all adapters.
  - id: D5
    status: accepted
    origin: user
    answers: ["#Q1"]
    text: >-
      Commit a .dev-standards-manifest.json holding managed paths and canonical source
      hashes, with no machine-specific data. --check uses it to find stale files and to
      tell a changed source from a hand-edited output.
  - id: D6
    status: accepted
    origin: user
    answers: ["#Q2"]
    text: >-
      Default agents.enabled is [claude]; other workspaces opt in to agy or copilot.
  - id: D7
    status: accepted
    origin: user
    answers: ["#Q3"]
    text: >-
      Gitignore only machine-specific generated files, for enabled agents:
      .claude/settings.local.json, .agents/plugins/workspace-mcp/, the agy launch helper
      and <workspace>.code-workspace. The rest of .agents/ stays trackable.
  - id: D9
    status: accepted
    origin: agent
    adr: ADR-0004
    text: >-
      `generate` is the only writer; `workspace render` and `workspace check` call the same
      code. --agents replaces agents.enabled for one run and leaves the files of other
      enabled agents alone. Turning an agent off deletes files generated whole and strips
      only our keys from shared ones. Capability gaps are reported and never fatal.
  - id: D8
    status: accepted
    origin: user
    answers: ["#Q4"]
    text: >-
      MCP servers are edited in workspace.yaml mcp.servers. .mcp.json stays generated and
      is the one MCP file every adapter consumes. Narrows D4.
questions:
  - id: Q1
    status: resolved
    text: >-
      How should `dev-standards generate --check` track "stale" files (e.g., a detailed
      standard removed from canonical or an agent flavor turned off in workspace.yaml)?
      Proposed: write a small `.dev-standards-manifest.json` (listing managed paths +
      source hashes) so `--check` can detect stale managed files without flagging
      unrelated user files.
  - id: Q2
    status: resolved
    text: >-
      Default enabled flavors in `dev-standards` when `workspace.yaml` omits
      `agents.enabled`. Proposed: `[claude]` for backward compatibility with existing
      workspaces, or `[claude, agy]` if all LifeOS workspaces are moving to both.
  - id: Q3
    status: resolved
    text: >-
      Git tracking of generated files containing absolute paths
      (`.claude/settings.local.json`, `.agents/`, `agy` launch helper,
      `<workspace>.code-workspace`). Proposed: compiler ensures those paths are listed
      in `.gitignore` while committing `workspace.yaml`, `AGENTS.md`, `docs/standards/`,
      `CLAUDE.md`, and portable `.mcp.json`.
  - id: Q4
    status: resolved
    text: >-
      Is .mcp.json hand-edited, or generated from workspace.yaml mcp.servers as it is
      today (F4)? Proposed: keep it generated; the adapters all consume the rendered file.
findings:
  - id: F1
    kind: drift
    text: >-
      lifeos-codebase-session-modeling/workspace.yaml still lists lifeos-mcp (renamed to
      lifeos-synaptex) and omits lifeos-schemata and lifeos-dashboard-builder.
  - id: F2
    kind: confirmation
    text: >-
      Antigravity CLI v1.6.2 requires .agents/plugins/<name>/plugin.json alongside
      mcp_config.json for workspace-scoped MCP discovery.
  - id: F3
    kind: premise_invalid
    text: >-
      F1 no longer holds. On 2026-12-23 the pilot's workspace.yaml already lists
      lifeos-synaptex, lifeos-schemata and lifeos-dashboard-builder, and not lifeos-mcp.
  - id: F4
    kind: premise_invalid
    text: >-
      D4 calls .mcp.json the single source of truth for MCP servers, but the workspace
      tool already generates .mcp.json from workspace.yaml mcp.servers (exact version
      pin, database, read-only flag). See Q4.
  - id: F5
    kind: bug
    text: >-
      agy 1.6.2 addresses a plugin's MCP server as <plugin>_<server>. The first version of
      the write rule named mcp(neo4j/write-cypher) and never matched; it now names
      mcp(workspace-mcp_neo4j/write-cypher), and a live call was denied by that rule.
  - id: F6
    kind: confirmation
    text: >-
      agy --settings <file> applies permission rules to one session, merged with the user's
      own, without changing the global settings file. agy has no workspace permission file.
  - id: F7
    kind: confirmation
    text: >-
      VS Code's docs describe no workspace setting that denies or asks for one MCP tool, so
      the copilot adapter declares permission_enforcement unsupported.
checks:
  - id: C1
    result: pass
    text: >-
      Pydantic models for CapabilityName, CapabilitySupport, AdapterSpec, and
      WorkspaceManifest exist with unit tests; claude, agy, and copilot adapters declare
      version-pinned capabilities.
  - id: C2
    result: pass
    text: >-
      `dev-standards generate --agents copilot` emits only Copilot artifacts (no
      .claude/ or .agents/); `--agents claude,agy` emits no Copilot artifacts.
  - id: C3
    result: pass
    text: >-
      `agy` adapter emits .agents/plugins/workspace-mcp/{plugin.json, mcp_config.json}
      symlinked to ../../../.mcp.json, and `agy plugin validate --strict` passes.
  - id: C4
    result: pass
    text: >-
      `copilot` adapter emits a valid <workspace>.code-workspace matching workspace.yaml
      repos, and emits a valid .vscode/mcp.json `servers` shim when
      `emit_vscode_mcp_shim: true`.
  - id: C5
    result: pass
    text: >-
      `dev-standards generate --check` exits 0 on a freshly generated workspace, exits
      non-zero on missing/modified/stale files with canonical source attribution, and
      never writes files in check mode.
  - id: C6
    result: pass
    text: >-
      Portable .mcp.json validation and Phase 1's <24,000-byte AGENTS.md check run as
      part of generate and generate --check.
  - id: C7
    result: pass
    text: >-
      lifeos-codebase-session-modeling/workspace.yaml is reconciled, regenerated, and
      passes `dev-standards generate --check` and `agy` /mcp discovery.
  - id: C8
    result: pass
    text: >-
      README, ARCHITECTURE, and Review Log updated in dev-standards; unit tests and
      session-lint pass.
debt:
  - id: T1
    scope: this_repo
    text: >-
      Run the copilot output in VS Code; the docs do not say which folder's .mcp.json a
      multi-root window reads.
  - id: T2
    scope: this_repo
    text: >-
      The bootstrap layout for single repos and retiring claude/ (ADR-0003) are in no
      session file yet.
blockers: []
produced:
  - {kind: ADR, ref: .session/specs/adr/0004-agent-adapters-and-generate.md, repo: dev-standards}
  - {kind: PythonModule, ref: dev_standards/adapters, repo: dev-standards}
  - {kind: PythonModule, ref: dev_standards/workspace/generate.py, repo: dev-standards}
```
