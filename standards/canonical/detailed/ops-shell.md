---
id: std-ops-shell
title: Shell scripts and ops tooling
classification: mandatory
applies_to:
- code
- workspace
load_mode: on-demand
base: ops
order: 60
summary: Bash conventions, shellcheck, dry runs, idempotency, output streams and errors.
read_when: Writing or changing a shell script or ops helper
trigger: {paths: ["**/*.sh"], shebangs: [sh, bash]}
---
# Shell scripts and ops tooling

## Languages & Tooling

- **Bash** for scripts (`#!/usr/bin/env bash`). Assume bash ≥ 4.4 unless a target
  host's notes say otherwise.
- **POSIX `sh`** only for scripts that must run where bash is absent (BusyBox,
  OpenWrt, minimal containers). Give those a `#!/bin/sh` shebang and keep them free
  of bashisms. Record which hosts need this in the host inventory.
- **Lint**: `shellcheck -x` must be clean for every script. Disable a check only
  inline (`# shellcheck disable=SC2086 # reason`), always with a reason.
- **Format**: `shfmt -i 4 -ci` (4-space indent, indented `case` branches).
- **YAML / JSON config**: 2-space YAML indent; validate with `yamllint` / `jq .`
  where installed before committing.
- **Python is allowed for helpers that outgrow shell** (structured data, APIs,
  anything needing real error handling). Write it as a `uv` script with inline
  dependency metadata (`uv run --script tools/<name>.py`). Once a helper needs
  modules or tests of its own, it belongs in its own repo on the Python base.

## Shell Script Conventions

- Start every bash script with `set -euo pipefail`. A script that must tolerate a
  failing command handles it explicitly (`if ! cmd; then …`), never by dropping
  `-e`.
- Every script opens with a header comment: one-line purpose, `Usage:`, flags, and
  what it changes. It also answers `-h` / `--help` with the same text.
- Quote every expansion (`"$var"`, `"$@"`). Use `[[ … ]]` for tests in bash.
  Declare function variables `local` in bash; plain `sh` does not guarantee it.
- Put logic in functions, and call `main` only when the script is executed. Then a test can
  source it without running it. End a bash script with:
  ```bash
  if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
      main "$@"
  fi
  ```
- Anything that changes a host takes `--dry-run`. A dry run prints each command it
  would run and changes nothing.
- Scripts are idempotent: a second run with the same inputs changes nothing and
  says so.
- Create temp files with `mktemp` and clean them up with `trap … EXIT`. Never write
  to fixed paths in `/tmp`.
- Never parse `ls` output. Use globs or `find -print0` with `read -r -d ''`.
- Exit non-zero on failure, with a message that names what failed and on which
  host.
- Executable entry points are `chmod +x` and committed that way
  (`git update-index --chmod=+x`). Sourced helpers are not executable.

## Output & Logging

- Data goes to stdout; diagnostics, progress and errors go to stderr, so scripts
  compose in pipes.
- Status emoji for human-facing output: `✅` success, `🔍` discovery / scanning,
  `⚠️` warning, `❌` failure. _(recommended)_
- Scheduled scripts (cron, systemd timers) log one line per event, as
  `YYYY-MM-DD HH:MM:SS [LEVEL] <script>: <message>`. Write `<script>` with underscores, such
  as `nightly_backup`: the log parser rejects a hyphen. Use `LEVEL` one of `INFO`,
  `WARNING`, `ERROR`. `WARNING` means degraded but the run continues, and `ERROR`
  means a unit of work failed. Each run ends with one `SUMMARY key=value …` line
  carrying its counts and status.
- Never log a secret. Mask tokens and passwords even at debug verbosity.

## Error Handling

- Check preconditions up front (required commands with `command -v`, required
  variables, reachable host) and fail before changing anything.
- A loop that only reads, or whose items do not affect each other, goes on after a failure:
  record it, continue, and report every failure at the end with a non-zero exit.
- A loop that changes hosts checks each host before it goes on to the next, and stops at the
  first failure. Report which hosts were changed,
  which one failed and which were not reached, and exit non-zero.
- Retry only operations that are safe to repeat, with a bounded count and a delay.
