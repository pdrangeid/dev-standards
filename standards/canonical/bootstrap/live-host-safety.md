---
id: std-live-host-safety
title: Live host safety
classification: mandatory
applies_to: [code, workspace]
load_mode: bootstrap
section: principles
module: infra-ops
order: 50
summary: The limits on changing real machines and networks.
sources:
  - claude/modules/infra-ops.md#Change Safety
  - claude/modules/infra-ops.md#Backups
  - claude/modules/infra-ops.md#Lockout Prevention
  - claude/modules/infra-ops.md#Privilege (sudo)
  - claude/modules/infra-ops.md#Verification
---
- Read-only inspection runs freely. Before any command that changes a live host, say what
  it changes and how to undo it, and wait for a yes.
- Write the rollback down and back up the file before the change. One host, one change,
  then verify.
- Never take down the interface, VPN path or DNS the session depends on without the user's
  explicit go-ahead in that same message, and name the way back in first.
- Use `sudo` for single commands only. Never open a root shell, weaken privilege controls,
  or store or pass a sudo password.
