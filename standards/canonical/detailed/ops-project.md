---
id: std-ops-project
title: Ops repository structure, secrets and docs
classification: mandatory
applies_to:
- code
- workspace
load_mode: on-demand
base: ops
order: 70
summary: Repository layout, where host facts and secrets live, runbooks and required docs.
read_when: Adding files, host config, secrets or runbooks to an ops repo
sources:
- claude/base-src/ops.md#File & Directory Structure
- claude/base-src/ops.md#Configuration & Secrets
- claude/base-src/ops.md#Documentation Standards
---
# Ops repository structure, secrets and docs

## File & Directory Structure

```
<repo>/
├── README.md
├── ARCHITECTURE.md              # Hosts, network topology, what runs where
├── AGENTS.md                    # Generated bootstrap: core rules, pointers, session protocol
├── docs/
│   ├── STATUS.md                # Next Steps and Technical Debt
│   └── standards/               # Generated detailed standards, read on demand
├── .env.example                 # Names of required secrets, no values
├── scripts/                     # Executable entry points (shellcheck-clean, +x)
├── lib/                         # Sourced shell helpers (not executable)
├── config/                      # Non-secret config and templates
├── hosts/
│   └── <host>/                  # Per-host config, notes, inventory record
├── runbooks/                    # Step-by-step procedures, one per task
└── backups/                     # Pre-change copies of host files (gitignored)
```

Adapt this to the repo, and record the actual layout in
`ARCHITECTURE.md`. Keep
anything generated or host-captured that is not reviewed source (backups, exports,
cloned third-party repos) out of git.

## Configuration & Secrets

- Hostnames, IPs, ports and paths live in config files (`config/`, `hosts/<host>/`),
  never inline in scripts. Scripts read them through one sourced loader
  (e.g. `lib/config.sh`); nothing else parses config.
- Secrets live only in `.env` / `*.env` files or host-local files outside the repo,
  all gitignored. Always provide `.env.example` with the variable names.
- Never commit private keys, VPN or Tailscale auth keys, API tokens, admin
  passwords or password hashes, even in a private repo. If one is committed, rotate
  it. Removing the commit is not enough.
- Secret files on hosts are mode `600` and owned by the account that reads them.

## Documentation Standards

- Every repo must have:
  - `README.md` with a Quick Start showing the most common tasks as exact commands
  - `ARCHITECTURE.md` describing the hosts, the network (subnets, DNS, VPN), and
    what runs where
- `ARCHITECTURE.md` must include a component table: Component | Host | Responsibility
- Every script documents itself in its header comment and `--help`.
- A procedure with more than a couple of manual steps gets a runbook in `runbooks/`:
  purpose, preconditions, steps with exact commands, how to verify, how to roll back.
