---
id: std-graph-write-policy
title: Graph write policy
classification: mandatory
applies_to: [code, workspace]
load_mode: bootstrap
section: principles
module: neo4j
order: 40
summary: How and when anything may be written to a shared graph.
sources:
  - claude/modules/neo4j.md#Cypher Generation Standards
  - claude/modules/neo4j.md#Relationship Type Governance
  - claude/modules/neo4j.md#What NOT to Do (Neo4j)
---
- Graph writes happen by running pipeline tools. An ad-hoc write is allowed only where
  "Graph access" below enables it; state what it creates or changes first, and record the
  result in the session ledger.
- Every write is idempotent: `MERGE` on a stable, non-null key, never `CREATE` for a node
  that may already exist.
- Never invent a node label or relationship type. Define and document it first.
- Never put raw user data into Cypher text. Use parameters or the project's escape helper.
- Connect through `lifeos-neo4j` profiles. Never write your own driver setup or hardcode a
  URI.
