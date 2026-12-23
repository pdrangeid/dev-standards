---
id: std-python-tooling
title: Python language, packaging and dependencies
classification: mandatory
applies_to:
- code
- workspace
load_mode: on-demand
base: python
order: 10
summary: Python version, formatter, linter, test layout, uv usage and dependency pinning.
read_when: Writing or changing Python code, dependencies or pyproject.toml
sources:
- claude/base-src/python.md#Language & Runtime
- claude/base-src/python.md#Package Management
- claude/base-src/python.md#Dependencies (Core Stack)
---
# Python language, packaging and dependencies

## Language & Runtime

- **Python ≥ 3.11** (use match statements, `X | Y` union types, `tomllib`, etc. freely)
- **Project config**: `pyproject.toml` only — no `setup.py`, no `setup.cfg`
- **Formatter**: `black` (line length 88)
- **Linter**: `ruff` (rules: E, F, W, I, UP, B)
- **Testing**: `pytest` with `pytest-cov`; test files in `tests/`, named `test_*.py`

## Package Management

- `uv` is the preferred package manager and script runner for all projects
- Always document `uv` invocations first in README and usage docs:
  ```sh
  # Preferred
  uv run python -m <package>.main <command> --debug

  # Fallback (traditional venv activated)
  python -m <package>.main <command> --debug
  ```
- Install dependencies with `uv pip install -e .[dev]` — not bare `pip install`
- Use `uv venv` for environment creation — not `python -m venv`
- `uv run` does not require activating the venv — prefer it for one-off execution _(recommended)_
- Legacy projects using `argparse` should migrate to `typer` when next significantly touched _(recommended)_

## Dependencies (Core Stack)

| Library | Role |
|---|---|
| `typer` | CLI entry points |
| `rich` | Console output, progress, logging display |

- Always pin with `>=` lower bounds, not `==` exact pins (unless a breaking change requires it)
- Dev extras in `[project.optional-dependencies] dev = [...]` — never in main `dependencies`
