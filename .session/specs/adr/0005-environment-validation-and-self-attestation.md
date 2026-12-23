---
tags: [multi-agent, validation, conformance, workspace]
domain: dev-standards
scope: ecosystem
created: 2026-12-23
---
# ADR-0005: Static validation plus agent self-attestation, with four outcomes

Status: accepted
Deciders: Paul Drangeid

## Context

A correct `AGENTS.md` on disk does not prove that an agent loaded it, or that its tools and
permissions work. Decisions D1-D9 in
`.session/2026-12-23-dev-standards-phase3-validation-and-conformance.md` lead here.

## Options Considered

1. Instructions only — rejected because an agent then judges its own setup from memory.
2. CLI only — rejected because no tool can see what a runtime put in the agent's context.
3. Both, with an explicit `UNKNOWN` for what neither can prove — chosen.

## Decision

`dev-standards validate` checks what a program can check. The bootstrap `AGENTS.md` tells the agent
to run it at session start, confirm the end marker itself, and warn before its first change without
blocking. Every check is `PASS`, `WARN`, `FAIL` or `UNKNOWN`. An emulated capability is `UNKNOWN`
and an unsupported one is `WARN`, never `FAIL`. Exit 1 is for `FAIL`; `--strict` adds `WARN` and
`--fail-on-unknown` adds `UNKNOWN`. An agent is detected only from a variable seen on a real run
of that runtime. `generate` pre-approves this one command, so `validate` must stay read-only: do
not add an option that writes anywhere except the guarded `--out`.

## Consequences

- The best result a CLI can report is `PARTIALLY CONFORMANT`, because ingestion is always
  `UNKNOWN`. `--strict` can still pass.
- `dev-standards` must be on `PATH` on each machine (`uv tool install --editable`).
- agy's `--settings` replaces each permission list, so the launcher passes the union of the user's
  rules and the workspace's.
- Nothing checks that an agent really followed the protocol.
- Work this creates: ingest the JSON report into Neo4j, not scheduled.

## Revisit Triggers

- A runtime exposes which instruction files it loaded.
- agy starts merging permission lists, or changes how command rules match.
