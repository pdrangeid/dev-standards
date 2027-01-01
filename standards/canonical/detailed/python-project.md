---
id: std-python-project
title: Python project structure, configuration and errors
classification: mandatory
applies_to:
- code
- workspace
load_mode: on-demand
base: python
order: 50
summary: Repository layout, config.py and .env rules, error handling and required docs.
read_when: Creating modules, reading configuration, handling errors or writing project docs
trigger: {paths: ["**/*.py", "pyproject.toml"]}
---
# Python project structure, configuration and errors

## Error Handling

- Never let a single bad record crash the whole run — catch, log, continue
- Collect and surface skipped/failed items at the end of a run — never silently drop them
- Fallback chains: try clean path first, then defensive fallbacks; log a fallback that
  loses nothing at `debug` level, and one that loses data at `warning` level
- Defensive attribute access on objects with variable structure:
  prefer `getattr(obj, 'attr', None)` over direct attribute access _(recommended)_

## File & Directory Structure

```
<project_name>/
├── pyproject.toml
├── README.md
├── ARCHITECTURE.md              # Required for all projects
├── AGENTS.md                    # Generated bootstrap: core rules, pointers, session protocol
├── requirements.txt             # Pinned runtime deps (generated)
├── requirements-dev.txt         # Points to pyproject.toml dev extras
├── <package_name>/
│   ├── __init__.py
│   └── main.py                  # CLI entry point (typer app)
├── config/
│   └── config.yaml              # Primary project config
├── docs/
│   ├── STATUS.md                # Next Steps and Technical Debt
│   ├── standards/               # Generated detailed standards, read on demand
│   └── usage_instructions.md
├── tests/
│   └── data/                    # Test fixtures
└── output/                      # Generated artifacts (gitignored)
```

An agent runtime that does not read `AGENTS.md` itself also gets its own bridge file;
see the agent-specific standard for that runtime.

## Configuration Conventions

- All project configuration lives in `config/` — never hardcode paths,
  credentials, or environment-specific values in source code
- Credentials exclusively via `.env` (gitignored) — always provide `.env.example`
- A `config.yaml` (or project-named equivalent) is the primary config file,
  loaded at startup via a dedicated `config.py` module
- Never load config inline in business logic — always via `config.py`
- `config.py` is the only module that reads `.env` and YAML —
  everything else receives config as parameters. Two exceptions: a test `conftest.py` may call
  `load_dotenv()`, and a shared library such as `lifeos-neo4j` reads its own profile file
- Config should be loaded once at startup and passed down —
  not re-read on every function call

## Documentation Standards

- Every project must have:
  - `README.md` with Quick Start showing the core workflow with example CLI invocations
  - `ARCHITECTURE.md` explaining design philosophy, data flow, and component responsibilities
- `ARCHITECTURE.md` must include a component table: Component | Responsibility | Key Logic
- Inline docstrings on all public methods — one-liner minimum, full docstring for complex logic
- Complex fallback logic should have inline `logger.debug()` comments explaining
  *why* each fallback exists, not just what it does
