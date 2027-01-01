---
id: std-git-workflow
title: Git workflow and base prohibitions
classification: mandatory
applies_to:
- code
- workspace
load_mode: on-demand
order: 90
summary: Branch roles, promotion gates, merge style and tagging.
read_when: Branching, merging, tagging or pushing
trigger: always
---
# Git workflow and base prohibitions

## Branches and promotion

- One branch per feature. `main` is stable and `develop` is integration. Work happens on
  `feature/*` branches. `develop` takes merges, plus small session or docs commits.
- Merging or pushing to `main` is always a deliberate human action. An agent never does
  it and is never asked to.
- Use `--no-ff` merges to preserve branch history.
- Tag `main` after merging a completed feature or version. _(recommended)_
- Commit before ending a session.
- Update `ARCHITECTURE.md` when module boundaries change significantly.

## Shared contract

- `AGENTS.md` is the shared contract across sessions. Read it at the start of every
  session, before touching code.
- If a parallel session produces new conventions, update the standards before continuing
  in other sessions, so they don't drift.

## Prohibitions

- **Don't** hardcode paths, credentials, or environment values in source code or scripts
- **Don't** let `README.md` or `ARCHITECTURE.md` drift from what the code actually does
