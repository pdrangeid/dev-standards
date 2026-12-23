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
sources:
- claude/base-src/python.md#Logging
---
# Python logging

## Logging

- Use `logging.getLogger(__name__)` at module level for all modules
- Use `logging.getLogger("ClassName")` inside classes
- `--debug` flag sets `logging.DEBUG`; default is `logging.INFO`
- `logger.info()` for significant discoveries and milestones
- `logger.debug()` for detail-level tracing and fallback logic
- `logger.warning()` for skipped entries, unresolved references, non-fatal issues
- `logger.error()` for failures — always include context: `f"Failed to process {item}: {e}"`
- Never use `print()` for logging — use rich console for user output, logger for diagnostics
