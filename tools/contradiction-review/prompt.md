# Find contradictions in a set of coding standards

You get a folder of standards. Coding agents load them as instructions. Find the pairs of statements that an
agent cannot both follow, or that would make two careful agents act differently. Report only. Edit nothing.

## How the files reach an agent

- `canonical/bootstrap/*.md`: every agent loads these at the start of each session, as one text.
- `canonical/detailed/*.md`: an agent opens one when its task matches `read_when` in the frontmatter.
- `agent-specific/*.md`: for one runtime only.
- The frontmatter says who gets a file: `base`, `module`, or everybody when it has neither. A pair counts also when
  no project has both files today.

## What counts

1. Two rules that cannot both be followed, in two files or inside one.
2. A rule that asks for what another rule, or a tool that another rule requires, rejects. Think about what the required
   tools do with the settings that are given.
3. The same rule in two places with a different scope or strength: one says always, the other allows an exception.
4. An example or code block that breaks a rule, in its own file or in another.
5. A statement of fact that another file denies, such as who owns a task or which project is the only one that does
   something.

Not a contradiction: the same rule said twice in the same sense, a detail that one file adds, a general rule with an
exception that names itself, style, and gaps.

## How to work

Read every file in full, one after the other. For each rule ask which other files speak about the same subject, and
compare the exact words. Then go through the subjects once more across all files: branches and commits, connections and
drivers, writing values into queries, types and syntax, dependencies and versions, secrets and configuration, logging,
tests, docs, templates and generated files, who decides or approves.

Then make one more pass for absolute words: all, every, only, always, never, no. For each such statement, look for a
sentence that permits, describes or assumes a case outside it. Look in the same list and the next sentence first: a
pair that stands close together reads as one rule and is easily missed. An exception counts as named only if the
absolute statement itself points to it. Do not write that you found nothing in a subject before this pass.

Read only the folder you were given. Do not look at other files, the history or other sessions, and do not guess what
the answer is supposed to be.

## Report

One entry for each pair, the most harmful first:

- **Severity:** `conflict` (cannot follow both), `differs` (scope or strength), or `example` (an example breaks a rule)
- **A:** file, line, and the exact words
- **B:** file, line, and the exact words
- **Why:** one or two sentences, with a concrete case in which an agent would go wrong
- **Who meets both:** everybody, or the bases and modules that bring the two files together

Say how sure you are where it depends on how a tool behaves. End with the number of files you read and the subjects in
which you found nothing. Do not propose new wording.
