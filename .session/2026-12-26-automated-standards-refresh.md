---
schema_version: 1
id: 2026-12-26-automated-standards-refresh
title: Automated dev-standards refresh across registered repositories
status: active
status_reason: null
created: 2026-12-26
repos:
  - {name: dev-standards, role: primary}
  - {name: lifeos-hostops, role: secondary}
branch: feature/automated-standards-refresh
links:
  depends_on:
    - lifeos-harness/2026-12-26-delegate-command
  supersedes: []
  split_from: null
  references:
    - lifeos-codebase-session-modeling/.session/2026-12-23-context-loop-phase2b-session-start.md
    - .session/specs/adr/0004-agent-adapters-and-generate.md
    - .session/specs/adr/0006-one-compact-layout-for-repos-and-workspaces.md
---
# Automated dev-standards refresh across registered repositories

## Goal

Make standards propagation an infrastructure job, so nobody has to remember to run
`dev-standards generate` in each repo. One command checks every explicitly registered repo and
workspace, refreshes the ones that are safe to refresh, and reports the rest with a reason.
**Done when** that command runs unattended from the hostops crontab, a standards change reaches
every eligible repo's `origin/develop` without hand work, no hand edit is ever overwritten, and a
second run against unchanged inputs changes nothing.

## Context & Constraints

**Why.** On 2026-12-26 one edit to `standards/canonical/bootstrap/repo-context.md` left every repo
that could be checked stale (F1). `generate` and `generate --check` already plan, write and explain
drift for one folder. The new work is the loop, the safety policy, delivery and the report.

**Delivery matters as much as generation.** `repo_updates` hard-resets checkouts every night, so a
refresh that is not pushed is lost (F2, D5).

**Safety.** The engine cannot yet detect a hand edit once a source has also changed (F3). Output
hashes come before any refresh of more than one repo (D7).

**Constraints**

- Only registered repos and workspaces are touched (D3). Machine-local paths stay out of committed
  project config.
- The engine lives in dev-standards; hostops only calls it (D1). No daemon or file watcher (D2).
- Write only what the `generate` plan owns. Hand-written text, permission settings and MCP
  definitions keep the preservation rules `generate` has today.
- Never merge or push to `main`. Never force-push. Never stash, reset or switch a branch in a
  managed repo.
- One failing repo never stops the run. Every skip and failure is in the report.

**Out of scope (deferred)**

- **P3, LLM-assisted `AGENTS.md` slimming.** Use `lifeos-harness` with a local LLM to recommend how
  a legacy or oversized `AGENTS.md` splits into bootstrap and detailed standards. Output is a
  reviewable diff, never an automatic rewrite. Candidates today: F4.
- **P4, periodic documentation review.** A hostops job that uses `lifeos-harness` to review
  `README.md`, `ARCHITECTURE.md` and `docs/usage_instructions.md` after meaningful change, with
  persisted watermarks and human approval of the diffs.
- **P5, registry artifact generation.** Find missing or outdated `<repo>_registry.yaml` files and let
  `registry generate` use `lifeos-harness` for recommendations. Schema, validation and provenance
  stay deterministic in dev-standards.

P1 (validate `registry_dir`) is dropped: there is nothing to fix (F5). P2 (generate where it is
needed) is this session (D4).

## Relevant Specs / Schemas / Examples

### Managed list (`~/.repository_registry/managed.yaml`, D11)

```yaml
schema_version: 1
targets:
  - {path: ~/develop/lifeos-core}
  - {path: ~/workspaces/llm-infra}
  - {path: ~/develop/llm-stack, enabled: false}
```

Profile, modules and agents are not repeated here: `repo-standards.yaml` or `workspace.yaml` in the
target is their only home. Whether a target is a repo or a workspace also comes from that file.

### Eligibility and delivery

| | Repo | Workspace |
|---|---|---|
| Branch | `develop` | `develop` or `master` |
| Working tree | clean, untracked files included | the same |
| Versus `origin/develop` | after a fetch, level with it | not compared; local-only |
| Commit | generated files and the manifest only | the same |
| Push | `origin develop`, fast-forward only | never |

The dev-standards checkout that supplies the standards must itself be on `develop`, clean and level
with `origin/develop`. If it is not, the run stops before the first target. When dev-standards is
itself a target it goes last, because its own refresh commit moves that checkout.

### Outcomes

| Outcome | Meaning |
|---|---|
| `CURRENT` | No drift |
| `STALE` | Drift that a refresh would fix (check only) |
| `UPDATED` | Refreshed, committed and, for a repo, pushed |
| `REVIEW_REQUIRED` | An output differs from what the last generate wrote, or has no recorded hash |
| `SKIPPED` | Disabled, missing, or not eligible, with the failed condition |
| `FAILED` | Error, including an old layout, the size limit or a rejected push |

### Provenance

`.dev-standards-manifest.json` already records a hash per source. It gains a hash per output, which
needs a manifest version 2, because version 1 forbids extra keys. Hash only the generated regions of
a file that also holds hand-written text, such as `AGENTS.md`. The dev-standards revision goes in the
refresh commit message. Run times, the revision seen and the last success per target go in a
machine-local report (D8).

## Instructions

**Engine**

1. Check that F1-F5 still hold. Q2 can wait until Instruction 10.
2. Add output hashes to the manifest (version 2, reading version 1) and make `diff_plan` report a
   hand edit even when a source changed too. A version 1 manifest has no baseline, so its first
   refresh is a reviewed, manual `generate`.
3. Add the managed-list model and loader, with a clear error for a path that has no config file.
4. Add the check operation: every enabled target, the outcomes above, no writes to any target.
5. Add the refresh operation: eligibility, plan, write, commit, push. If the push is rejected, keep
   the commit, report `FAILED`, and do not retry with force. Print the plan first and offer a dry run.
6. Add the report: a table, JSON, and one plain `SUMMARY` log line. Read the logging contract first.
   Exit codes tell apart all current, attention needed, and a run that could not start.
7. Test idempotency, isolation of unregistered repos, missing repos, dirty trees, the wrong branch,
   unpushed commits, a rejected push, hand edits with and without a source change, version 1
   manifests, one failure among many, and an ineligible dev-standards checkout. Use local bare
   repos as remotes, never GitHub.

**Rollout**

8. Register the repos and workspaces Paul approves. Run check, and compare it with F1.
9. Do the first refresh by hand, a few repos at a time, with Paul reviewing the diffs.
10. Add the hostops job in report-only mode at the time Q2 settles. Read that repo's `AGENTS.md`
    first, and never leave `~/Projects/lifeos-hostops` on a feature branch.
11. After two weeks of clean reports, ask Paul to switch on the unattended push (D6).
12. Update `README.md`, `ARCHITECTURE.md`, `docs/usage_instructions.md` and `docs/STATUS.md`. Offer an
    ADR for the delivery and hand-edit policy.

## Ledger

```yaml session-ledger
runs:
  - date: 2026-12-27
    surface: claude-code-cli@cranston-llm
    summary: >-
      Rechecked F1-F6. Built refresh check, run and report (Instructions 1-7) in three delegated
      tasks, reviewed and corrected them, and rehearsed a refresh on scratch copies of ten repos.
      Registered 12 repos and pushed their first reviewed generate (Instructions 8 and 9).
    commits: []
outcome: null
decisions:
  - id: D1
    text: >-
      The refresh engine belongs in dev-standards. Schedulers and hostops call it and do not own
      its implementation.
    status: accepted
    origin: user
  - id: D2
    text: >-
      An external scheduler runs it, with no daemon or file watcher. On this host that is cron
      through lifeos-hostops, which owns the only crontab, not Windows Task Scheduler.
    status: accepted
    origin: user
  - id: D3
    text: The refresh is idempotent, non-destructive and limited to explicitly registered targets.
    status: accepted
    origin: user
  - id: D4
    text: >-
      P2 (generate where needed) is in scope because it is the refresh itself. P1 is dropped. P3, P4
      and P5 stay deferred.
    status: accepted
    origin: user
  - id: D5
    text: >-
      A repo refresh is committed to develop with only the generated files and pushed to
      origin/develop. A workspace refresh is a local commit and is never pushed.
    status: accepted
    origin: user
  - id: D6
    text: >-
      Pushing to develop unattended is allowed, for generated files only, after two weeks of
      report-only scheduled runs and manual refreshes.
    status: accepted
    origin: user
  - id: D7
    text: >-
      The manifest records output hashes. An output that does not match its recorded hash is
      REVIEW_REQUIRED and is never overwritten by a refresh.
    status: accepted
    origin: user
  - id: D8
    text: >-
      Timestamps and run results stay in a machine-local report, not in the committed manifest, so
      an unchanged target gets no diff.
    status: accepted
    origin: user
  - id: D9
    text: >-
      A target is skipped when its tree is dirty, it is on another branch, or it has unpushed
      commits (repos only). The run stops if the dev-standards checkout is not clean and level with
      origin/develop.
    status: accepted
    origin: user
  - id: D10
    text: >-
      Workspaces are included when they are on develop or master with a clean tree. The others are
      only reported.
    status: accepted
    origin: user
  - id: D11
    text: The managed list is ~/.repository_registry/managed.yaml, a file of its own in the hub.
    status: accepted
    origin: user
    answers: ["#Q1"]
  - id: D12
    text: >-
      The commands are dev-standards refresh check, refresh run and refresh report. generate stays
      the single-folder command.
    status: accepted
    origin: user
    answers: ["#Q3"]
  - id: D13
    text: >-
      The code of this session is written by the local model through lifeos-harness delegate, which
      is built first. Hand-edit detection (Instruction 2) is its first real task. The frontier model
      writes the specs and tests and reviews the diffs.
    status: accepted
    origin: user
  - id: D14
    text: >-
      "Level with origin/develop" is tested with git ls-remote, not after a fetch. It gives the same
      answer, and check then writes nothing to a target, not even in .git.
    status: accepted
    origin: agent
  - id: D15
    text: >-
      refresh check only warns when the dev-standards checkout is not on develop, clean and level.
      refresh run stops. check writes nothing, so it stays usable from a feature branch.
    status: accepted
    origin: agent
  - id: D16
    text: >-
      Drift in a file without a recorded hash is REVIEW_REQUIRED, except in files whose render keeps
      the user's part (.gitignore, the settings files, a repo's CLAUDE.md, the VS Code files). With a
      version 1 manifest or none, any drift is REVIEW_REQUIRED.
    status: accepted
    origin: agent
  - id: D17
    text: The scheduled check runs at 23:30.
    status: accepted
    origin: user
    answers: ["#Q2"]
  - id: D18
    text: >-
      The first registered targets are 12 repos: codebase-graph-analyzer, control-plane-graph,
      datasource-graph-analyzer, infra-dirthaven, lifeos-collector, lifeos-core,
      lifeos-dashboard-builder, lifeos-embeddings, lifeos-envprofiler, lifeos-harness, lifeos-hostops
      and lifeos-neo4j.
    status: accepted
    origin: user
  - id: D19
    text: >-
      Paul disables the repo_updates job because it is problematic. The refresh must not depend on
      it. A checkout that is behind origin/develop is then skipped until someone pulls it.
    status: accepted
    origin: user
questions:
  - id: Q1
    text: >-
      Where does the managed list live? Recommended: its own file, managed.yaml, in the existing hub
      ~/.repository_registry, because a hub entry describes a repo and does not mean it may be
      written to. Check first that the hub commands ignore the file.
    status: resolved
    required_before: Instruction 3
  - id: Q2
    text: >-
      When does the job run? It must start after repo_updates (23:00) has finished and end before
      codebase_sync (01:00). Recommended: 23:30, once the logs show how long repo_updates takes.
    status: resolved
    required_before: Instruction 10
  - id: Q3
    text: >-
      What are the commands called? Recommended: a refresh sub-app (dev-standards refresh check, run
      and report), because generate stays the single-folder command.
    status: resolved
    required_before: Instruction 4
findings:
  - id: F1
    kind: confirmation
    text: >-
      generate --check on 2026-12-26: of 18 repos in ~/develop with repo-standards.yaml, 15 have
      drift, 3 fail and none is current. Of 8 workspaces, 1 is current, 6 have drift and 1 fails.
      In the five stale repos whose cause was read, it was
      standards/canonical/bootstrap/repo-context.md.
  - id: F2
    kind: confirmation
    text: >-
      lifeos-hostops central/repo_updates.sh (cron 23:00) runs git checkout and git reset --hard
      origin/<branch> on 12 repos in ~/develop (develop) and ~/prod (main). Uncommitted changes to
      tracked files and unpushed develop commits there are lost.
  - id: F3
    kind: bug
    text: >-
      The manifest stores source hashes only. In workspace/render.py, _cause returns "changed since
      the last generate" before it considers a hand edit, and apply_plan overwrites the file. A hand
      edit inside a generated region is lost without a warning when a source changed too. Found by
      reading the code, not by a test.
  - id: F4
    kind: confirmation
    text: >-
      Targets that generate refuses today: lifeos-ingestor (old layout), lifeos-schemata (42,781
      bytes), lifeos-synaptex (76,178) and the workspace lifeos-jobs (25,232), against a limit of
      24,000.
  - id: F5
    kind: premise_invalid
    text: >-
      P1 assumed some registry_dir values are wrong. All 8 workspaces hold the same value and the
      folder exists.
  - id: F6
    kind: confirmation
    text: >-
      On 2026-12-26 llm-stack has 5 unpushed develop commits, and lifeos-ingestor and
      lifeos-jobwatch have dirty trees. D9 would skip all three.
  - id: F7
    kind: confirmation
    text: >-
      On 2026-12-27 F1, F2, F4, F5 and F6 still hold: 15 repos with drift and 3 failing, 1 workspace
      current, 6 with drift and 1 failing, and every manifest is version 1 or absent. The cause named
      in F3 is fixed by manifest version 2 (Instruction 2, merged to develop in 6e1b145).
  - id: F8
    kind: drift
    text: >-
      The repo_updates line in the live crontab is commented out on 2026-12-27, but not in
      schedule/crontab.tmpl of lifeos-hostops. It still ran at 23:00 on 2026-12-26. Who changed it and
      why is not known. The next install.sh would switch it on again. Matters for Q2 and C10.
  - id: F9
    kind: confirmation
    text: >-
      refresh check on all 26 folders on 2026-12-27 took 7 seconds and changed none of them: 14
      REVIEW_REQUIRED (no output hashes yet), 9 SKIPPED, 3 FAILED. Each needs one reviewed generate
      before a refresh can do it.
  - id: F10
    kind: confirmation
    text: >-
      Rehearsal on scratch clones of ten repos with local bare remotes: the first generate changed
      only AGENTS.md and the manifest in each. After a source change 8 were refreshed and pushed, a
      hand edit was kept and reported, a dirty tree was skipped, and a second run changed nothing.
      C3 to C8 rest on this and the tests, not on a refresh of the real repos.
  - id: F11
    kind: bug
    text: >-
      Review of the delegated code found faults that its tests missed, all fixed with a test where
      it matters: a NotReady after the plan crashed the command, a commit took in files that someone
      else had staged, and an error with square brackets lost its text.
  - id: F12
    kind: confirmation
    text: >-
      The first generate of the 12 registered repos was identical to the reviewed preview, changed
      only AGENTS.md and the manifest, and is on origin/develop. refresh check then gave 12 CURRENT.
  - id: F13
    kind: drift
    text: >-
      repo_updates is disabled in the live crontab and in schedule/crontab.tmpl. The hostops load jobs
      still need their ~/develop checkouts on develop, clean and level, and nothing restores that at
      night any more. C10 has lost its subject.
  - id: F14
    kind: confirmation
    text: >-
      The report-only job standards_refresh_check is built in lifeos-hostops on
      feature/standards-refresh-check, with a test. It is on hostops develop (62f54dc), installed in the
      crontab at 23:30 since 2026-12-27, and one run through lifeos-run gave 12 CURRENT in 6 seconds. lifeos-jobwatch does not know the job until it is added to its config.
checks:
  - id: C1
    text: One command checks every enabled target, reports an outcome for each and writes to none
    result: pass
  - id: C2
    text: One command refreshes the eligible targets, and each repo's refresh is on origin/develop
    result: pending
  - id: C3
    text: An unregistered repo is never modified
    result: pass
  - id: C4
    text: A second run against unchanged inputs makes no change and no commit
    result: pass
  - id: C5
    text: A hand edit in a generated region is reported and kept, also when a source changed
    result: pass
  - id: C6
    text: Dirty, wrong-branch and unpushed targets are skipped with the reason
    result: pass
  - id: C7
    text: A refresh commit holds only generated files and the manifest
    result: pass
  - id: C8
    text: One failing target does not stop the run and shows in the table, the JSON and the exit code
    result: pass
  - id: C9
    text: The job runs from the hostops crontab for two weeks in report-only mode without a false report
    result: pending
  - id: C10
    text: A refreshed repo keeps its changes through the next repo_updates run
    result: pending
debt: []
blockers: []
produced: []
```
