---
id: std-delegation
title: Delegating code to the local model
classification: mandatory
applies_to:
- code
- workspace
load_mode: on-demand
base: python
order: 15
summary: How to write a delegated task, run it, review the branch and handle a hand-back.
read_when: Building a feature, fixing a bug or refactoring in a Python repo
trigger: {paths: ["**/*.py", "pyproject.toml"]}
---
# Delegating code to the local model

`lifeos-harness delegate` gives one task to a local model in a container and returns a
branch to review, or hands the task back. It works from any folder. `lifeos-harness` does not
have to be in the workspace, and you do not edit it to delegate.

If the command is missing, say so in one line and write the code yourself. Offer the install:
`uv tool install --editable <lifeos-harness checkout>`.

## Does the task fit?

All of these must hold:

- It changes one repo, which has a `.venv` and lies in the harness's repos folder.
- Tests can say whether it works, without a network, database, real model or new package.
- It fits in one review. Split a larger change, and merge each part before the next one
  builds on it.
- You can describe it completely. The model cannot ask questions.

Work that is mostly a design question is not ready: settle the design first, then delegate.

## 1. Write the task

Put the folder outside the target repo, for example in a temporary folder. The harness keeps
its own copy.

```
<folder>/
  task.yaml
  prompt.md                       # starts with a "# Title", which becomes the commit subject
  tests/tests/test_x.py           # visible: tests/ stands for the root of the repo
  held_back/tests/test_x_edge.py  # a few the model does not see, same layout
```

```yaml
id: my-repo-short-name            # the branch becomes feature/delegated-<id>
repo: my-repo
task_class: feature-single-repo   # or bugfix, refactor, cypher
base: develop                     # a branch or commit that holds all the work it builds on
session: my-repo/YYYY-MM-DD-topic # the session file this work belongs to
acceptance_tests: [tests/test_x.py]
held_back_tests: [tests/test_x_edge.py]
base_must: fail                   # pass for a refactor
```

- Name the files to look at, and the exact names, messages and formats the tests rely on.
- Say what must not change, and which files not to edit.
- Write every requirement and edge case in the prompt. A held-back test checks that the model
  read the text. It is no place for a requirement that the text leaves out.
- Read the prompt again as if you did not know the code. A gap in it is usually in the tests
  too, and then nothing catches it.
- Never put a secret in a task folder.

## 2. Check it, then run it

```sh
lifeos-harness delegate <folder> --check-only   # uses no model
lifeos-harness delegate <folder>                # can take over an hour: run in the background
```

- `--check-only` runs the tests at `base`. Read why they fail in the logs folder it names: a
  missing feature is right, a typo in a test is not.
- The target repo's working tree and current branch are not touched. Keep working meanwhile,
  but not on the same files.
- Run one delegation at a time. It refuses to start while nightly jobs need the model. Use
  `--in-quiet-hours` only when the user asks for it.

## 3. Act on the outcome

| Outcome | Exit | Do this |
|---|---|---|
| `ready_for_review` | 0 | Review the branch (below) |
| `handed_back` | 1 | Find out why (below) |
| `not_started` | 2 | Read the reason: a faulty task, a wrong test result at base, another model loaded, quiet hours, or a branch that exists |

### Review

Passing tests do not show what the tests forgot. Before you merge:

1. Read `result.json`. Look at `changed_tests` and `gone_tests` first: the gate reports
   changed or removed tests but does not fail on them.
2. Read the whole diff: `git diff <base>...feature/delegated-<id>`. Look for what tests miss:
   error paths, files or state that belong to someone else, wrong docs.
3. Run the command or flow for real. Work about model replies needs the real model.
4. Fix what you find in later commits, with a test where it matters. Do not amend the
   delegated commit: its `Delegated-Model` trailer marks the local share.
5. Merge into your own feature branch, or as the git standard says. The harness never merges
   or pushes.

### Hand-back

1. Read the test output and the patch. Suspect the task first: a faulty test or an unclear
   prompt is as likely as a weak model.
2. If the task was at fault, correct it and delegate again.
3. If the task was sound, ask the user to load the second local model, then repeat with
   `--model <name>`. Do not swap models yourself: other jobs share the server.
4. If that fails too, or the user would rather not wait, write the code yourself and start
   from the saved patch if it helps.

## 4. Record it

In the session ledger, note each delegation in the `runs` summary: the task id, the outcome,
and what the review found. Record a fault that the tests missed as a finding.
