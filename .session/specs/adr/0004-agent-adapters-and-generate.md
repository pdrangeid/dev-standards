---
tags: [multi-agent, adapters, workspace, compiler]
domain: dev-standards
scope: ecosystem
created: 2026-12-23
---
# ADR-0004: Agent adapters behind one `generate`, with a committed manifest

Status: accepted
Deciders: Paul Drangeid

## Context

A workspace may be used from Claude Code, Antigravity (`agy`) or Copilot, and each wants its own
files. The workspace tool wrote Claude's files unconditionally, and the agy plugin was made by
hand. Decisions D1-D8 in
`.session/2026-12-22-dev-standards-phase2-adapters-and-compiler.md` lead here.

## Options Considered

1. A separate compiler next to `workspace render` — rejected because two writers of the same
   files would drift apart.
2. Vendor capabilities in `workspace.yaml` — rejected because each workspace would repeat facts
   that change with a vendor release.
3. Finding stale files from a fixed path list, with no manifest — rejected because a hand-made
   file at one of those paths would look stale, and the cause of a difference would be a guess.
4. One plan built from adapters, plus a committed manifest — chosen.

## Decision

Each runtime is one module in `dev_standards/adapters/` that implements `AgentAdapter`: a
version-pinned `AdapterSpec`, `render`, `gitignore`, `owns` and `release`. `workspace.yaml`
says which agents are enabled (default `[claude]`) and what the workspace requires; vendor facts
stay in the adapter. `dev-standards generate` is the only writer; `workspace render` and
`workspace check` call it. `.dev-standards-manifest.json` is committed and holds relative paths
and source hashes only. It is a hint: a listed path is touched only if an adapter owns it. MCP
servers are edited in `workspace.yaml`; `.mcp.json` is generated and every agent reads it. Do not
write a runtime's files from anywhere but its adapter, and do not declare a capability from
memory: run it, or cite the docs through `evidence`.

## Consequences

- Turning an agent off deletes what was generated whole and strips only our keys from shared
  JSON files. Hand-written content stays.
- Machine-specific files are gitignored, so a fresh clone needs one `generate`.
- agy has no workspace permission file. The MCP write policy holds only when agy is started
  with `.agents/agy/launch.sh`; a plain `agy` ignores it. Copilot has no equivalent at all.
- Capability gaps are shown and never fail the command. `tests/test_adapters.py` checks that
  every spec is complete, not that a vendor claim is still true.
- Work this creates: re-check the specs when a runtime is upgraded, owner unassigned.

## Revisit Triggers

- A runtime gains a workspace-level permission file (agy, Copilot).
- agy changes how it names a plugin's MCP server (`<plugin>_<server>` in 1.6.2): the write rule
  would then silently stop matching.
- A fourth runtime does not fit the `AgentAdapter` contract.
