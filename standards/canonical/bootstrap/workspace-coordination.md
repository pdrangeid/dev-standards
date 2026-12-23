---
id: std-workspace-coordination
title: Working across repos
classification: mandatory
applies_to: [workspace]
load_mode: bootstrap
section: context-loading
order: 20
summary: Which AGENTS.md governs where, and how cross-repo sessions record their work.
sources:
  - claude/modules/workspace.md#Precedence
  - claude/modules/workspace.md#Working in a repo
  - claude/modules/workspace.md#Session protocol
---
- Before reading or changing code in a repo listed under Repos, read `<repo>/AGENTS.md`
  and follow it. It governs code inside that repo, including where that repo keeps its own
  Next Steps and Review Log.
- This file governs cross-repo coordination, shared resources such as the graph, and
  session protocol.
- In a session file's frontmatter the workspace itself is the `primary` repo (its `name`);
  each repo the session changes is `secondary`. Commit refs are `<repo>@<sha>`.
- Every commit, in any repo, includes the trailer `Session: <session-file-stem>`.
- A decision that affects one repo is also recorded in that repo, and each repo the session
  changed gets its own Review Log entry.
