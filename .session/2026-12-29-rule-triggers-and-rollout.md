---
schema_version: 1
id: 2026-12-29-rule-triggers-and-rollout
title: Rule registry, file triggers and an add-only rollout (part a of four)
status: active
status_reason: null
created: 2026-12-29
repos:
  - {name: dev-standards, role: primary}
  - {name: lifeos-dashboard-builder, role: secondary}   # one docs/STATUS.md entry only
branch: feature/rule-registry
links:
  depends_on: []
  supersedes:
    - dev-standards/2026-12-28-enforced-rules-smaller-context
  split_from: dev-standards/2026-12-28-enforced-rules-smaller-context
  references:
    - .session/2026-12-26-automated-standards-refresh.md
    - .session/specs/adr/0003-canonical-standards-and-bootstrap-agents-md.md
    - .session/specs/adr/0004-agent-adapters-and-generate.md
---
# Rule registry, file triggers and an add-only rollout (part a of four)

## Goal

Give every rule one record that says where it is enforced, and give every standard a trigger that
says which files bring it into play. One resolver answers "which standards and rules apply to these
files" for the preview, for `generate` and for a new `dev-standards rules --for <files>`, and it knows
nothing about which agent is asking. **Done when** every rule has a placement and a status, the
preview finds the known gaps without false matches Paul rejects, the conflicts that would spread are
fixed, and each repo has received the standards it was missing with nothing removed (C1-C8).

## Context & Constraints

**Why.** Standards reach a repo today only if somebody lists the right base or module in
`repo-standards.yaml`. The planning session reports 8 of 18 repos with gaps, and shell rules that
depend on the ops base.

**Design (D1-D3).** Depend only on what every coding agent has had so far: files in a repo, a shell
command, an exit code and a git commit.

| Layer | What it is | Knows about agents? |
|---|---|---|
| Rules | `standards/rules.yaml`, plus `trigger` in each standard's frontmatter | No |
| Resolver | One function: files in, matching standards and rules out | No |
| Delivery | `AGENTS.md` and `docs/standards/` per repo; `rules --for` on request | No |
| Enforcement | `verify` in the commit hook and the `delegate` gate (part b) | No |

The adapters of ADR-0004 stay. They write each runtime's bridge, permission and MCP files. They must
not gain rule text, triggers or selection logic. `agent-specific/claude.md` stays as it is: it
describes how one runtime works, not how to write code.

**The four parts.** This file is (a). Write each later file when the part before it closes.

| Part | Scope | Takes over |
|---|---|---|
| a | Placements, triggers, resolver, preview, `rules --for`, conflict fixes, rollout | old C2, C4 |
| b | `verify`, commit hook, `delegate` gate; matching rules in the delegated prompt | old C3, D7, D9 |
| c | Change process, and a trial with two rules: connect only through `lifeos-neo4j`, and the `_escape()` replacement | |
| d | `Optional[str]`, version pins, the 93 repeats, the single-project standards, with `live-exporter` retired (D13, D14); replays; trimming | old C5, D5, D6, D8 |

**Constraints**

- **Add-only.** A repo keeps every standard it has now. What triggers would drop is listed for part d,
  never removed here. `_stale_standards` in `workspace/render.py` deletes generated files that are no
  longer selected, so this needs a test.
- **Keep selection changes off `develop` until Paul approves the per-repo difference.** The nightly
  `refresh check` reports drift in every managed repo as soon as the checkout it runs from selects
  differently. That would disturb the two clean weeks that end on 2027-01-10 (C9 of
  `2026-12-26-automated-standards-refresh`).
- Python changes go through `lifeos-harness delegate`. The session agent writes the tasks and tests,
  and reviews. Standards text, `rules.yaml` and session files are written directly.
- No standard is pushed to another repo before Paul approves the difference in Instruction 11. The one
  earlier commit elsewhere is the note for `lifeos-dashboard-builder` (T1).
- Approvals in this part are given in the session and recorded as `decisions`, with `signoff: true` where
  the agent proposed them.

**Out of scope:** everything in parts b-d, per-file loading through one vendor's feature, triggers for
workspaces (D15), building the approval dashboard (T1), and Gherkin (deferred, Q5).

**Not verified while planning.** This file was written from `develop` at `8b68fbe`.
`standards/rules.yaml`, Q4 and Q5 of the old session, the 228 rules, the 8 gaps and the 93 repeats
exist only on the local branch `feature/rule-registry` or in the planning session. Where that branch
differs from this file, trust the branch and record a finding.

## Relevant Specs / Schemas / Examples

### Rule record (proposal: adapt it to the current `rules.yaml`)

```yaml
- id: neo4j-connect-through-library
  standard: std-neo4j
  text: Connect through lifeos-neo4j. Never write your own driver setup.
  placement: check          # target: where the rule is best enforced
  status: planned           # planned | live
  check: null               # name of the check, required when a tool placement is live
```

Placements, best first:

| Placement | Meaning | Prose may go when `live`? |
|---|---|---|
| `code` | A shared library makes the mistake impossible or needless | Yes |
| `auto-fix` | A tool corrects it, for example black | Yes |
| `check` | A tool or a test in the repo reports it | Yes |
| `review` | Can only be judged on a diff | Only from the always-loaded text |
| `comment` | A note at the one line it protects | Yes |
| `on-demand` | In the detailed standard, or through `rules --for` | No |
| `agents-md` | Judgement that is always needed | No |

`review` is added to the planning session's list, because the old `review` owner had no successor there.
`live` means that it works without an agent having to start it (D10). A check that exists but that
nothing runs is `planned`, with `exists: true`. A rule that `repeats` another has no placement of its own
and takes that of the original. `text` holds the opening words only, and finds the full rule in the
standard (D19). A `planned` rule keeps its prose. Trimming itself waits for part d.

### Trigger (new required key in `StandardMeta`, which rejects unknown keys)

```yaml
trigger:                      # any one match is enough; the fourth key is shebangs: [sh, bash]
  paths: ["**/*.cypher", "**/*.cql"]
  imports: [neo4j, lifeos_neo4j]
  dependencies: [neo4j, lifeos-neo4j]
# or, for a standard that no file can select:
trigger: always               # sent to every repo in its applies_to
trigger: manual               # only through standards.modules
```

Starting point, to be corrected with the preview:

| Standard | Trigger |
|---|---|
| `python-tooling`, `python-project`, `python-logging`, `delegation` | paths `**/*.py`, `pyproject.toml` |
| `python-cli` | imports `typer`, `argparse`, `click`; dependency `typer` |
| `logging-contract` | same as `python-logging` |
| `ops-shell` | paths `**/*.sh`, and files with an `sh` or `bash` shebang |
| `neo4j`, and bootstrap `graph-write-policy` | as in the example above |
| `llm` | imports and dependencies `openai`, `anthropic`, `ollama`, `litellm`, `httpx` (D21). `lifeos-harness` keeps it by hand |
| bootstrap `delegation` | same as the detailed `delegation` |
| bootstrap `parsed-logs` | same as `logging-contract` |
| bootstrap `live-host-safety` | `manual`, with `infra-ops` |
| `git-workflow`, `session-management`, `documentation-currency`, and the other bootstrap standards | `always` |
| `ops-project`, `infra-ops`, `ast-analyzer`, `live-exporter`, `manifest-analyzer` | `manual` |

### Matching rules

- One matching non-test file is enough to select a standard for a repo (D5).
- Read imports with `ast`, never by searching text. A file that does not parse is reported and skipped.
- Look at tracked files only (`git ls-files`). Ignore tests, fixtures, templates and vendored code
  for repo selection.
- `rules --for` and later `verify` match the files they are given, tests included. A path that does
  not exist yet is matched on its path alone.
- Dependencies come from `[project].dependencies` and optional dependencies, by normalized name.

### Resolver

```python
@dataclass(frozen=True)
class Match:
    standard_id: str
    reason: str        # "import neo4j" | "path **/*.sh" | "dependency neo4j" | "always" | "module"
    file: str | None   # the first file that caused it, relative to the repo


def match_files(library: list[Standard], root: Path, files: list[str]) -> list[Match]: ...
def match_repo(library: list[Standard], root: Path) -> list[Match]: ...
```

### Selecting by hand, and leaving a standard out

```yaml
standards:
  base: python
  modules: [llm]              # now means "add by hand"; still valid everywhere
  exclude:
    - {standard: std-ops-shell, reason: "One vendored script, never edited here"}
```

### Commands

```sh
dev-standards standards triggers <repo>...          # read-only preview: standard, reason, file, has it now?
dev-standards standards triggers <repo>... --json
dev-standards rules --for <file>...                 # full rule text, read from the standards
dev-standards rules --for <file>... --json
```

### Entry for `lifeos-dashboard-builder/docs/STATUS.md` (T1)

Next Steps:

```markdown
- **Plan an approval dashboard.** One place that lists what waits for Paul, across repos: the item, the
  evidence, who proposed it, how long it has waited, and approve / reject with a reason. First uses:
  rule and trigger changes in dev-standards, per-repo rollout differences, and `llmProposed` schema.
  Source: `dev-standards/2026-12-29-rule-triggers-and-rollout#T1`
```

Technical Debt:

```markdown
- Approvals have no workflow: they are asked for in a chat or a session file, and nothing lists what is
  waiting. Session ledgers already hold most of the data (`proposed` decisions, `signoff`, open questions
  with `required_before`, and `human_action` blockers). Check first how much of it reaches the graph.
  Undecided: how an approval gets back into the file it belongs to. Without that, the graph and the repo
  can disagree on what was approved.
```

## Instructions

1. Commit what is open on `feature/rule-registry` and merge `develop` into it. Read the branch's version
   of the old session file. Carry its Q4 and Q5 into this ledger, or resolve them with Paul.
2. Set the old session to `status: superseded`, with a closing `runs` entry that names this file. Its
   finished work and findings stay there.
3. Apply D12 to `git-workflow.md` and `branch-promotion.md`, in the same words, and D16 to `neo4j.md` and
   `graph-write-policy.md`. Correct the dependency example (F5). Then add the approval dashboard entry
   (T1, text above) to `docs/STATUS.md` in `lifeos-dashboard-builder`, following that file's own layout,
   as a docs commit on `develop`.
4. Convert `rules.yaml` to placement and status. Skip the rules of `live-exporter.md` (D14), and let `standards lint` accept that standard as retiring. Show Paul only the rules that change group. Extend
   `standards lint`: every rule has an id, a known standard, a placement and a status, and a `live`
   tool placement names its check.
5. Find out how `lifeos-harness` calls its model, and why detection missed it. Write the `llm` trigger
   from that, not from a guess.
6. Before the preview exists, ask Paul to name the standards that three repos should get, without
   showing him any result. Add them to the 8 known gaps as the expected answers.
7. Delegate the trigger model, the resolver and `standards triggers`. Fill in the triggers.
8. Run the preview on all 18 repos. Compare it with the expected answers, and read every match in the
   repos without known gaps for false ones. Correct the triggers until Paul accepts the table. Look at
   repos that write Cypher from Python without a Neo4j import: no import or path shows that.
9. Look for contradictions in every standard that would reach a new repo. Commit the review prompt as a
   file, so any model can run it. The report gives pairs of rules with file and line, and edits
   nothing. Test it on the standards as they were at `8b68fbe`, in a fresh context that has not read this
   file: it must find F1-F4. Paul then fixes the pairs that would
   spread; the rest go to part d.
10. Save the baseline for part d before anything changes: a JSON file with the dev-standards commit, and
    for each repo its commit and the size of `AGENTS.md` and each file in `docs/standards/`.
11. Delegate the use of `match_repo` in `select_standards`: what the repo has now, plus matches, minus
    `exclude`. When a trigger adds a standard, `_cause` must name the trigger and the file, so that new
    code in a repo does not read as "edited by hand". Run `generate --check` against every repo and
    show Paul the difference per repo.
12. Delegate `rules --for`. Then add one line to the bootstrap text that tells an agent to run it before
    it edits a kind of file the repo did not have before. Keep the "Read before" table as it is.
13. On Paul's yes: merge to `develop`, then refresh two repos, review them, and refresh the rest.
14. Record what triggers would remove from each repo as input for part d. Offer an ADR for D1-D3 that
    refers to ADR-0004. Draft the session file for part b.

## Ledger

```yaml session-ledger
runs:
  - date: 2027-01-01
    surface: claude-code-cli@cranston-llm
    summary: >-
      Checked the plan against the branch and the repos, made five corrections (D18-D22), and did
      Instructions 1, 2, 3 and 5. Converted rules.yaml (Instruction 4)
      and delegated its lint (task dev-standards-rules-lint: ready for review on the first attempt, merged
      after one correction, F13). Built the rule explorer for Instruction 6.
      Instruction 7: dev-standards-trigger-resolver was handed back unwritten (the model spent one turn of
      23,558 tokens and stopped), so it was split. trigger-paths passed at once, trigger-contents on the second
      attempt, trigger-preview at once. Ran the preview on 18 repos (Instruction 8).
      Instructions 9 and 10: two contradiction reviews and the baseline. Instruction 11: trigger-selection passed
      at once; the cause that names the file was written by the agent, being smaller than its task text. A dry run
      on 18 repos removes no standard.
      Instruction 12: dev-standards-rule-text and dev-standards-rules-for both passed at once.
    commits: [dev-standards@54140a3, dev-standards@a06149e, dev-standards@c74319e]
outcome: null
decisions:
  - id: D1
    text: >-
      Rules, resolver, delivery and enforcement hold no agent-specific logic. They rely only on files, a
      shell command, an exit code and git.
    status: accepted
    origin: user
  - id: D2
    text: >-
      An adapter that delivers rules through one vendor's feature is optional. It is generated, holds no
      logic, and deleting it leaves every rule reachable and every check running. None is built now.
    status: accepted
    origin: user
  - id: D3
    text: >-
      One resolver serves the preview, generate, rules --for and later verify. A failed verify prints the
      text of the broken rule, so the rule reaches any agent when it matters.
    status: accepted
    origin: agent
  - id: D4
    text: The work is split into four sessions. This one is part a.
    status: accepted
    origin: user
  - id: D5
    text: One matching non-test file selects a standard for a repo. There is no minimum count.
    status: accepted
    origin: agent
    signoff: true
    answers: ["#Q1"]
  - id: D6
    text: >-
      Conflicts in standards that would reach new repos are fixed before the rollout. Paul makes the
      fixes. Other conflicts wait for part d.
    status: accepted
    origin: user
  - id: D7
    text: The rollout only adds standards. Anything a trigger would remove waits for the measurement.
    status: accepted
    origin: agent
    signoff: true
  - id: D8
    text: Paul approves every rule change and every trigger change. For a trigger, the preview is the evidence.
    status: accepted
    origin: agent
    signoff: true
  - id: D9
    text: >-
      The long-term aim is that rules are validated by automation instead of prose, to keep the context
      small, and that contradictions are caught before instructions reach an agent.
    status: accepted
    origin: carried
    carried_from: dev-standards/2026-12-28-enforced-rules-smaller-context#D1
  - id: D10
    text: A rule leaves the prose only after its check runs without an agent having to start it.
    status: accepted
    origin: carried
    carried_from: dev-standards/2026-12-28-enforced-rules-smaller-context#D3
  - id: D11
    text: A model reports contradictions for review. It does not block or edit.
    status: accepted
    origin: carried
    carried_from: dev-standards/2026-12-28-enforced-rules-smaller-context#D4
  - id: D12
    text: >-
      Work happens on feature branches. develop takes merges, plus small session or docs commits.
    status: accepted
    origin: user
    answers: ["#Q2"]
  - id: D13
    text: >-
      strategic-exporter is a deprecated legacy repo, retired in favor of lifeos-synaptex and
      lifeos-schemata. Its get_driver() rule is a legacy exception, not a conflict to reconcile.
    status: accepted
    origin: user
  - id: D14
    text: >-
      live-exporter.md is retired in part d instead of reworded. Its rules are not converted in this part.
    status: accepted
    origin: agent
    signoff: true
  - id: D15
    text: >-
      Workspaces keep base and modules in this part. Triggers select standards for repos only.
    status: accepted
    origin: user
    answers: ["#Q3"]
  - id: D16
    text: >-
      Cypher values go in as parameters. The project's escape helper is used only where literal values are
      required.
    status: accepted
    origin: user
    answers: ["#Q6"]
  - id: D17
    text: >-
      An approval dashboard is logged as a next step and technical debt in lifeos-dashboard-builder, so that
      approvals have a workflow. Several recent tasks lack one.
    status: accepted
    origin: user
  - id: D18
    text: >-
      A bootstrap standard has the same trigger as the detailed standard it belongs to. Only the ones
      without a base or module are always.
    status: accepted
    origin: agent
    signoff: true
  - id: D19
    text: >-
      rules.yaml keeps the opening words of a rule. rules --for reads the full text from the standard, so the
      wording stays in one place.
    status: accepted
    origin: agent
    signoff: true
  - id: D20
    text: >-
      A repeat points to its original and takes its placement from there. Agent-specific standards are
      exempt from C8.
    status: accepted
    origin: agent
    signoff: true
  - id: D21
    text: >-
      The llm trigger is the SDKs plus httpx. lifeos-harness keeps the llm module by hand.
    status: accepted
    origin: agent
    signoff: true
  - id: D22
    text: >-
      The old session's Q4 and Q5 need no new decision. live-exporter is settled by D14, the other two
      single-project standards wait for part d. Of its conflicts, F12 is settled by D16 and the dependency
      form of F14 by Instruction 3. F13 and the version pins of F14 wait for part d.
    status: accepted
    origin: agent
    signoff: true
    answers: ["#Q4"]
  - id: D23
    text: >-
      Paul gives the expected answers of Instruction 6, and feedback on rule governance, in a rule explorer
      page. It is private to Paul and has its own small database.
    status: accepted
    origin: user
  - id: D24
    text: >-
      The source of the page is in tools/rule-explorer. The page only collects feedback. A change is made in
      the repo and recorded here, so the repo stays the source of truth.
    status: proposed
    origin: agent
  - id: D25
    text: >-
      Paul's expected answers, given on 2027-01-01 before any preview existed. All three repos:
      python-tooling, python-project, python-cli, python-logging, logging-contract, delegation, ops-project,
      documentation-currency, git-workflow and session-management. lifeos-core also neo4j.
      lifeos-envprofiler also ops-shell. lifeos-collector nothing more. None of them gets llm.
    status: accepted
    origin: user
  - id: D26
    text: >-
      A trigger has a fourth key, shebangs, because a path pattern cannot select a script without an
      extension.
    status: accepted
    origin: agent
  - id: D27
    text: >-
      Paul accepts the preview table of F15, lifeos-embeddings and its llm standard included. The two ops
      standards stay out of the repos of D25.
    status: accepted
    origin: user
    answers: ["#Q7"]
  - id: D28
    text: Delegation stays in each repo in this part. Where it belongs is looked at again in part c.
    status: accepted
    origin: user
    answers: ["#Q8"]
  - id: D29
    text: >-
      Template wording: never edit the copy in a repo; to change the template, edit its source in dev-standards.
    status: accepted
    origin: user
    answers: ["#Q9"]
  - id: D30
    text: >-
      datasource-graph-analyzer gets the neo4j module by hand. llm-stack gets python-tooling, python-cli,
      python-logging, logging-contract and parsed-logs, and excludes python-project and both delegation
      standards.
    status: accepted
    origin: user
    answers: ["#Q10", "#Q11"]
  - id: D31
    text: Paul accepts the 15 rules that changed group in the conversion (F11), with D29 as the one change.
    status: accepted
    origin: user
  - id: D32
    text: >-
      rules --for names the standards that always apply and prints them only with --all. It prints a rule that
      several standards repeat once, and leaves out what the repo excludes.
    status: proposed
    origin: agent
  - id: D33
    text: >-
      Paul approved the contradiction fixes in ops-shell, python-cli, python-logging, python-project,
      logging-contract, llm and neo4j. The Cypher facts were checked in the current Neo4j manual: a statement may
      start with WITH, CALL () may be a first clause, datetime() takes {epochMillis: n}, and IS NOT NULL is the
      check for a property. All other pairs in the two reports wait for part d.
    status: accepted
    origin: user
  - id: D34
    text: >-
      A loop that changes hosts stops at the first failure; one that only reads goes on. An entry skipped on
      purpose is a WARNING, a failed record is an ERROR, a fallback that loses nothing is DEBUG. This can raise
      error counts in lifeos-jobwatch when repos adopt it.
    status: accepted
    origin: user
  - id: D35
    text: >-
      Paul approved nine more fixes from the third review (F21), the merge and push of develop, and the update of
      codebase-graph-analyzer and llm-stack on local feature branches. He reviews those two before the rest.
      lifeos-hostops waits until its feature branch is merged. The other pairs go to part d.
    status: accepted
    origin: user
questions:
  - id: Q1
    text: >-
      Are D5, D7, D8 and D14 accepted? They were recommended in planning, and Paul has not answered them one
      by one.
    status: resolved
    resolution: Paul accepted all four on 2026-12-29.
    required_before: Instruction 4
  - id: Q2
    text: >-
      How should the branch rule (F1) be worded?
    status: resolved
    required_before: Instruction 9
  - id: Q3
    text: >-
      Should a workspace get the standards of all its repos? Recommended: not in this part. Workspaces keep
      base and modules, because a missing sibling checkout would change the result.
    status: resolved
    required_before: Instruction 11
  - id: Q4
    text: Which open questions does the old session have on the local branch, and do they still apply?
    status: resolved
    required_before: Instruction 4
  - id: Q5
    text: Should instructions and rule examples become Gherkin scenarios? Look at it again in part c.
    status: deferred
  - id: Q6
    text: >-
      How should the Cypher value rule (F2) be worded? Recommended: use parameters, and the project's
      escape helper only where literal values are required. The full rule and its check stay in part c.
    status: resolved
    required_before: Instruction 9
  - id: Q7
    text: >-
      Should ops-project and ops-shell reach the repos in D25? Recommended: no. ops-project describes a repo
      of hosts and runbooks and competes with python-project. lifeos-envprofiler has no shell script.
    status: resolved
    required_before: Instruction 8
  - id: Q8
    text: >-
      Should delegation be settled in a layer above the repo, such as a router or the workspace, instead of in
      each repo? Recommended: keep it in the repo in this part, because a session can start in a repo alone,
      and look at it again in part c.
    status: resolved
    required_before: Instruction 13
  - id: Q9
    text: >-
      Paul wants an exemption from "never edit the template" for governance sessions. Recommended wording: the
      _template.md in a repo is a generated copy. To change the template, edit its source in dev-standards.
    status: resolved
    required_before: Instruction 13
  - id: Q10
    text: >-
      Should datasource-graph-analyzer get the neo4j module by hand (F16)? Recommended: yes.
    status: resolved
    required_before: Instruction 11
  - id: Q11
    text: >-
      What should llm-stack get (F17)? Recommended: python-tooling, python-cli, python-logging, logging-contract
      and parsed-logs, and an exclude for python-project and both delegation standards.
    status: resolved
    required_before: Instruction 11
findings:
  - id: F1
    kind: drift
    text: >-
      git-workflow.md and branch-promotion.md both say that all active work happens on feature branches,
      and that agents may commit on develop. Both go to every repo.
    refs:
      - standards/canonical/detailed/git-workflow.md
      - standards/canonical/bootstrap/branch-promotion.md
  - id: F2
    kind: bug
    text: >-
      neo4j.md says to escape all string values with _escape(), and also that parameterized is the default.
      graph-write-policy.md allows parameters or the escape helper. The neo4j trigger would send this to
      more repos.
    refs:
      - standards/canonical/detailed/neo4j.md
      - standards/canonical/bootstrap/graph-write-policy.md
  - id: F3
    kind: bug
    text: >-
      manifest-analyzer.md asks for Optional[str] and not str | None. python-tooling.md allows X | Y freely
      and requires ruff's UP rules, which report Optional[str] as UP045 (checked with ruff). The standard
      asks for code that the required linter rejects. It would not spread, so it stays in part d.
    refs:
      - standards/canonical/detailed/manifest-analyzer.md
      - standards/canonical/detailed/python-tooling.md
  - id: F4
    kind: confirmation
    text: >-
      live-exporter.md calls its project the only tool with a live Neo4j connection and tells it to use
      get_driver() from its own utils.py. neo4j.md says never to implement your own get_driver(). The
      project is retired (D13), so the standard is obsolete. Its section on GraphSchema and SchemaElement
      may still describe what lifeos-schemata does: check that before the file is deleted.
    refs:
      - standards/canonical/detailed/live-exporter.md
      - standards/canonical/detailed/neo4j.md
  - id: F5
    kind: drift
    text: >-
      neo4j.md shows lifeos-neo4j as an inline file:// dependency. Paul's convention is a plain dependency
      with a path under [tool.uv.sources]. Confirm and correct it before the neo4j standard spreads.
    refs:
      - standards/canonical/detailed/neo4j.md
  - id: F6
    kind: confirmation
    text: >-
      AGENTS.md already lists the detailed standards a repo has in a "Read before" table and does not load
      them. The gap is the standards a repo does not have, so no second index is needed.
  - id: F7
    kind: confirmation
    text: >-
      lifeos-harness imports no HTTP or LLM library. It asks TabbyAPI through urllib which model is loaded,
      and starts OpenCode or another program in a container, which makes the model calls. No import can show that.
  - id: F8
    kind: confirmation
    text: >-
      Five repos import httpx (control-plane-graph, lifeos-embeddings, lifeos-ingestor, lifeos-schemata,
      lifeos-synaptex), and all five call a model. lifeos-embeddings only gets embeddings. In
      control-plane-graph some files use httpx for GitHub and Slack, so rules --for will give the llm rules
      for those files too.
  - id: F9
    kind: confirmation
    text: >-
      All six repos that depend on lifeos-neo4j take it from tool.uv.sources with ../lifeos-neo4j,
      editable. neo4j.md now shows that form (F5).
  - id: F10
    kind: premise_invalid
    text: >-
      The table with all bootstrap standards as always would have sent the graph, live-host, delegation and
      parsed-log rules to every repo. Corrected by D18.
  - id: F11
    kind: confirmation
    text: >-
      After the conversion 11 of 228 rules are enforced by something that runs without an agent starting it.
      For 14 more the check exists, but nothing runs it. 52 checks are still to be built. 15 rules changed
      group, 14 of them to planned for that reason, and black and shfmt to auto-fix (black is in both).
  - id: F12
    kind: drift
    text: >-
      Before Instruction 6 the session agent showed Paul a rough trigger preview that named 11 repos. Only
      infra-dirthaven, lifeos-collector, lifeos-core, lifeos-dashboard-builder, lifeos-envprofiler,
      lifeos-jobwatch and lifeos-neo4j are left for a blind answer. The explorer marks the others.
  - id: F13
    kind: bug
    text: >-
      The delegated lint crashed on a rules.yaml that is not UTF-8. The tests had not covered it. Fixed
      with a test.
  - id: F14
    kind: bug
    text: >-
      Review of the delegated resolver found two faults that the tests missed, both fixed with a test. Python
      files with a byte-order mark were skipped, and syntax warnings of other people's code were printed.
  - id: F15
    kind: confirmation
    text: >-
      The preview of 18 repos gives 23 additions in 11 repos, in about one second. It finds the 8 known gaps.
      The other three are lifeos-embeddings, lifeos-ingestor and lifeos-synaptex, for llm through httpx. The
      three repos of D25 get what Paul expected, apart from the two ops standards (Q7).
  - id: F16
    kind: confirmation
    text: >-
      Blind spot: datasource-graph-analyzer writes Cypher from Python (exporters/cypher_exporter.py and
      utils/term_ingester.py) and imports no Neo4j library, so no trigger selects neo4j for it. Every other
      repo with Cypher text in Python is matched.
  - id: F17
    kind: confirmation
    text: >-
      llm-stack is on the ops base, has three Python files and no pyproject.toml, and would get eight
      Python standards, the always-loaded delegation and parsed-log rules among them.
  - id: F18
    kind: bug
    text: >-
      The first contradiction review (35 entries, tools/contradiction-review/reports/2027-01-01-run-1.md) found
      F2, F3 and F4 but missed F1, and named branches as a subject without findings. So C4 failed. The prompt
      got a second pass for absolute words, and a second run on the same standards follows. That run is weaker
      evidence, because the prompt was changed after the miss.
  - id: F19
    kind: confirmation
    text: >-
      The second run (46 entries, run-2.md) found F1-F4. Each run found pairs that the other missed, so one
      run is not enough to call a set of standards free of contradictions.
  - id: F20
    kind: bug
    text: >-
      Checked by running them: a script that ends with a bare main "$@" runs when it is sourced (ops-shell),
      logging.setLevel does not exist (python-cli), and %f is printed literally as a date format
      (logging-contract). Under python -m, __name__ in main.py is __main__, which breaks rule 1 of the logging
      contract; lifeos-jobwatch already works around it.
  - id: F21
    kind: confirmation
    text: >-
      A third review on the corrected standards (37 entries, run-3.md) still finds pairs in standards that
      spread. Two come from the fixes themselves: loops that change hosts do not ask for a check per host, and
      the warning for skipped entries clashes with the DEBUG level for LLM pre-filters. Confirmed apart from
      that: apoc.map.fromPairs takes pairs, not a flat list (APOC manual), and the jobwatch parser rejects a
      logger name with a hyphen, which ops-shell allows for a script name.
  - id: F22
    kind: confirmation
    text: >-
      In copies, generate with the configs of D30 gives both repos the expected standards and no drift after it.
      The dry run on 18 repos still removes no standard. lifeos-hostops is on a feature branch.
checks:
  - id: C1
    text: >-
      Every rule outside the unlisted standards has an id, and a placement and status or the rule it repeats.
      standards lint fails without them
    result: pass
  - id: C2
    text: The preview finds the 8 known gaps, the httpx callers of F8, and Paul's answers for three repos
    result: pass
  - id: C3
    text: Paul has read every match in the repos without known gaps, and no false one is left
    result: pass
  - id: C4
    text: The contradiction report finds F1-F4 without being told about them
    result: fail
    reason: The first run found F2, F3 and F4, and missed F1 (F18). The second run found all four, but only after the prompt was changed because of the miss (F19).
  - id: C5
    text: No standard that reaches a new repo contradicts another standard that repo has
    result: fail
    reason: >-
      The confirmed pairs that would mislead an agent are fixed (D33, D35). Minor pairs in the third report are
      left for part d, such as when to ask before updating docs and the missing lower bound in an example.
  - id: C6
    text: After the rollout every repo still has every standard it had in the baseline
    result: pending
  - id: C7
    text: rules --for gives the same rules as the preview for the same file, also for a path that does not exist yet
    observed: 215 existing and new files in 18 repos, no difference from the resolver
    result: pass
  - id: C8
    text: The resolver, rules.yaml and rules --for name no agent runtime outside agent-specific standards, checked by a test
    observed: tests/test_standards.py::test_shared_rule_code_names_no_agent
    result: pass
debt:
  - id: T1
    text: >-
      Approvals by Paul have no workflow. They are asked for in a chat or a session file, and nothing lists
      what is waiting. An approval dashboard is needed. This part does not wait for it.
    scope: other_repo
    target_repo: lifeos-dashboard-builder
blockers: []
produced: []
```