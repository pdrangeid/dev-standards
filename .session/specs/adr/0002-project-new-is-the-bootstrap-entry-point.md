---
tags: [scaffolding, workspace, registry, cli]
domain: dev-standards
scope: ecosystem
created: 2026-12-16
---
# ADR-0002: `project new` is the bootstrap entry point; setup-project.sh stays Python-only

Status: accepted
Deciders: Paul Drangeid

## Context

Starting a project took about a dozen manual steps across four tools (llm-stack, 2026-12-16):
`setup-project.sh` (Python only, and it never creates the GitHub repo), a hand-started ops
repo plus `refresh-dev-standards.sh`, `registry add`, and a hand-written `workspace.yaml`
plus `workspace new`. Nothing chained them, so each project was bootstrapped a little
differently. Until now the bash scripts were described as "the canonical mechanism" and the
Python package as additive. Decisions D1 and D3–D13 in
`.session/2026-12-16-project-bootstrap-command.md` lead here.

## Options Considered

1. Grow `setup-project.sh` (a `--base ops` path, GitHub creation, registry and workspace
   steps) — rejected because the registry and workspace logic already live in Python with
   validation, and calling them from bash would mean either shelling back into Python for
   each step or duplicating the validation. Bash is the wrong place for structured YAML
   edits; that is why the workspace module was written in Python in the first place.
2. Port the whole scaffold, including fragment fetching and the Python layout, into
   Python — rejected because `refresh-dev-standards.sh` and `setup-project.sh` are tested,
   are what downstream repos already run, and a port would create a second implementation
   of the same output that drifts. Reusing them costs one subprocess call each.
3. A Python orchestrator (`dev-standards project new`) that calls the existing Python code
   in-process and the existing scripts as subprocesses, with a small native ops scaffold —
   chosen.

## Decision

`dev-standards project new` is the recommended way to start a project. It orchestrates:
the `workspace` and `registry` modules in-process, `refresh-dev-standards.sh` (with
`DEV_STANDARDS_RAW=file://<checkout>/claude`) to render an ops repo's `AGENTS.md`, and
`setup-project.sh` (with `PROJECTS_DIR=<repos_root>`) for the Python base. The ops layout
is written natively by the command. `setup-project.sh` stays Python-only: do not add a
`--base ops` path, GitHub creation or registry/workspace steps to it. Extend `project new`
instead. The scripts remain the canonical way to render and refresh a repo's `AGENTS.md`;
`project new` must never compose `AGENTS.md` itself.

## Consequences

- `setup-project.sh` gains only environment overrides (`PROJECTS_DIR`), so a direct run
  and a run through `project new` produce the same scaffold (session check C5).
- The ops scaffold has two sources: file contents in `dev_standards/project/ops_scaffold.py`
  and the layout description in `claude/base-src/ops.md`. Nothing checks that they agree;
  a change to one needs a matching change to the other.
- The Python package is no longer purely additive: it is now the front door, and it shells
  out to the scripts. A change to either script's arguments or environment contract
  needs a matching change in `dev_standards/project/steps.py`, which
  `tests/test_project_cli.py` partly covers (it fakes `setup-project.sh`; the refresh script
  runs for real).
- Workspace YAML edits are a line-anchored insert (D11). A second kind of edit (remove a
  repo, change modules) means switching to ruamel.yaml round-trip, not adding more regexes.

## Revisit Triggers

- A second scaffold base beyond python and ops is needed (for example a TypeScript repo):
  decide then whether scaffolds move fully into Python.
- `setup-project.sh` needs a change for a reason other than `project new`, and that change
  would make the two paths produce different scaffolds.
