---
id: std-branch-promotion
title: Branches and promotion gates
classification: mandatory
applies_to: [code, workspace]
load_mode: bootstrap
section: principles
order: 20
summary: Where agents may commit, and which promotions only a human performs.
sources:
  - claude/base-src/common.md#Working Conventions (Claude Collaboration)
---
- `main` is stable, `develop` is integration, and all active work happens on `feature/*`.
- You may commit on `feature/*` and `develop`. Never merge or push to `main`: that is
  always a deliberate human action.
- Merge with `--no-ff`. Commit before ending a session.
