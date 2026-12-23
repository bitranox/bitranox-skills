# Checklist 2026-12-23 - when the table formatter reflows a file

Change: in "Commit the table formatter's output on the base before a fan-out that may touch
Markdown", the sentence on the trigger. A Markdown file is reflowed once an agent edits it (Edit,
Write or a shell command); a committed file no agent edits is left alone. The advice, the recovery
and the measurement are unchanged.

- [x] Decisions: none - the recorded rule (format on the base first, or keep the file out of every
      brief) stands and its anchor is still in the text; only the description of the hook changed
- [x] Step 0b: `skill_decisions.py show process-agents-dispatching-parallel`, and with
      `--kind rejected,removed --full`, read before the edit; the one rejected entry (a dispatch
      nudge) is not touched.
- [x] Skill type: technique; test approach: retrieval and application questions, text-only probes
      on `opus` and `haiku` given the paragraph.

## The claims, run against the hook

- [x] Fresh worktree of a repository with two unaligned committed files, `reformat-md-tables.py`
      given a Bash event: no diff.
- [x] One prose line changed by a shell command: both tables of that file reflowed, the other file
      left alone. One prose line changed and an Edit event: both tables of that file reflowed.

## RED (old text, 2 cells)

- [x] Asked whether the file changes in the worktree of an agent that never edits Markdown: opus
      "Yes. Read literally, no edit is needed", haiku "Probably yes". Opus also reported that the
      trigger contradicts "keep the file out of every brief".

## GREEN (final text, 2 cells, same six questions)

- [x] Both answer no, quoting "a committed file no agent edits is left alone"; both still say all
      five tables change after a prose edit and after a sed edit, format on the base first when a
      brief needs the file, and do nothing when no brief touches it. Nothing from RED was lost.

## Skill gaps and their disposition

- [x] Closed: the trigger's scope and the contradiction with "keep the file out of every brief".
- [x] Declined, outside this correction and reported for a follow-up: `git diff -w` also lists
      separator rows whose dash count changed (seen in the hook run above), and a real change inside
      a table row has to be retyped into the base's row.
- [x] Declined, owned by `bitranox:docs-md-table-formatting`: the formatter's exact command line.
- [x] Declined, plain from the heading ("before a fan-out"): the commit comes before the worktrees.

## Quality

- [x] `skill_decisions.py check process-agents-dispatching-parallel`: 0 findings.
- [x] Added lines: at most 100 columns, ASCII only, present tense, no history phrase. Frontmatter
      unchanged. The sentence after the insertion names its subject again ("handle the reflow").
