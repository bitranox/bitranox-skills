# The skill decision ledger: old-base worktrees and entry format

Reference page of `bitranox:meta-skill-writer`, read from its SKILL.md ("Planning Before You Start, Step 0b").
SKILL.md holds the procedure; this page holds the detail it points at.

A worktree branched before `skill_decisions.py` existed has no such file, and SKILL.md's Step 0b command exits 2
("can't open file"). Run the installed plugin's copy instead, pointed at the worktree's skill,
where `<installed>` is the plugin's version directory under
`~/.claude/plugins/cache/<marketplace>/bitranox/`:

```bash
python3 <installed>/hooks/skill_decisions.py show <skill> \
  --skill-dir <worktree>/plugins/bitranox/skills/<skill> --kind rejected,removed --full
python3 <installed>/hooks/skill_decisions.py show <skill> \
  --skill-dir <worktree>/plugins/bitranox/skills/<skill>
python3 <installed>/hooks/skill_decisions.py add \
  --skills-dir <worktree>/plugins/bitranox/skills --from-file <entries.json>
```

The two `show` commands read that worktree's own ledger. `add` takes the skills directory under the
plural `--skills-dir`, not one skill's directory, and writes the entries into the worktree's ledger.

The `kind` field is one of:

- `rule` - a rule the text now states. Carries `anchors`, phrases quoted from the skill; every
  other kind has `"anchors": []`.
- `removed` - a rule the edit takes out.
- `rejected` - an alternative not adopted, or a gap declined for a reason that will still hold the
  next time someone proposes it. A decline that only fits this edit stays in the checklist.
- `void` - withdraws an entry written in error, named in `supersedes`, together with what that
  entry did: voiding an entry that superseded another makes the other live again. A void cannot
  target a void (`add` refuses it). To restore a voided entry, add it again with its `why` saying
  it restores that entry: the id is a hash of the entry, so an unchanged copy with the same date
  is refused as identical, while the changed `why` gives it a new id.
- **Correcting an entry already written:** never edit its line. The id is a hash of the whole entry,
  so any edit, even a path inside `evidence.text`, makes every gate refuse the ledger ("id: does not
  match the entry (edited after it was written?)"). An entry not yet on origin's default branch:
  delete its line, run `add` again with the corrected entry, and replace the old id in the
  checklist's `Decisions:` line and in any commit message that cites it. An entry already pushed:
  leave it and add a `void` naming it, plus the corrected entry.

Each entry also has `topic` (lowercase letters, digits and dashes, at most 40 characters,
starting with a letter or digit; reuse the topic of an entry it supersedes), `decision`, `why`,
`reopen_if` (not needed for `void`), `evidence`, `origin`, and three lists: `anchors`,
`supersedes` (ids this entry replaces) and `refs` (free-text pointers such as a checklist file
name or a commit subject; `[]` when none). `origin` is one of `authored` (an editor's own entry,
the usual one), `baseline` (the baseline pass below), `ab` (a decision an A/B test settled) and
`imported` (carried over from an older record). All three lists are required in every entry,
`[]` when empty: `add` refuses an entry that leaves one out ("supersedes: must be a list of
strings"), so a first rule that supersedes nothing still carries `"supersedes": []`.
`evidence` is `{"tier": ..., "text": ...}`, exactly those two fields, the tier saying how the
decision was established:

- `measured` - you ran or measured it (a probe, a test, a replay).
- `user` - a user decision, cited by date in `text`.
- `argued` - reasoning, no measurement.
- `inherited` - taken from a source nobody here re-checked (a changelog, a reviewer's claim).

`add` always assigns `v` and `id`, keeps a `date` you supply (`YYYY-MM-DD`) and otherwise sets
today's UTC date, and refuses an invalid entry with one line per problem. A file naming several
skills is all or nothing: one refused entry writes none of them. An anchor is counted in the
working-tree text of the files git tracks, so `git add` a new Markdown file before quoting from it
(an edit to a tracked file counts unstaged). `add` counts it in the skill directory whose ledger it
writes (under `--skills-dir`, else `plugins/bitranox/skills` at the git top of the cwd): the
marketplace copy, never in a tool repo's twin. For a mirrored skill edited in its tool repo, write
the same text into that marketplace checkout or worktree before the `add`, or every anchor of the
new text reads found 0. Entry text is public, so it names no private host, path or repo.

- **Picking an anchor:** quote 20 to 200 characters that are the stable core of one rule: unique
  in the skill's Markdown (`add` refuses a phrase it finds zero times or twice), not a heading,
  not inside a table row, preferably the clause that would have to change if the rule changed.
  Line wraps, blockquote and list markers and table padding do not break a match; rewording does.
  An anchor is one line: a newline or other control character in it is refused, so write a
  phrase that wraps in the skill with a space where the line breaks.
  In a mirrored skill avoid the three by-convention divergences: the `name:` field, a trailing
  `(<name>)` on the H1, the self-install blockquote.
- **Baseline pass:** when a skill has no `rule` entries yet and the edit is a rewrite or an A/B
  test, first record its load-bearing rules as `rule` entries with `"origin": "baseline"`, in a
  commit of their own, so the rewrite is checked against them.
