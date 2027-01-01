---
id: std-python-cli
title: Python CLI conventions
classification: mandatory
applies_to:
- code
- workspace
load_mode: on-demand
base: python
order: 20
summary: Typer app layout, the --debug flag, console output and status emoji.
read_when: Adding or changing a CLI command
trigger: {imports: [typer, argparse, click], dependencies: [typer]}
---
# Python CLI conventions

## CLI Conventions (Typer)

- One `typer.Typer()` app per project, in `main.py`
- Commands should be named for their action (verbs: `run`, `export`, `analyze`, `scan`)
- Use `--debug` flag on all commands; wire it to `logging.setLevel(logging.DEBUG)`
- Use `rich` console for all user-facing output — not bare `print()`
- Register all commands in `pyproject.toml` under `[project.scripts]`
- Emoji status indicators in console output _(recommended)_:
  - `✅` success / completion
  - `🔍` discovery / scanning
  - `✨` new discovery / heuristic match
  - `🔗` relationship found
  - `🌿` enrichment
  - `⚠️` warning (via `logger.warning`)

Example invocation pattern (always document in README):
```sh
uv run python -m <package>.main <command> --flag value --debug
```
