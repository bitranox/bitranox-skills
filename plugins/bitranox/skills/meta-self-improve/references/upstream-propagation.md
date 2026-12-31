# Propagating skill (or hook) improvements upstream

Most self-improve output is personal (memory, project CLAUDE.md) and stays local. A SHARED,
DISTRIBUTED artifact is different: a skill or a `hooks/` script installed from a plugin or
marketplace, or the self-improve skill and its gate themselves. An edit to the INSTALLED copy is
overwritten by the next plugin update and reaches nobody else - the SOURCE repo is the single
source of truth; the installed copy is ephemeral. Creating a globally-useful hook only in the local
`~/.claude/hooks` + `settings.json` is the exact mistake this loop prevents.

**Scope guard (decide first):** only propagate SHARED artifacts. A project-specific skill or hook
(one living in a project's own `.claude/`) stays in that project - never symlinked, never PR'd.

**QUEUE THE INTENT THE MOMENT YOU JUDGE IT SHIPPABLE - before you do the work.** The classic loss is
not a bad PR, it is a good intent that never became one: the session ends, the private fact survives
in the store, and "this should become a skill change" evaporates with the context. Nothing used to
record it. So the instant a learning looks skill/hook-worthy:

    bash <plugin>/hooks/run-python.sh <plugin>/skills/meta-self-improve/contrib_queue.py add \
      --what "<the change>" --target "skill:<name>|hook:<name>" --why "<the evidence>" "<cwd>"

That queue is DURABLE and per-project: SessionStart surfaces it every session and does NOT consume it
(unlike the miss-audit), so the intent outlives the session and gets picked up when the work suits.
Queue first, then do the steps below now or later. `contrib_queue.py list` shows what is pending
(numbered); `contrib_queue.py drain` clears it and records each entry as shipped, so a drained
intent is not queued again - ONLY after the change actually shipped.

**Claim an entry before you work it** whenever another session may sweep the same queue.
`contrib_queue.py claim --match <text>` stamps it with this session's id and a 4-hour expiry
(`--hours` to change it), and `list` and the dream room's SessionStart listing show
`[claimed by <id>, Nm left]`. A claim another session holds refuses with exit 1 and names it:
leave that entry, or ask that session. Claim again to extend; `release --match <text>` hands it
back unfinished. `ship` and `drop` close a claimed entry like any other, since whoever lands the
work records it. Without a claim two sweeps work the same entry and meet in a merge conflict.

**Close every entry by its OUTCOME, and close it individually.** `ship --match <text> --note <where
it landed>` for one that DELIVERED; `drop --match <text> --reason "<why>"` for one that turns out
FALSE (you verified the claim and it is wrong) or SUPERSEDED (a later release already covers it).
Either way it has to leave the queue, or every future dream re-reads and re-evaluates it forever.
Select with `--match`, not `--index`: an index comes from a listing and SHIFTS under the previous
close, so two closes from one listing hit the wrong second entry. Every verb acts on the queue of
ONE project, keyed by a hash of the cwd (or the path passed) at
`~/.claude/self-improve-audit/<hash>.contrib.jsonl`, so a `list`/`ship`/`drop` run from a different
directory than the `add` sees another or an empty queue and refuses with `no queued contribution
matches`. Run `contrib_queue.py queues` first: it lists every queue with its key, open count and
project path; then close the entry from that project's dir or address it as `queue_key:<hash>`,
which every verb accepts. `drain` closes the WHOLE queue at
once and fits only a sweep where every entry shipped. `contrib_queue.py shipped` and
`contrib_queue.py rejected` show what left and why; count closed entries with them, never by the
lines of `<hash>.contrib-rejected.jsonl`, which despite its name holds BOTH outcomes, told apart
only by each record's `outcome` field. The drop writes a TOMBSTONE, which is
the part that makes it stick: `add` dedups only against the LIVE queue, so without the tombstone the
next dream that re-notices the same gap silently re-queues it. A re-add of a dropped intent is
refused and says so. An out-of-range index is refused rather than deleting the wrong entry.

Dropping is a JUDGEMENT, so record the evidence in `--reason`: "verified false, <the check you ran>"
or "shipped in <version>". A queue entry you merely doubt is not a drop - test it and find out.

**A queued entry's FIX and its numbers are hypotheses; only its DEFECT was observed.** The fix was
written in the moment the defect was noticed, by someone busy with something else, and nothing has
tested it; a figure the entry cites can come from documentation rather than from a measurement.
Because the entry reads like a decision already taken, the measurement is the step that gets
skipped. So before writing code: re-check the evidence (re-run the measurement it cites, and check
the gap is not already shipped, see below), re-derive the fix from the defect, write at least one
alternative shape, and measure the shapes against each other. For anything that fires on a pattern
(a router, a guard, a nudge), that measurement is a replay of the real corpus with `guard_replay`
or `corpus_prompts` from `bitranox:compuse-toolbox`. Measured once: a queued router fix lost far
more fires than it gained on such a replay, while the opposite shape gained. Ship what the
measurement supports, and when it differs from what was queued, say so in `ship --note`: the note
is the only record a later reader gets, and one reading "as queued" makes an untested approach look
validated.

**Before writing a queued documentation contribution, check it is not already shipped elsewhere.**
The entry's `--target` is a guess made when the learning was captured, and the rule often already
lives in a sibling skill that owns the TRIGGER rather than the topic (one measured queue drain: 4
of 9 documentation entries were already shipped, 3 of them in a sibling). So search EVERY shipped
skill (each `SKILL.md` and its `references/`), not only the one the entry names, plus the local
layer (`~/.claude/skills/`, `~/.claude/commands/`), which can hold detail no shipped skill has.
Read the matching lines instead of trusting a hit count or a miss, and try each spelling: a
hyphenated pattern misses the spaced form (`defense-in-depth` does not find "defense in depth"),
and a literal command such as `cp -a` misses the same rule worded as prose. When a sibling already
carries the rule and its trigger fires where the reader needs it, drop the entry with
`--reason "already in <skill>/<file>"` rather than adding a second copy, which will drift. When it
carries the rule but is not loaded where the reader needs it, add a one-line pointer to it in the
skill that IS loaded there, never a second copy of the rule. Re-check
the file even for a rule queued earlier in this session: context can hold text the repo has since
changed.

When you add or change a shared skill or hook:

1. **Confirm scope.** Shared/distributed, not project-specific. If unsure, stop and keep it local.
2. **Scan the diff.** Grep for secrets, credentials, private hostnames/IPs, internal paths, and
   personal or project codenames. Nothing sensitive leaves the machine. Sensitivity is something to
   STRIP, not a disqualifier: if the rule still teaches once the private specifics are replaced
   with generic placeholders, scrub and contribute the cleaned version; only a rule USELESS without
   its specifics stays private.
3. **Route by who and how - the gate decides the path:**
   - Maintainer, interactive (a human approving live): the live approval IS the gate - commit to
     the default branch and push, no PR ceremony.
   - Maintainer, unattended/async (scheduled or background run): open a structured self-PR for an
     auto-review agent or the maintainer to merge.
   - Outside contributor: fork, then a structured PR.
4. **Bump the distributed version (REQUIRED for version-gated installs).** Read the repo's
   CONTRIBUTING/release docs first. If the artifact ships by version (a plugin's `plugin.json`, an
   npm/PyPI package), bump it per the repo's semver convention IN THE SAME COMMIT and note it in
   the subject - without the bump, every install stays on the old copy and the change ships to
   nobody. Docs-only changes may be exempt (check the repo's rule).
5. **Confirm, then apply.** One short permission prompt, then the routed path. For a PR, structure
   it so a downstream agent can merge or reject without guessing:
   - Title: `skill(<name>): <one-line change>` (or `hook(<name>):` / `gate:` / `docs:`); append
     `; bump to X.Y.Z` if the repo's history does.
   - Body: **Motivation** (the learning that prompted it), **What changed** (file by file),
     **Scope** (shared, applies beyond this setup), **Safety** (diff scanned, no secrets/PII/infra).
   Keep the diff minimal and focused on one skill or hook.

**Running the push gate** (`githooks/pre-push`, which runs the repo's whole test suite before a
push). Prepare the machine first, since a red gate costs the full run:

- **uv:** the gate takes its Python and the test packages from uv. Is uv missing, install it first
  (Windows: `winget install --id astral-sh.uv -e`; Linux and macOS: the installer at
  `https://docs.astral.sh/uv/getting-started/installation/`). Is it there, bring it to the latest
  version with `uv self update`; a uv that a package manager installed refuses that, so update it
  through that manager. Let uv fetch Python (`uv python install 3.14`), no other installer.
- **Windows needs Developer Mode.** The tests create symbolic links, and without it they fail with
  `OSError: [WinError 1314]`, on the untouched default branch too. The push gate turns it on by
  itself when it is missing: Windows shows one prompt for `reg.exe`, and the user has to confirm it,
  so tell them before you start the gate. By hand, from the repo root:
  `uv run --no-project --python 3.14 python plugins/bitranox/skills/meta-self-improve/windows_symlinks.py ensure`
  (`check` only reports; `ensure` shows the same prompt). The setting works at once, with no new
  login: run the gate again. Exit 1 means the prompt was declined, nobody answered it, or a policy
  blocks the setting; the push then stops, and the user turns it on under `ms-settings:developers`.
- **A red gate is repaired, not bypassed.** Failures that the default branch shows as well still need
  their cause fixed on the machine or in the test. `git push --no-verify` is the user's decision,
  never yours.

**Applying a batch through subagents** (a dream's skill-fit step, a queue sweep): a `SKILL.md`
edit is refused unless the session holds a skill-writer receipt AND the editing agent itself
loaded `bitranox:meta-skill-writer`, and a marketplace commit that changes a skill's `SKILL.md` is
refused without a review checklist in that skill's `.skillwriter/`. So follow
`bitranox:meta-skill-writer` Step 0 for the dispatch: arm the receipt before the first dispatch,
tell each applier to invoke `bitranox:meta-skill-writer` before its first `SKILL.md` edit, and
make sure every skill with a changed `SKILL.md` gets its own `.skillwriter/checklist-*.md` with
its `Decisions:` line before the commit, from the applier or from you.

**Maintainer local setup:** symlink the installed shared-skill directories into the repo clone so
in-place edits land in git instead of the ephemeral install. Symlink ONLY shared skills. The step-2
scan is mandatory before any push or PR.
