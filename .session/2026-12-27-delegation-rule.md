---
schema_version: 1
id: 2026-12-27-delegation-rule
title: A rule that sends code-writing to the local model
status: active
status_reason: null
created: 2026-12-27
repos:
  - {name: dev-standards, role: primary}
  - {name: lifeos-harness, role: reference}
branch: feature/delegation-rule
links:
  depends_on:
    - lifeos-harness/2026-12-26-delegate-command
  supersedes: []
  split_from: null
  references:
    - lifeos-harness/docs/usage_instructions.md
---
# A rule that sends code-writing to the local model

## Goal

Every agent that opens a Python repo or a workspace knows that low-level code goes to the local
model through `lifeos-harness delegate`, and how to do it. **Done when** the rule and the detailed
standard are reviewed by Paul, merged, and rendered in the registered repos and the workspaces.

## Context & Constraints

This is T1 of `lifeos-harness/2026-12-26-delegate-command`. A rule cannot force an agent, so a skipped
delegation must be visible (D3), and the `Delegated-Model` commit trailer lets the share be counted.

Out of scope: a hook that enforces the rule, and changes to the harness.

## Instructions

1. Install `lifeos-harness` on the PATH and check it from another folder.
2. Write the bootstrap rule and the detailed standard. Lint, render here and run the tests.
3. Paul reviews both texts.
4. Merge to develop and push. Run `dev-standards refresh run`, and `generate` in the workspaces.
5. After two weeks (2027-01-10) count the commits with a `Delegated-Model` trailer.

## Ledger

```yaml session-ledger
runs:
  - date: 2026-12-27
    surface: claude-code-cli@cranston-llm
    summary: Installed the command, wrote the rule and the standard, rendered them in this repo only.
    commits: []
outcome: null
decisions:
  - id: D1
    text: >-
      Workspaces do not list lifeos-harness to delegate. The command is installed as an editable uv
      tool and finds its own config.
    status: accepted
    origin: user
  - id: D2
    text: >-
      The rule is a mandatory bootstrap standard with an on-demand detailed standard behind it. Both
      apply to the python base only, because delegate needs a .venv and tests.
    status: proposed
    origin: agent
  - id: D3
    text: >-
      An agent that writes delegable code itself says why in one line. The rule exempts the model that
      does a delegated task.
    status: proposed
    origin: agent
questions: []
findings:
  - id: F1
    kind: confirmation
    text: >-
      After uv tool install --editable, delegate --check-only on a scratch task ran to check_passed
      from an unrelated workspace. A run with the model has not been done through the installed
      command.
  - id: F2
    kind: confirmation
    text: >-
      generate --check with the rule: every repo and workspace stays under 24,000 bytes except the
      workspace lifeos-jobs (26,173). infra-dirthaven, llm-stack and the workspace llm-infra are on the
      ops base and do not get the rule. lifeos-hostops gets it, but has no .venv, so delegate refuses
      it.
checks:
  - id: C1
    text: The installed command runs a task check from a folder outside lifeos-harness
    result: pass
  - id: C2
    text: Standards lint and the test suite pass, and generate leaves this repo without drift
    result: pass
  - id: C3
    text: The rule is in the AGENTS.md of the registered repos and the workspaces
    result: pending
debt: []
blockers: []
produced: []
```
