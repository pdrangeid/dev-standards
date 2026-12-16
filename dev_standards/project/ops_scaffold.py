"""Files for a new ops-base repo (layout from ``claude/base-src/ops.md``).

Only the ``AGENTS.md`` header stub is written here. Its standards body and the
``.session/`` scaffold come from ``refresh-dev-standards.sh`` (D7), so an ops repo made
by ``project new`` is byte-for-byte what a later refresh would produce.
"""

# Tracked directories get a .gitkeep; backups/ exists but is gitignored.
TRACKED_DIRS = ("scripts", "lib", "config", "hosts", "runbooks")
IGNORED_DIRS = ("backups",)

GITIGNORE = """\
# Secrets / environment — names go in .env.example, values never in git
.env
.env.*
*.env
!.env.example

# Pre-change copies of host files (base-ops: never commit host captures)
backups/

# Editors / OS
.vscode/
.idea/
.DS_Store
*.swp
*.tmp
"""

ENV_EXAMPLE = """\
# Names of the secrets this repo's scripts read, one per line, no values.
# Copy to .env (mode 600, gitignored) and fill in on the host that runs them.
"""

CLAUDE_MD = "@AGENTS.md\n\n## Claude Code\n"


def agents_stub(name: str, purpose: str, modules: list[str]) -> str:
    """Header + Project-Specific seed; refresh fills in everything above the split."""
    return f"""\
<!-- AUTO-GENERATED: base:ops + modules[{",".join(modules)}] -->

## Project-Specific

> This section is maintained by Claude during coding sessions.
> Run `refresh-dev-standards.sh` to update the auto-generated sections above
> without touching anything below this line.

### Overview

{purpose}

### Layout

`scripts/` entry points, `lib/` sourced helpers, `config/` non-secret config,
`hosts/<host>/` per-host records, `runbooks/` procedures, `backups/` (gitignored).
Update this when the layout changes.

### Next Steps

1. Fill in README Quick Start and the ARCHITECTURE component table for {name}.

### Technical Debt

_None yet._

### Review Log
"""


def readme(name: str, purpose: str) -> str:
    """README with a Quick Start stub (base-ops Documentation Standards)."""
    return f"""\
# {name}

{purpose}

## Quick Start

```bash
# Replace with the most common tasks, as exact commands that work when pasted.
scripts/<task>.sh --dry-run
```

## Layout

| Path | What |
|---|---|
| `scripts/` | Executable entry points (shellcheck-clean, +x) |
| `lib/` | Sourced shell helpers (not executable) |
| `config/` | Non-secret config and templates |
| `hosts/<host>/` | Per-host config, notes, inventory record |
| `runbooks/` | Step-by-step procedures, one per task |
| `backups/` | Pre-change copies of host files (gitignored) |

Secrets: variable names are in `.env.example`; values live in `.env` (mode 600,
gitignored) on the host that needs them.
"""


def architecture(name: str, purpose: str) -> str:
    """ARCHITECTURE with the base-ops component table (Component | Host | ...)."""
    return f"""\
# Architecture: {name}

{purpose}

## Hosts and network

_Which hosts this repo manages, the network they sit on (subnets, DNS, VPN), and
where each host's record lives (`hosts/<host>/`)._

## Components

| Component | Host | Responsibility |
|---|---|---|
| _component_ | _host_ | _what it does_ |

## Data flow

_How a change moves from this repo to the hosts (which script, which runbook)._
"""
