---
schema_version: 1
id: 2026-12-23-dev-standards-docs-audit
title: Recurring documentation audit and standards-freshness check
status: draft
status_reason: null
created: 2026-12-23
repos:
  - {name: dev-standards, role: primary}
  - {name: lifeos-hostops, role: secondary}
  - {name: lifeos-jobwatch, role: reference}
branch: feature/dev-standards-docs-audit
links:
  depends_on:
    - dev-standards/2026-12-23-dev-standards-phase4-single-repo-and-cleanup
  supersedes: []
  split_from: null
  references:
    - .session/specs/adr/0005-environment-validation-and-self-attestation.md
    - .session/specs/adr/0006-one-compact-layout-for-repos-and-workspaces.md
    - docs/registry-schema.md
---
# Recurring documentation audit and standards-freshness check

## Goal

One read-only command, run on a schedule on each machine, that reports two things for every
listed repo and workspace: whether its generated standards are out of date, and whether its
hand-written docs still match the code. Cheap checks run every time. The local LLM runs only
when enough code has changed. Done when C1-C8 pass.

## Context & Constraints

Trimming `lifeos-core`'s `AGENTS.md` turned up three statements that no longer matched the
code (F1). Nothing would have found them otherwise: `generate --check` covers generated
files only, and "keep the docs current" relies on whoever is working at the time.

Constraints:
- The audit never edits, commits, pushes or switches branches in an audited repo (D3).
- It audits `origin/develop` in a clean copy, not the working checkout (F2).
- `validate` is pre-approved in agent settings and must stay read-only and fast. This is a
  separate command; do not add LLM calls to `validate`.
- Settings people edit and state the job writes are separate files (D4).
- Follow `docs/standards/logging-contract.md`: the job's log is parsed by lifeos-jobwatch.
- Doc and code text goes only to the configured local model. If it is unavailable, report the
  LLM tier as not run; never fall back to a hosted model.

Out of scope: fixing what the audit finds, automatic update branches or pull requests,
loading findings into Neo4j, and migrating the remaining repos.

## Relevant Specs / Schemas / Examples

### Two tiers

| Tier | Runs | Checks |
|---|---|---|
| 1. Deterministic | every time | `generate --check`, `validate`, `session-lint`, dead relative links, file paths named in docs that do not exist, commands named in docs that the CLI does not have |
| 2. Local LLM | when due (D5) | each factual claim in README, ARCHITECTURE, `## Project-Specific` and hand-written `docs/` against the code it is about |

Tier 2 skips generated files, `.session/`, and dated history such as review logs.

### Settings (hand-edited, name and place are Q1)

```yaml
targets:
  from_hub: true                     # every repo linked in ~/.repository_registry
  workspaces: [/home/USER/workspaces/example]
  exclude: []
audit:
  min_code_commits: 15               # proposal, see Q2
  max_age_days: 60                   # only if there is at least one code commit
llm:
  command: null                      # see Q3; no default to a hosted model
```

### State (written by the job, never by hand)

```yaml
repos:
  example-repo:
    verified_commit: <sha>           # moves only when tier 2 finished for the whole repo
    verified_at: <timestamp>
```

### Finding

```json
{"repo": "example-repo", "tier": 2, "doc": "ARCHITECTURE.md", "doc_line": 210,
 "doc_quote": "59 node labels", "code": "domains/pack.yaml", "code_line": 1,
 "code_quote": "...", "explanation": "...", "commit": "<sha>"}
```

The program, not the model, confirms that both quotes occur in the named files at that commit.
A finding that fails this is dropped and counted. This proves the evidence exists, not that
the model's conclusion is right.

## Instructions

1. Set this file active and add a run. Settle Q1-Q5 with Paul before writing code.
2. Clean up the registry hub (F3), with Paul's approval for each file replaced or removed.
3. Add the settings and state models, target discovery, and a clean checkout of
   `origin/develop` for each repo in a scratch folder.
4. Build tier 1 on the existing `generate --check`, `validate` and `session-lint` code. Do not
   reimplement them.
5. Build the due check (D5) and tier 2. Work in small pieces: one doc section plus the files
   it names per call. One failed section or repo must not stop the run.
6. Write a readable report, `--format json`, and the plain `SUMMARY` log line.
7. Measure tier 2 before scheduling it: run it on `lifeos-core` at commit `ce2c5e4`, the
   state before the three errors in F1 were corrected. Record how many of the three it finds
   and how many of its findings are wrong.
8. Add the job to lifeos-hostops `inventory/jobs.yaml` and its schedule. Put it after the
   nightly repo update and clear of the other jobs that use the local model.
9. Update README, ARCHITECTURE and `docs/usage_instructions.md`, and write an ADR.

## Ledger

```yaml session-ledger
runs: []
outcome: null
decisions:
  - id: D1
    status: accepted
    origin: user
    text: >-
      Audit the documentation for accuracy on a recurring basis with the local LLM, and
      check on the same schedule whether each repo needs a dev-standards refresh. This is
      its own session.
  - id: D2
    status: proposed
    origin: agent
    text: >-
      Two tiers. Deterministic checks run every time; the LLM is used only for claims a
      program cannot check.
  - id: D3
    status: proposed
    origin: agent
    text: >-
      Report only, for documentation and for standards drift. Automatic update branches
      wait until the reports have proved reliable.
  - id: D4
    status: proposed
    origin: agent
    text: >-
      Keep hand-edited settings and job-written state in separate files. Take the repo list
      from the existing registry hub instead of keeping a second one.
  - id: D5
    status: proposed
    origin: agent
    text: >-
      Tier 2 is due after a set number of commits that touch code since the last verified
      commit, or after a maximum age if there is at least one. Commits that touch only docs
      or session files do not count.
  - id: D6
    status: proposed
    origin: agent
    text: >-
      Every LLM finding quotes the doc and the code, and a program confirms both quotes
      before the finding is reported.
questions:
  - id: Q1
    status: open
    text: >-
      What is the settings file called and where does it live? Paul suggested a
      machine-level `dev-registry.yaml`. Proposed: that name in `~/.config/dev-standards/`,
      with state in `~/.local/state/dev-standards/`.
  - id: Q2
    status: open
    text: >-
      What are the thresholds? Proposed: 15 code commits or 60 days, with an override per
      repo.
  - id: Q3
    status: open
    text: >-
      Which local model and command does tier 2 use? Decide from the measurement in
      instruction 7, not beforehand.
  - id: Q4
    status: open
    text: >-
      How often does the job run, and where do findings show up? Proposed: nightly tier 1,
      tier 2 when due with a limit on repos per night, report file plus the jobwatch log.
  - id: Q5
    status: open
    text: >-
      Should facts copied from code (label and relationship counts, identity keys) be
      generated into the docs instead of audited? Proposed: yes, in the repo that owns
      them, as a separate piece of work.
findings:
  - id: F1
    kind: drift
    text: >-
      lifeos-core's docs had three stale statements before commit 97181f3: the pack's label
      and relationship counts (59 and 49, really 77 and 73), the identity keys of several
      codebase labels, and a file described as not yet on develop that was. The first two
      were copies of values in a YAML file.
  - id: F2
    kind: confirmation
    text: >-
      The nightly repo update in lifeos-hostops checks out develop and runs
      `git reset --hard origin/develop` in the listed working checkouts. Uncommitted edits
      to tracked files are lost, and unpushed commits on develop drop off the branch.
  - id: F3
    kind: drift
    text: >-
      The registry hub is not a complete repo list. Six entries are copies instead of
      links: codebase-graph-analyzer, datasource-graph-analyzer, lifeos-ingestor,
      lifeos-neo4j, lifeos-synaptex, and a misspelled one for lifeos-schemata. Missing:
      dev-standards, lifeos-collector, lifeos-embeddings, control-plane-graph,
      infra-dirthaven and pihole-configs.
checks:
  - id: C1
    text: >-
      One command audits every configured repo and workspace, and one failing target does
      not stop the others.
  - id: C2
    text: >-
      A run leaves every audited checkout unchanged: same branch, HEAD, index and files.
  - id: C3
    text: >-
      Tier 1 reports standards drift, a dead link and a missing path in a test repo, and
      makes no LLM call.
  - id: C4
    text: >-
      Tier 2 runs only when due. Doc-only commits do not trigger it, and an incomplete run
      does not move the verified commit.
  - id: C5
    text: >-
      A finding with a quote that is not in the named file is dropped and counted.
  - id: C6
    text: >-
      Tier 2 is measured on lifeos-core at ce2c5e4, with the hits out of three and the
      number of wrong findings recorded here.
  - id: C7
    text: >-
      The job is scheduled through lifeos-hostops, and jobwatch parses its log and SUMMARY
      line.
  - id: C8
    text: >-
      Tests and session-lint pass; README, ARCHITECTURE, usage docs and an ADR are written.
debt:
  - id: T1
    scope: other_repo
    target_repo: lifeos-hostops
    text: >-
      The nightly repo update should skip, and report, a checkout with uncommitted changes
      or unpushed commits on develop instead of resetting it.
blockers: []
produced: []
```
