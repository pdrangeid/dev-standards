---
id: std-engineering-guardrails
title: Engineering guardrails
classification: mandatory
applies_to: [code, workspace]
load_mode: bootstrap
section: principles
order: 10
summary: Secrets, configuration, failure handling, honesty about scope and documentation.
sources:
  - claude/base-src/common.md#What NOT to Do (Base Rules)
---
- Never hardcode paths, credentials or environment values in source code or scripts.
  Secrets live only in gitignored `.env` files; commit an `.env.example` with names only.
- Never log, print or commit a secret.
- Never let one bad record crash a whole run. Catch it, log it, continue, and report every
  skipped or failed item at the end.
- When you hit a constraint or an out-of-scope boundary, say so. Never work around it
  silently.
- Never edit inside a `GENERATED` region or a generated file. Change its source and render
  again.
- Keep `README.md` and `ARCHITECTURE.md` true to what the code does.
- Report check results as they are: a check that failed or was not run is recorded that way.
