---
id: std-documentation-currency
title: Documentation currency
classification: mandatory
applies_to:
- code
- workspace
load_mode: on-demand
order: 80
summary: When README.md and ARCHITECTURE.md must be brought up to date, and what to check.
read_when: A module, command, flag, config key or data flow starts working or changes
sources:
- claude/base-src/common.md#Documentation Currency
---
# Documentation currency

`README.md` and `ARCHITECTURE.md` are live artifacts, not one-time scaffolding. They
must match what the code does. After work that produces any of these, and before the
session closes, offer to update them:

- A working new module or command
- A validated MVP or end-to-end flow
- A significant refactor that changes how components interact
- A new CLI argument, config key, or output format

Ask once, naming what now works, for example: "We just got X working. Want me to update
README.md / ARCHITECTURE.md to reflect this before we close out?"

## What to check when updating

- README Quick Start: does the example command still work as written?
- README Workflow section: does it reflect current pipeline steps?
- ARCHITECTURE.md Data Flow: does the diagram match current reality?
- ARCHITECTURE.md Component table: any new modules to add?
- `docs/usage_instructions.md`: any new flags, args, or config keys?

## What not to do

- Don't prompt after every small change, only after validated, working functionality
- Don't rewrite sections that are still accurate
- Don't update docs speculatively for features not yet working
- Don't ask mid-session; wait until the user signals something is working
