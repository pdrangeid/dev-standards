---
id: std-session-management
title: Session files, ledger and ADRs
classification: mandatory
applies_to:
- code
- workspace
load_mode: on-demand
order: 100
summary: Session file format, ledger keys, ADR rules, and the start and close procedures.
read_when: Starting, updating or closing a session file, or writing an ADR
trigger: always
---
# Session files, ledger and ADRs

## The `.session/` Directory

Every project contains a `.session/` directory for structured session files. It is the
bridge between architecture/planning sessions and implementation sessions, whichever
agent runs them.

```
.session/
├── _template.md                  # canonical template — do not edit, copy to create sessions
├── specs/
│   └── adr/                      # durable decisions, one numbered ADR per file (always tracked)
│       ├── index.md              # table: number, title, status, date — the fast lookup path
│       ├── _template.md          # ADR template — do not edit, copy to create ADRs
│       └── NNNN-short-title.md   # e.g. 0001-two-pass-llm-split.md
├── archive/
│   └── review-log-YYYY.md        # the Review Log, one file per year (created on demand)
└── YYYY-MM-DD-[topic].md         # active or archived session files (tracked)
```

**ADR rules**
- One decision per file, numbered sequentially. Numbers are permanent — never reused,
  never renumbered. Supersession is a status change on the old file
  (`Status: superseded by ADR-0012`), never a deletion.
- `index.md` is the lookup path: an agent should be able to answer "did we already
  decide this?" from the table alone, and open an ADR only for its full rationale.
- Copy `_template.md` to create an ADR. If `specs/adr/` is missing (older project),
  create it from the ADR templates in dev-standards.
- ADRs are for durable/architectural decisions. Routine fixes and minor refactors
  belong in the Review Log only.

## Session Files

A session file is one markdown file with two machine-readable parts, validated by
`session-lint` against the schema in dev-standards (`dev_standards/session_schema/`):

- **YAML frontmatter** (`schema_version: 1`, `id` = filename stem, `title`, `status`,
  `status_reason`, `created`, `repos` with exactly one `primary`, `branch`, `links`).
  `status` is `draft | active | blocked | complete | superseded | abandoned`;
  `blocked`/`abandoned` need a `status_reason`. A file with no frontmatter, or with
  older frontmatter that has no `schema_version`, is legacy.
- **One `## Ledger` section** holding exactly one ` ```yaml session-ledger ` fence with
  typed lists (IDs in brackets):

  | Key | Holds |
  |---|---|
  | `runs` | one entry per sitting: `date`, `surface`, `summary`, `commits` (`repo@sha`) |
  | `outcome` | `met \| partial \| not_met \| abandoned`, plus a note |
  | `decisions` [D] | `proposed \| accepted \| rejected`; `origin: user \| agent \| carried` (`carried` needs `carried_from`); `answers`, `supersedes`, `adr` |
  | `questions` [Q] | `open \| resolved \| deferred`; resolved needs `resolution` or an answering decision |
  | `findings` [F] | `bug \| premise_invalid \| confirmation \| drift` |
  | `checks` [C] | `pending \| pass \| fail \| not_run`; `fail`/`not_run` need a `reason` |
  | `debt` [T] | `this_repo \| other_repo \| platform` (`other_repo` needs `target_repo`) |
  | `blockers` [B] | `kind`, `owner`, `open \| cleared` |
  | `produced` | artifacts created: `kind` (graph label, e.g. `ShellScript`), `ref`, `repo` |

- **IDs and references.** Items are `D1`, `Q1`, `F1`, `C1`, `T1`, `B1` within a file.
  Same-file refs are `#Q1`; cross-file refs are always qualified
  `<repo>/<session-id>#Q1`, and session refs are `<repo>/<session-id>`.
- **Links point backward in time. Never edit a closed file to record what happened
  later.** A newer file's decision `answers` or `supersedes` an item in an older
  file; "resolved"/"superseded" is derived from those incoming links. That is why a
  decision has no `superseded` status.
- **Locked decisions live in the ledger**, as `origin: user` or `origin: carried`
  entries. Context prose refers to them by ID rather than restating them.
- YAML keys are snake_case. Never parse these blocks with regex. Locate them, then
  `yaml.safe_load` them.
- The published JSON Schemas (`schemas/session-header.v1.schema.json`,
  `schemas/session-ledger.v1.schema.json` in dev-standards) capture shape and enums
  only. Cross-field rules (id/date match, one primary repo, same-file refs, status
  vs. ledger contents) are enforced only by `session-lint`, so JSON Schema
  validation is necessary but not sufficient.

Run the linter from any repo (exit 1 on any error):

```sh
uvx --from git+https://github.com/pdrangeid/dev-standards@develop session-lint .session/
# No GitHub access: use a local checkout
uvx --from ~/develop/dev-standards session-lint .session/
```

It lints `*.md` recursively, skipping `_template.md`, `specs/` and `archive/`.
Legacy files are reported as info (`--strict` makes them errors).

## Starting a session

Before touching any code:

1. Read `AGENTS.md` (always)
2. Check for a session file: `ls .session/`. If a dated `.md` file has `status: draft`
   or `active` in its frontmatter (legacy files: a `Status:`/`status:` line), read it
3. For a conforming file, set `status: active` and append a `runs` entry (`date`,
   `surface`, a placeholder `summary`)
4. Read `docs/STATUS.md` if it exists (Next Steps, Technical Debt)
5. Skim `specs/adr/index.md` if it exists; open only the ADRs the session file
   references or that the index shows are relevant (skip `superseded`/`deprecated`)
6. Confirm your understanding of the **Goal** and **Constraints** before proceeding

If no session file exists, ask the user if there's a session to load or proceed with
their in-chat instructions.

## During a Session

- Record decisions, questions, findings, checks, debt and blockers in the `## Ledger`
  block as they happen, with the next free ID of each kind (legacy files: append to
  `## Decisions Made This Session`)
- If a constraint or out-of-scope boundary is hit, surface it explicitly rather than silently working around it
- Never edit the `_template.md` in a repo: it is a generated copy. To change the template,
  edit its source in dev-standards. For a session, copy it, rename it, then edit that file

## Closing a Session

When the user signals the session is complete:

1. Close the ledger: fill this run's `summary` and `commits`, set every check's
   `result`, set `outcome`, and set the final `status` (`complete`, or `blocked` /
   `abandoned` with a `status_reason`). Then run `session-lint` on the file; it must
   pass. (Legacy file: update its `Status:` line instead.)
2. Identify any decisions that should be promoted to an ADR (durable/architectural)
   or to a standard (conventions every session must know)
3. Offer to write them: each durable decision gets a new numbered file in
   `specs/adr/` copied from `_template.md` — not a freeform addition to a baseline doc
4. Append each new ADR to `specs/adr/index.md`; if it supersedes an earlier ADR,
   update that ADR's `Status:` line and its index row. A ledger decision that gets
   an ADR carries an `adr: ADR-NNNN` pointer
5. Append an entry to the **Review Log** (see below)
6. Update `docs/STATUS.md`: remove completed **Next Steps** and add newly unblocked
   ones; add new deferred items to **Technical Debt**
7. Follow the Session Close Checklist (docs, deps, commit)

Commit these updates together with the session file closure, including any ADR and index
changes. If they drift, every later session starts with stale context.

## Review Log

- Entries go straight into `.session/archive/review-log-<year>.md`, appended at the end,
  where `<year>` is the year in the entry's own date. There is no copy in `AGENTS.md` and
  nothing to rotate.
- If the file doesn't exist, create it with the header `# Review Log Archive — <year>`.
- Shape: `**YYYY-MM-DD — Title**` followed by one paragraph covering what was built, what
  changed, and any bugs fixed. When the underlying decision has its own ADR, write a
  short pointer instead of re-describing it (e.g. "See ADR-0012 for the two-pass split
  rationale."). Prose-only entries remain right for routine fixes and minor refactors.
- Never put Review Log entries in `CHANGELOG.md`. It is a release-facing artifact in a
  different format for a different audience.
- The log is history. Read it when you need the background of an earlier change, not at
  every session start.

## Authoring workflow _(recommended)_

Session files are typically drafted in a planning session and dropped into `.session/`
before an implementation session begins:

1. The planning session produces `.session/YYYY-MM-DD-topic.md`
2. The file is added to the repo
3. The implementation session is told: `"Read .session/YYYY-MM-DD-topic.md and proceed"`

This keeps planning and implementation separate, with the full decision trail in version
control.

## Session Close Checklist

When a user signals they're done for the session (e.g. "ok that's good for now",
"let's stop here", "committing this"), quickly check:

1. Were any docs updated to match what was built? If not, offer to do it now.
2. Are there any deferred decisions or known issues worth noting somewhere?
3. Have any new dependencies been added that need recording in the project's
   manifest (`pyproject.toml`, a package list, a host's install notes)?
4. Is there anything that should be committed that hasn't been?

Keep this lightweight — one short prompt, not an interrogation.
