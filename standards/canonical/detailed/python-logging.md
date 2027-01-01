---
id: std-python-logging
title: Python logging
classification: mandatory
applies_to:
- code
- workspace
load_mode: on-demand
base: python
order: 30
summary: Logger naming and what each level is for.
read_when: Adding log output to Python code
trigger: {paths: ["**/*.py", "pyproject.toml"]}
---
# Python logging

## Logging

- Use `logging.getLogger(__name__)` at module level, and use that logger inside classes too.
  Never name a logger after a class: the logging contract needs the package name first.
- In `main.py` write the name out: `logging.getLogger("<package>.main")`. Under
  `python -m <package>.main`, `__name__` is `"__main__"`, which breaks the logging contract.
- `--debug` flag sets `logging.DEBUG`; default is `logging.INFO`
- `logger.info()` for significant discoveries and milestones
- `logger.debug()` for detail-level tracing, and for a fallback that loses nothing
- `logger.warning()` for entries skipped on purpose, a fallback that loses data, unresolved
  references, non-fatal issues. Routine filtering by design is no skipped entry: log it at `debug`
- `logger.error()` for failures, also when the run goes on without the failed record — always include context: `f"Failed to process {item}: {e}"`
- Never use `print()` for logging — use rich console for user output, logger for diagnostics
