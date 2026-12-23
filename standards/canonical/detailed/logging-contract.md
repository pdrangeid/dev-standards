---
id: std-logging-contract
title: Logging contract between tools
classification: mandatory
applies_to:
- code
- workspace
load_mode: on-demand
base: python
order: 40
summary: Five machine-parse rules for any tool whose log another tool reads.
read_when: Changing logs, run summaries or package names of a scheduled or parsed tool
sources:
- claude/base-src/python.md#Logging Contract (Inter-Tool)
---
# Logging contract between tools

## Logging Contract (Inter-Tool)

Any tool whose stdout/stderr is captured to a log file that another tool parses
must satisfy these five rules. They are a **machine-parse contract, not a style
guide** — `lifeos-jobwatch` reads the four nightly cron logs into a run/issue
model and its parser depends on them. Rules 1 and 5 exist because of specific
measured fragility; see
`lifeos-jobwatch/.session/2026-09-02-jobwatch-pre-freeze-golden-census-logging-contract.md`.

1. **Root logger name equals the distribution package name, with underscores.**
   `logging.getLogger(__name__)` from a module inside `lifeos_synaptex/` satisfies
   this. The root segment is a durable identifier — renaming it is a breaking
   change requiring a graph migration, the same as renaming a node label.
   The procedure (re-key job telemetry in place with jobwatch's
   `scripts/migrate_package_rename.py` before the next nightly emit) is in
   `lifeos-jobwatch/.session/specs/adr/0001-rekey-telemetry-on-package-rename.md`.
2. **Every scheduled job runs under the `run_uv_script.sh` wrapper**, so its log
   carries `>>> Executing <script> at <when>` and
   `<<< Finished <script> rc=<n> duration_sec=<n> at <when>`. The footer is
   authoritative for run status and makes per-job terminator markers unnecessary.
3. **Level semantics.** `WARNING` = degraded but the run continues.
   `ERROR` = a unit of work failed. `CRITICAL` / uncaught = the run is dead.
   These drive `warn_count` / `error_count` and downstream event caps (ERROR is
   never capped), so inflating a warning to an error has direct graph cost.
4. **Timestamp format is `%Y-%m-%d %H:%M:%S,%f`, host-local**, matching the
   current `PYLOG` grammar. Structured / JSON logging is a welcome future change
   but is a new parse branch, not a drop-in — coordinate it with the consuming
   tool.
5. **Any rich summary table must be accompanied by a plain log line carrying the
   same values**, e.g.
   `[INFO] lifeos_synaptex.tools.ingest: SUMMARY nodes=412 rels=1180 status=partial`.
   Box-drawing table parsing is the most fragile path in a log reader and is
   often the only structured-data path out of these tools — a redundant text
   line demotes it from load-bearing to convenience. This is the single
   highest-value rule in the list.
