---
tags: [session-files, schema, versioning]
domain: dev-standards
scope: ecosystem
created: 2026-12-29
---
# ADR-0007: Changes that only widen the session schema stay in v1

Status: accepted
Deciders: Paul Drangeid

## Context

ADR-0001 says that every schema change is a versioned event with `schema_version: 2`. The v1
pattern for `runs[].surface` named only Claude surfaces, so `session-lint` rejected sessions run
with agy or Copilot. Closed session files are never edited, so a v2 would not have helped the v1
files that already failed. It would also have meant a second pair of schema files and a linter that
reads both, for a change that no valid file notices.

## Options Considered

1. `schema_version: 2` for every change, as ADR-0001 says — rejected because a version number should
   tell a reader that old files need different handling, and here they do not.
2. Edit v1 whenever it is convenient — rejected because a consumer could then no longer trust that a
   v1 file means what it meant when it was written.
3. Allow a change in v1 only when it widens the schema — chosen.

## Decision

Change the v1 schema in place only if every valid v1 file stays valid and keeps the same meaning,
for example with a wider pattern. Everything else needs `schema_version: 2` and new exported files,
and the linter must keep reading v1: a removed or renamed key, a new required key, a stricter rule,
or a new meaning for an existing value. Do not call a change widening without a test that the values
accepted before are still accepted. This amends the versioning rule in ADR-0001; the rest of
ADR-0001 stands.

## Consequences

- The first use is `runs[].surface`, which now accepts `<agent>-cloud` and
  `<agent>-(cli|ide|app)@<host>` for any agent (`c612b69`, session
  `2026-12-27-multi-agent-surface-schema`, D2 and D3).
- `schema_version: 1` no longer identifies one exact schema. A consumer that keeps a copy of the
  exported JSON Schema must refresh it, or it may reject newer v1 files. On 2026-12-29 no code or
  schema in the five repos checked held a copy of the old pattern.
- Enforcement: `tests/test_schema_drift.py` checks that the exported files match the models. Nothing
  checks automatically that a change only widens; that is for the reviewer.

## Revisit Triggers

A consumer rejects or misreads a valid v1 file because of a change made under this rule.
