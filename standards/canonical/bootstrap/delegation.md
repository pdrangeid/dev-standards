---
id: std-delegate-coding
title: Delegate code-writing
classification: mandatory
applies_to: [code, workspace]
load_mode: bootstrap
section: principles
base: python
order: 15
summary: Which code goes to the local model through lifeos-harness, and which does not.
trigger: {paths: ["**/*.py", "pyproject.toml"]}
---
- You plan, write the task and its tests, and review. The local model writes the code: hand
  it over with `lifeos-harness delegate`. Read the delegation standard (section 4) first.
- **Delegate** a feature, bug fix or refactor in one Python repo that tests can specify.
- **Write it yourself** when it is smaller than its task text would be, spans repos, or
  needs a network, a database, a real model or new packages. Tests, docs, standards and
  session files are yours too.
- When you write code yourself that fits "Delegate", say why in one line before you start.
  The user's word on who writes it wins.
- A passed task means ready for review, never done. Review the whole diff before you merge.
- Skip this section if you are the model doing a delegated task.
