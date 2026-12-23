---
tags: [multi-agent, standards, single-repo, migration]
domain: dev-standards
scope: ecosystem
created: 2026-12-23
---
# ADR-0006: One compact layout for repos and workspaces; claude/ frozen at a tag

Status: accepted
Deciders: Paul Drangeid

## Context

ADR-0003 gave workspaces a compact `AGENTS.md`. Single repos kept the inline one, which Antigravity
cuts off at 24,000 bytes, and every rule had to be kept in both `claude/` and `standards/`. Seventeen
repos still refresh from `claude/`. Decisions D2-D5 in
`.session/2026-12-23-dev-standards-phase4-single-repo-and-cleanup.md` lead here.

## Options Considered

1. Keep `claude/` until every repo has moved — rejected because of the double upkeep.
2. Declare a repo's needs in `[tool.dev-standards]` in `pyproject.toml` — rejected because ops repos
   have no `pyproject.toml`.
3. `repo-standards.yaml` for every repo, `claude/` frozen in a git tag — chosen.

## Decision

A repo declares its base, modules and agents in `repo-standards.yaml`. It goes through the same plan
engine, standards, size limit and `validate` as a workspace. The compact layout is the only one;
`layout: full` is an error. `claude/` leaves the tree and stays readable at the tag
`legacy-claude-v1`, where `refresh-dev-standards.sh` reads it. `dev-standards migrate` moves a repo
over, one at a time and only when someone runs it.

## Consequences

- A rule lives in one place.
- Unmigrated repos keep working but get no rule updates. The tag must not move while they exist.
- A checkout of the old refresh script reads `claude/` from `develop` and fails there without
  writing. Pull first.
- A workspace on the full layout changes to the compact one on its next `generate`.
- Next Steps and Technical Debt leave `AGENTS.md`, so tools that parse them there must read
  `docs/STATUS.md`.
- `setup-project.sh` can no longer be downloaded and run on its own.

## Revisit Triggers

- The last repo with a legacy header is migrated: delete `refresh-dev-standards.sh`.
