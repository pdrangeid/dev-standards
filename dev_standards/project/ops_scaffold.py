"""Files for a new ops-base repo (layout from the ``ops-project`` standard).

The standards in ``AGENTS.md``, ``docs/standards/`` and the ``.session/`` scaffold come
from ``generate``, so a new repo has no drift from the start.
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

# `generate` adds the standards above this section and never changes it.
AGENTS_MD = """\
## Project-Specific

### Layout

`scripts/` entry points, `lib/` sourced helpers, `config/` non-secret config,
`hosts/<host>/` per-host records, `runbooks/` procedures, `backups/` (gitignored).
Update this when the layout changes.
"""


def status(name: str) -> str:
    """docs/STATUS.md with the first next step."""
    return f"""\
# Status

## Next Steps

1. Fill in README Quick Start and the ARCHITECTURE component table for {name}.

## Technical Debt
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
