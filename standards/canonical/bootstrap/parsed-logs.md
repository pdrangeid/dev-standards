---
id: std-parsed-logs
title: Parsed logs
classification: mandatory
applies_to: [code, workspace]
load_mode: bootstrap
section: principles
base: python
order: 30
summary: Job logs are a machine-read contract between tools.
sources:
  - claude/base-src/python.md#Logging Contract (Inter-Tool)
---
- Logs of scheduled jobs are parsed by other tools. Before changing a logger name, log
  format, level or summary line, read the logging contract (section 4).
- Every run summary table is accompanied by one plain `SUMMARY key=value …` log line.
