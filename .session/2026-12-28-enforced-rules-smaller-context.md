---
schema_version: 1
id: 2026-12-28-enforced-rules-smaller-context
title: Enforce rules with tools, then take them out of the context
status: superseded
status_reason: null
created: 2026-12-28
repos:
  - {name: dev-standards, role: primary}
  - {name: control-plane-graph, role: secondary}
  - {name: datasource-graph-analyzer, role: secondary}
  - {name: lifeos-harness, role: secondary}
branch: feature/enforced-rules
links:
  depends_on:
    - dev-standards/2026-12-27-delegation-rule
  supersedes: []
  split_from: null
  references:
    - lifeos-harness/docs/results/bench1.md
---
# Enforce rules with tools, then take them out of the context

## Goal

A rule that a tool can check is checked by a tool, and leaves the prose that agents load. Rules do not
contradict each other when they reach an agent. **Done when** every rule has an owner, one `verify`
command runs before each commit and in the `delegate` gate, and a replay shows that the shorter
context does not make the work worse.

## Context & Constraints

- **Enforce first, trim second.** Prose for a rule goes only when its check runs without an agent
  having to remember it.
- **Expect reliability more than tokens.** The generated part of `AGENTS.md` is 6 to 9 KB in a repo
  (F1). The checks exist but nothing runs them (F2).
- Old violations must not block new work: check changed files, or compare with a baseline.
- Judgement rules stay prose: secrets, `main`, live hosts, when to delegate.
- A model may report contradictions. It never edits a standard or blocks a commit.
- Code changes go through `lifeos-harness delegate`. The harness gate change is the exception to
  consider, because it changes the judge itself.

**Out of scope:** fixing the 3,580 old ruff errors, and stripping comments from existing code in bulk.

## Relevant Specs / Schemas / Examples

### Owner of a rule

| Owner | Meaning | In the context? |
|---|---|---|
| `tool` | ruff, black, `session-lint`, `verify` | One line: run `verify` and fix what it reports |
| `test` | a test in the repo | No |
| `review` | the reviewer checks the diff for it | In the review step only |
| `prose` | needs judgement while working | Yes |

### Comments and docstrings (proposal, D5 and D6)

| Text | Proposal |
|---|---|
| Restates the name, types or steps | Do not write it |
| Public function or class | One line, only if the signature does not say it |
| Why: a trap, an outside constraint, a rejected option | Keep it at the line it protects, short |
| Longer reasoning | ADR or session ledger, with its id in the comment |
| Typer command docstrings, pydantic descriptions, shell script headers | Keep: they are output, not comments |

For exploring, an agent can ask for an outline (signatures and first docstring lines) before it opens
a file. The file it edits is always shown whole: hidden lines break exact-match edits and line
numbers, and hide the warning that the edit is about to violate.

## Instructions

1. Fix the logger conflict (F3). In `python-logging.md` keep `getLogger(__name__)` and drop the class
   name rule. Change the loggers in control-plane-graph and datasource-graph-analyzer. First check
   whether jobwatch or a dashboard reads the old names.
2. Settle Q1-Q3 with Paul.
3. Give every rule an id and an owner in the standards, and make `standards lint` require them. List
   the rules by owner. Settle the branch wording and the repeated rules (F4): one owning standard each.
4. Delegate `dev-standards verify`: ruff, black, `session-lint` and `generate --check` on what changed,
   with one exit code and a short output. `validate` stays read-only and separate.
5. Install it as a pre-commit hook through `generate`, in dev-standards and one other repo first.
6. Run the lint part in the `delegate` gate, as new violations against the base, and in its feedback.
7. Add a contradiction report: the rendered `AGENTS.md` with its hand-written part, read by a model,
   findings only. Test it on F3 and F4 first: it must find both.
8. Change the docstring rule as decided in D5. Add a ruff or custom check only for what can be
   decided by a tool.
9. Measure on harness tasks, with several attempts each: full against trimmed rules, and full against
   short docstrings. Compare hidden tests, new violations, input tokens and time. Use harder tasks than
   bench1, where Claude passed all 132 attempts.
10. Remove the prose that has a live check, if step 9 shows no loss. Refresh the repos.

## Ledger

```yaml session-ledger
runs:
  - date: 2026-12-28
    surface: claude-code-cli@cranston-llm
    summary: >-
      Paul settled Q1-Q3. Fixed the logger conflict in the standard and in 14 loggers (Instruction 1),
      merged them and refreshed 14 repos.
    commits: [dev-standards@7085b0d, control-plane-graph@f8e7b7c, datasource-graph-analyzer@51cf64f]
  - date: 2026-12-28
    surface: claude-code-cli@cranston-llm
    summary: >-
      First half of Instruction 3: standards/rules.yaml lists every rule with its id and owner, for
      Paul's review. Nothing reads the file yet, and no standard has changed.
    commits: []
  - date: 2027-01-01
    surface: claude-code-cli@cranston-llm
    summary: >-
      Closed. The work goes on in four parts, starting with
      dev-standards/2026-12-29-rule-triggers-and-rollout. Instructions 1 and 2 and the rule list of
      Instruction 3 are done. C2-C5 move to the later parts.
    commits: []
outcome:
  status: partial
  note: C1 passes. C2-C5 are taken over by the four parts named in the new session.
decisions:
  - id: D1
    text: >-
      The long-term aim is that rules are validated by automation instead of prose, to keep the context
      small, and that contradictions are caught before instructions reach an agent.
    status: accepted
    origin: user
  - id: D2
    text: The logger conflict is fixed first.
    status: accepted
    origin: user
  - id: D3
    text: A rule leaves the prose only after its check runs without an agent having to start it.
    status: accepted
    origin: agent
  - id: D4
    text: A model reports contradictions for review. It does not block or edit.
    status: accepted
    origin: agent
  - id: D5
    text: >-
      New code has no comment or docstring that restates the code. Short reasons stay at the line they
      protect; longer ones go to an ADR or the ledger.
    status: accepted
    origin: agent
  - id: D6
    text: >-
      No sidecar for comments, and no filter on a file that an agent edits. The on-demand form is an
      outline, for exploring only.
    status: accepted
    origin: agent
  - id: D7
    text: A failed verify blocks a commit for new violations only.
    status: accepted
    origin: user
    answers: ["#Q1"]
  - id: D8
    text: >-
      Short reasons stay inline and an outline serves exploring. Whether to go further depends on the
      measurement in Instruction 9.
    status: accepted
    origin: user
    answers: ["#Q2"]
  - id: D9
    text: A type checker joins verify later, first in the repos that are nearly fully annotated.
    status: accepted
    origin: user
    answers: ["#Q3"]
  - id: D10
    text: >-
      Ids and owners live in standards/rules.yaml, not in the standards, so they add nothing to what
      agents load. The opening words of a rule link the two, and lint can check that they still match.
    status: proposed
    origin: agent
questions:
  - id: Q1
    text: >-
      Does a failed verify block the commit? Recommended: yes for new violations, not old ones, with
      git's own bypass left to people.
    status: resolved
    required_before: Instruction 5
  - id: Q2
    text: >-
      Are D5 and D6 right, or should comments move to a sidecar or the graph? Recommended: D5 and D6,
      and let the measurement in Instruction 9 decide about going further.
    status: resolved
    required_before: Instruction 8
  - id: Q3
    text: >-
      Should a type checker be part of verify? Several repos have low annotation coverage (F6).
      Recommended: later, and only in repos that are nearly fully annotated.
    status: resolved
    required_before: Instruction 4
  - id: Q4
    text: >-
      Where do the three standards that serve one project or none go? Recommended: move ast-analyzer
      to codebase-graph-analyzer and manifest-analyzer to datasource-graph-analyzer, as project docs, and
      retire live-exporter.
    status: open
    required_before: Instruction 10
  - id: Q5
    text: >-
      Is the wording of the conflicts F12-F14 settled as proposed there?
    status: open
    required_before: Instruction 4
findings:
  - id: F1
    kind: confirmation
    text: >-
      On 2026-12-28 the generated part of AGENTS.md is 6.3 to 8.6 KB in the repos and up to 10.3 KB in
      the workspaces on the compact layout. The hand-written part is 0.2 to 8.2 KB, and nothing checks
      it for conflicts.
  - id: F2
    kind: confirmation
    text: >-
      No repo has a git hook, a pre-commit config or a CI workflow. All 15 Python repos configure the
      required ruff rules, and 13 fail them with 3,580 errors in total. dev-standards and
      lifeos-harness are clean. session-lint fails in 3 of 26 folders.
  - id: F3
    kind: bug
    text: >-
      python-logging.md asks for getLogger("ClassName") inside classes. Rule 1 of logging-contract.md
      requires the root logger name to be the package name. 14 loggers break the contract, 13 in
      control-plane-graph and 1 in datasource-graph-analyzer. standards lint checks structure only and
      did not see it.
  - id: F4
    kind: drift
    text: >-
      git-workflow.md says all active work happens on feature branches and also that agents may commit
      freely on develop. The rule against hardcoded paths is in at least three standards.
  - id: F5
    kind: confirmation
    text: >-
      In the 15 Python repos, docstrings are 15.5% and comments 6.2% of 3.0 MB of non-test source.
      In seven of them, 85% of the docstring text is in multi-line docstrings (718 of 1,628). python-project.md
      asks for a docstring on every public method.
  - id: F6
    kind: confirmation
    text: >-
      82% of functions are fully annotated overall, but 37% in datasource-graph-analyzer, 45% in
      lifeos-collector and 50% in codebase-graph-analyzer.
  - id: F7
    kind: confirmation
    text: >-
      The analyzer already stores docstrings in lifeos-kg as docString on PythonFunction, PythonClass and
      PythonFile. It reads them from the source, so removing them there removes them from the graph. It is
      not a store that comments could move to as it stands.
  - id: F8
    kind: confirmation
    text: >-
      No code or job configuration in ~/develop reads the old logger names, and neither repo is in the
      crontab. A search of the graph for them was stopped because it was too slow.
  - id: F9
    kind: bug
    text: >-
      control-plane-graph and datasource-graph-analyzer have no tests. Twelve changed modules were
      imported and show the right logger name. Two could only be compiled, for reasons older than the change:
      control_plane_graph/taxonomy_gate.py imports ExtractionPayload, which models does not export, and
      the datasource-graph-analyzer venv lacks sqlglot.
  - id: F10
    kind: confirmation
    text: >-
      The refresh check right after the refresh took over a minute and reported 1 FAILED of 15. The same
      check right after that gave 15 CURRENT in 7 seconds. The first reason was not kept. A slow answer
      from the git remote (its limit is 60 seconds) fits, but is not proven. Watch for it in the nightly check.
  - id: F11
    kind: confirmation
    text: >-
      rules.yaml has 321 rule statements from 24 standards: 228 rules and 93 repeats. Owners of the 228:
      tool 60 (16 checks exist, 44 to build), test 17 (9 exist), review 53, prose 98. The owners are the
      agent's judgement. Those marked "Neo4j rejects it" come from knowledge of Cypher, and were not run.
      The repeats are 10.4 of the 35.9 KB of listed rule text in the detailed standards; 60 of the 93
      repeat a bootstrap rule. In the bootstrap text, rules with a tool as owner are 1.2 of 5.6 KB.
  - id: F12
    kind: bug
    text: >-
      neo4j.md requires _escape() for every string value. That function exists only in
      datasource-graph-analyzer, which does not select the neo4j module. The bootstrap rule asks for
      parameters or the project's helper. Proposal: parameters first, a helper only for generated Cypher
      files.
  - id: F13
    kind: bug
    text: >-
      manifest-analyzer.md asks for Optional[str] and not str | None. python-tooling.md allows the
      second, and the required ruff rule UP045 reports the first as an error. Proposal: str | None.
  - id: F14
    kind: drift
    text: >-
      python-tooling.md asks for lower bounds only, but 13 repos pin rich below 14, as setup-project.sh does. neo4j.md shows a dependency form for lifeos-neo4j that none of its six users has; they use
      an editable path in tool.uv.sources. Proposal: allow an upper bound with a reason, and show the form
      in use.
  - id: F15
    kind: drift
    text: >-
      control-plane-graph uses Neo4j in 12 files and creates its own driver in 3, but does not select the
      neo4j module, so it never gets the rules against that. No repo selects manifest-analyzer or
      live-exporter.
checks:
  - id: C1
    text: No standard contradicts the logging contract, and no repo has a class-name logger
    result: pass
  - id: C2
    text: Every rule has an id and an owner, and standards lint fails without them
    result: not_run
    reason: Taken over by the four parts that follow this session.
  - id: C3
    text: A commit with a new violation is stopped, and one in a file with only old violations is not
    result: not_run
    reason: Taken over by the four parts that follow this session.
  - id: C4
    text: The contradiction report finds F3 and F4 in the standards as they were on 2026-12-28
    result: not_run
    reason: Taken over by the four parts that follow this session.
  - id: C5
    text: The replay with trimmed rules is not worse in hidden tests or new violations
    result: not_run
    reason: Taken over by the four parts that follow this session.
debt: []
blockers: []
produced: []
```
