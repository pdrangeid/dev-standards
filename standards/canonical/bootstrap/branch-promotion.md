---
id: std-branch-promotion
title: Branches and promotion gates
classification: mandatory
applies_to: [code, workspace]
load_mode: bootstrap
section: principles
order: 20
summary: Where agents may commit, and which promotions only a human performs.
trigger: always
---
- `main` is stable and `develop` is integration. Work happens on `feature/*` branches.
  `develop` takes merges, plus small session or docs commits.
- Never merge or push to `main`: that is always a deliberate human action.
- Merge with `--no-ff`. Commit before ending a session.
