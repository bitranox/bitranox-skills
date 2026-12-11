# Dream core (single source for ALL consolidation skills)

The pieces every consolidation skill shares - `bitranox:meta-dream-nap` (the cwd's chain),
`bitranox:meta-dream-tree` (one tree), `bitranox:meta-dream-crosstree`/`-deep` (across trees) -
live HERE exactly once. A dream skill's own SKILL.md carries only its SCOPE DELTA and unique
steps; if you are about to restate something below in one of them, stop and reference this file
instead (the contract test fails duplicated family literals).

## The scope ladder (each skill states exactly one rung)

| Skill                       | Scope                                                            |
|-----------------------------|------------------------------------------------------------------|
| meta-dream-nap              | the cwd's ALTITUDE CHAIN only (project -> ancestors -> anchor)   |
| meta-dream-tree             | ONE knowledge tree, TREE-WIDE (every level under the anchor)     |
| meta-dream-crosstree(+deep) | ACROSS trees (discovery over discovery_roots; lift-or-copy only) |

## Script homes (the helper scripts ship inside their owning skill, NOT hooks/)

- `dream_state.py` (mode / due / done / session-review / session-reviewed / saw-promotable /
  should-promote / promoted) -> `<plugin>/skills/meta-dream-tree/dream_state.py`
- `reconcile_memory_index.py` (--check) -> `<plugin>/skills/meta-self-improve/reconcile_memory_index.py`
- `versionrot.py` (scan --tree / --chain: facts naming a superseded version) ->
  `<plugin>/skills/meta-dream-tree/versionrot.py`
- `bodyshrink.py` (--store: fact bodies now under half their size earlier in the store's git
  history) -> `<plugin>/skills/meta-dream-tree/bodyshrink.py`

Launch any of them cross-platform through the same shim as the engine:
`bash <plugin>/hooks/run-python.sh <script> ...`, where `<plugin>` is the installed plugin dir
(`~/.claude/plugins/cache/bitranox-skills/bitranox/<version>`) or the source repo's
`plugins/bitranox`. Bare script names below refer to these homes.

## Level enumeration - `find`, never a bare `grep -r` (and cross-check the count)

Enumerate the tree's levels with the `find` below (or `grep --no-ignore-files`),
NEVER a bare `grep -r`. In a Claude Code bash session `grep` forwards to the `claude` search backend,
which honors `.gitignore` by default; `bmk` adds `CLAUDE.local.md` to a repo's `.gitignore`, so
`grep -rl BITRANOX-MEMORY-INDEX` silently returns a fraction of the levels (measured: 17 of 43 - every
project-level store missing) and the miss looks like success. A dream scoped by that grep scores
itself tree-wide while it only saw one chain. (`.claude-memory/facts/` is git-TRACKED, so a grep over
the bodies is sound - it is the CLAUDE.local.md pointer files that are gitignored.)

**`find` OVER-counts too, and the excess does not read as noise.** The gitignore miss above is one
direction; the other is a VENDORED copy of the plugin. An install under a repo's own
`.venv/lib/python3.x/site-packages/` carries REAL pointer blocks, and `find` has no gitignore
behaviour to skip it, so those files enumerate as levels. Measured on this tree: `find` returned 100
levels against `reconcile_memory_index.py --check-tree`'s 98, the two extra being one vendored plugin
copy under a repo's `.venv`. Because those blocks are real, the cross-check then reports two slugs
pointed at from two levels each - which reads as a tree-UNIQUENESS VIOLATION in the store rather than
as vendored files in the scan, while the store itself was clean (`--check-tree`: 0 problems). Exclude
them in the command itself:

```bash
find <anchor> -name CLAUDE.local.md \
     -not -path '*/.venv*' -not -path '*/site-packages/*' -not -path '*/node_modules/*'
```

`-not -path '*/.venv*'` matches the PREFIX deliberately: a bare `*/.venv/*` misses `.venv-win`,
`.venv-3.12` and `.venv-bmk`. Then cross-check the result against `--check-tree`'s own level count
and CHASE a disagreement rather than averaging it - a gap of 2 in 100 is exactly the size that gets
waved through, and the "a count in the hundreds" tell does not fire at it.

**Cross-check every enumeration or parse against a second method before acting on it.** A silent
under-count is the recurring failure of this whole procedure (one run hit three: a grep enumeration,
a slug regex that omitted the dot, a freshness checker comparing the wrong lists - each under-reported
and was acted on). Confirm a level list, a slug set, or a duplicate scan with an independent count
(e.g. `find | wc -l` vs the tool's own number) before you trust it.

**Verify every parallel WRITE fan-out from ground truth, not the agents' reports.** When you dispatch
one subagent per level to write descriptors (`set-scope`) or to apply moves, `set-scope` replaces a
level's descriptor text WITHOUT ASKING (it keeps only a stored `TOPICS:` line), so a subagent that
writes the wrong `--proj` silently clobbers a sibling level and still reports success on the
correct path (observed: one agent wrote `projects/`'s descriptor into `infra/`, discarding what
another agent had just written there). After ANY such fan-out, re-run the freshness/enumeration
check over ALL levels and diff each level's on-disk descriptor against what its own agent
RETURNED - keep each agent's returned text, because the pre-dream backup holds only the stale
version you were replacing, so it is your only restore source for a clobber.

## Mode (the user can switch off the asking)

Read the mode first (`dream_state.py mode`; knobs in `~/.claude/.bitranox-memory.json` via
`self_improve_signals.load_config()`):
- **`propose`** (default): apply safe private-memory consolidation, EXCEPT a misplacement
  re-home to the tree top (the anchor), which it PROPOSES: the report lists the fact and its cost
  (the bytes it adds to the top block: the UTF-8 length of its pointer line plus the newline) for
  the user's approval, and the fact stays where it is. Re-homes to every level below the top are
  applied, and so is a corroborated promotion to the top, one the gate lets through:
  `should-promote` printed `promote`, asked with `--source user` for a user-stated concrete rule.
  The report prints its cost for information and never lists it as a proposal. Apply CLAUDE.md
  consolidation under the reachability invariant (see Boundaries) and REPORT every file touched;
  route skill changes to a self-PR. Mention the `dream_mode` knob (`bitranox:meta-memory-settings`)
  at the end.
- **`auto`**: no per-change prompts - CLAUDE.md edits as above, plus ship skill changes directly;
  a misplacement re-home to the tree top is applied and its cost printed in the report.
- **`off`**: no nudges; a manual run consolidates PRIVATE memory only, and PROPOSES a misplacement
  re-home to the tree top as propose mode does. That holds for every dream of the family the user
  runs, the cross-tree ones included: none of them edits a `CLAUDE.md` or ships a skill change
  under `off`.

In a tree with a topic list, a fact tagged with topics that no level has would get its line at
the tree top. That is a move to the top too and follows the same three rules: proposed with its
cost and its earlier binding restored in propose mode and under `off`, tagged with its cost
printed in auto (meta-dream-tree step 5, which shows how to see it before the render).

## Boundaries (the whole family; skills point here, they do not restate it)

- **Private memory + the curated stores:** back up, then apply (reversible via the backup); a
  misplacement re-home to the tree top follows Mode (proposed in propose mode and under `off`,
  applied with its cost in auto), while a corroborated promotion to the top is applied in every
  mode.
- **`CLAUDE.md`:** back up, then apply, then REPORT per file (in propose and auto; under `off` no
  dream edits a `CLAUDE.md`, see Mode). A rule may be REMOVED only when the
  reachability invariant holds (`dream-passes.md` -> "CLAUDE.md reconciliation"): a covering rule at
  an ANCESTOR directory, delivered as always-loaded text. Otherwise rewrite in place and keep it.
  Git tracking is not a factor - it decides whether an edit needs a commit, never whether a rule
  reaches context.
- **Skills / hooks (shared, published):** never silently edit; route through the upstream-PR loop.
- **Pinned entries:** the engine REFUSES an ordinary `add` on a pinned slug (`PinnedEntry`);
  `amend-pinned` is the deliberate way through, human-only - the dream never calls it. Report a
  pinned fact whose content looks wrong; do not rewrite it. `move`/`relocate`/`rename` carry the
  pin through unchanged and never refuse on it, so re-leveling a pinned fact is ordinary placement
  work, no exception. `retitle` is the exception: it REFUSES a pinned fact and names
  `amend-pinned --title`, so a pinned fact's stale title is reported, never fixed in passing. Archiving is NOT gated by the engine (`reconcile_memory_index.py --archive`
  does not check `pin`) - treat it as un-archivable by the dream's own policy anyway: report it,
  never drop its pointer.
- **Structural moves** (relocating a directory, migrating a memory slug, creating a rung - a new
  curated level, i.e. a pointer block in a dir that has none): always PROPOSED with consequences,
  never applied by the dream. A fact waiting on such a level stays where it is until the level
  exists. Removing a scaffold-noise level (the marker `CLAUDE.md` and empty pointer block heal
  minted) is NOT one of them: the SessionStart self-heal recreates it on the next start in that
  chain, so the dream sets it aside and proposes nothing (meta-dream-tree step 0b).

## Capture-first (unconditional on a manual run)

Enumerate this session's durable learnings and capture via `bitranox:meta-self-improve` BEFORE
consolidating. `not-due` never suppresses capture; an absent store is the trigger to CREATE one;
routing a learning only into a CLAUDE.md is NOT capture. Verify "nothing durable" - never assume.

**Read the session from DISK, not from what you remember.** Run
`dream_state.py session-review "<cwd>" > review.txt 2>&1` first and read the file - the
redirect is not optional, see the truncation note below. Your context is not the session: a compaction clears
the CONTEXT while the transcript FILE survives intact, so anything you "skim from memory" after a
compaction is the summary, and the detail is silently lost. `session-review` returns the material
from disk: the not-yet-reviewed transcript stretch, the SUBAGENT learnings buffered this session
(they are NOT in your transcript at all and die uncaptured), the touched-path ROUTING EVIDENCE
(which repos this session edited that are not the cwd - route `--proj` by SUBJECT), and the SKILLS
INVOKED tally (real data, not recall: if a miss shipped DESPITE a skill that ran, that is the
skill's coverage gap - flag it per `flag-a-skill-when-a-real-bug-slips-past-it`). It is
INCREMENTAL: a per-reviewer watermark means an already-consumed prefix is never re-read, so a second
dream in one session costs nothing and re-analyzes nothing. When the pass is done, run
`dream_state.py session-reviewed "<cwd>"` to advance the mark. That bare form marks only the
transcript this session's last `session-review` for the cwd showed: with no such review, or with
that transcript gone, it refuses with exit 2 and marks nothing, never resolving another session's
file - run `session-review` first, or name the transcript you read with `--transcript <path>`. If
a compaction happened, the Stop gate will not let the session stop until this nap has run.

**Redirect `session-review` to a file. Its output is truncated otherwise, and it does not say
so.** Run it as `dream_state.py session-review "<cwd>" > review.txt 2>&1` and read the file. The
harness only truncates what it RENDERS into the transcript, never what the process writes to a
file, so the redirect avoids the problem instead of repairing it afterwards. Measured: one run
reported 1,590,075 unreviewed bytes in its banner and left 1,590,965 bytes on disk - banner plus
content, the whole stretch, in one pass.

**A stretch over 2 MB comes in PARTS, oldest first.** The banner then carries a `TRUNCATED` line
naming the byte range shown and the range still to come. Capture from that part, run
`session-reviewed` (it advances only to the end of the part shown and prints how many bytes
remain), then run `session-review` again. Its EXIT STATUS says when to stop:

```bash
dream_state.py session-review "<cwd>" > review.txt 2>&1; rc=$?
# rc 0: a transcript part was shown - read review.txt, capture, run session-reviewed, repeat
# rc 1: NOTHING NEW is left of this transcript - the done answer, not a failure; the subagent,
#       routing and skills blocks may still print beside it, so read review.txt once, then stop
# rc 2: an error (no transcript discovered, an unreadable one, a bad argument) - read it, stop
```

Decide by that status, never by searching the output for a marker. Past its banner the output IS
raw transcript, and a transcript quotes whatever its session said, `NOTHING NEW` and `TRUNCATED`
included - a review loop's own earlier commands put them there. A grep over the whole file and a
banner-only `head -N` window both match that text (the window reaches into the transcript whenever
the banner is shorter than N lines), and both have ended a loop after its first part. Stopping
after the first part leaves the rest unreviewed, and the owed-nap gate keeps asking for it.
`session-reviewed` and the other write verbs (`done`, `saw-promotable`, `promoted`) exit 2 with an
error on stderr when their write did not land, so a success line means the state really changed.

**A multi-MB stretch: read it with `--prose`.** A raw part is mostly thinking signatures, usage
blocks, tool output and system reminders, while the learnings sit in the user and assistant text.
`dream_state.py session-review "<cwd>" --prose > review.txt 2>&1` prints only that text plus tool
results that FAILED (skill bodies and other `isMeta` records dropped, each record cut at 3,000
characters with the cut named), and one prose part covers up to 64 MB of transcript, so a stretch
of tens of MB is ONE review instead of a loop of 2 MB parts. Mark it with `dream_state.py
session-reviewed "<cwd>"`, which advances over exactly the window the last review showed, with or
without `--prose`. The exit status and the `TRUNCATED` banner
work as above. Read the raw part instead (no `--prose`) when the question is about a tool call's
input or a successful tool's output, which the prose view leaves out. Do not hand-roll a
transcript condenser: for a transcript that is not a review target (another project's, a
subagent's), `transcript_tail.py --all --role both <transcript>` from `bitranox:compuse-toolbox`
prints its text turns.

Rendered inline the same call is silently cut: the harness PERSISTS the result to its own file and
shows a short preview, and that file is a VIEW of the stretch, not the stretch. Measured twice -
a banner reporting 1,958,654 unreviewed bytes against a persisted 244,360, an eighth; and a
1,259,622-byte stretch against a 2KB preview. Nothing flags the gap, because what you get is
well-formed JSONL that parses cleanly.

So compare the byte count the banner CLAIMS against the size of the file you redirected into. With
the redirect that comparison is a cheap confirmation rather than a recovery step. If you did read
it inline and the numbers differ, read the source `.jsonl` yourself over that byte range (open it,
skip to the offset, extract the record types you need) before running `session-reviewed`. Advancing
the watermark is a one-way discard: it destroys the only pointer to what you skipped.

The same holds for ANY tool output the harness persists because it was too large to show: the file
is a view, possibly truncated, and still well-formed. Before concluding anything from it, compare
the size or count the tool CLAIMED with what the file holds. Advancing a watermark, marking
something reviewed, clearing a queue and pruning a backlog are one class of action: never
discharge one against a persisted view - redirect the command to your own file, or read the source
over the claimed range, first.

**The owed transcript is usually NOT this session's.** The obligation is recorded per PROJECT and
outlives the session that compacted, so it is routinely inherited by a later session that never
compacted at all. `session-review` therefore targets the transcript that ACTUALLY compacted while it
still has unreviewed bytes (unless that session is still running, which leaves it to that
session's own nap), and prints a `READING THE COMPACTED EARLIER SESSION` banner naming that
file; `session-reviewed` marks the same file. Read the banner before deciding whose learnings these
are, and do not clear the obligation any other way - discharging it without reading that file is how
a compacted session's stretch is lost while the run reports itself consolidated.

**Earlier sessions nobody reviewed are LISTED, not read.** The review reads ONE transcript, the owed
one or else the live session's. Every other transcript of the project that still has unreviewed
bytes is listed after it under `OTHER UNREVIEWED TRANSCRIPTS OF THIS PROJECT`, newest first, at most
ten with a count of the rest: an earlier session that never compacted is named by no flag and is
not the live one, so nothing else ever offers it. The list is an offer, not a quota - a project can
hold dozens. Read the ones that may hold uncaptured learnings, newest first, as far as the run
allows: `dream_state.py session-review "<cwd>" --transcript <path> > review.txt 2>&1`, capture,
then `dream_state.py session-reviewed "<cwd>" --transcript <path>` with the SAME path. Parts work
as above. A mark that landed on a stretch nobody read is undone with
`session-reviewed "<cwd>" --transcript <path> --to <offset>`, taking `<offset>` and `<path>` from
the success line of the call that set the mark, `review watermark advanced from X to Y for <path>`:
X, the "from" value, is where the mark stood before. `--to` only moves a mark back (exit 2 for an
offset past it).
Never mark a listed transcript reviewed without reading it, and report how many the run left
unread.
When subagents help read them, the session running the dream keeps every state call: it writes each
prose view itself, hands the reviewers only those files, and after their reports runs
`session-reviewed "<cwd>" --prose --transcript <path>` for exactly the files that were read:

```bash
dream_state.py session-review "<cwd>" --prose --transcript <path> > <backup>/reviews/<id>.txt 2>&1
```

A reviewer never runs `session-review` or `session-reviewed`: the mark belongs to the session that
ran the review, so a reviewer's call would advance the wrong record. Measured: 15 earlier
transcripts read by 5 subagents this way, every mark set from the main session.

## Backup + manifest (before any edit)

Copy every store the run may touch (the anchor's `.claude-memory/` + each in-scope level's
`CLAUDE.local.md`, + the native tier when read) to
`~/.claude/self-improve-audit/backups/<key>-<ts>/` (OUT of the trees, so a backup is never
re-discovered as live memory), and record the ORDER-INDEPENDENT manifest: the set of
(level, slug, title, pin, hook digest, body digest) tuples for the in-scope levels. The post-run
check re-derives it; only `level` may change (placement), everything else only via an explicit
merge/prune/reword decision.
`<key>-<ts>` is named by the calling skill, since `store_manifest.py backup` writes to whatever
`--out` it is given: `tree-<anchor dir name>-<YYYYMMDD-HHMM>` for a tree dream (the dream id's
time), `nap-<cwd dir name>-<timestamp>` for a nap, `crosstree-<anchor dir name>-<YYYYMMDD-HHMM>`
per tree for a crosstree dream.
Commit the store's git repo (durability) so the pre-run state is one `git diff` away.
A start-of-run state kept in the scratchpad (the store's dirty list, a status snapshot) takes a
name carrying the dream id: a generic name reused later in the run overwrites the baseline, and
telling this run's changes from a peer's then means rebuilding it from the backup.

## Dedup semantics

Fold near-duplicates into ONE sharpened entry (engine `add`, same slug); the surviving entry
cross-links related entries with `[[slug]]` (UPWARD only). Dedup compares
across the WHOLE scope of the running skill, and runs AGAIN after any placement (placement
creates new overlap).

**A DUPLICATE/MERGE finding is a CANDIDATE, not a verdict - VERIFY against ground truth before
merging.** A fan-out subagent (or a title/topic match) flags likely duplicates, but topic-match is
NOT redundancy: READ both bodies and check the refs first. These are NOT duplicates - do not merge:
a SUMMARY + DETAIL pair (one cites the other for the deep dive), two facts joined by a valid
cross-link, or a fact CITED across a subtree (its inbound-ref reach is evidence it belongs UP at the
common ancestor, not that it duplicates the citer). Only merge when both bodies teach the SAME lesson
and one adds nothing the other lacks. (Measured: a deep fan-out's 3 merge suggestions were all
complementary on inspection - evidence decides, not the agent's topic guess.)

**Grouping distinct facts is not a merge.** To shrink an always-loaded index, facts that teach
DIFFERENT lessons about one subject may be grouped into one fact. Keep each member's body verbatim
as its own section, and size each group so its hook (every member's trigger plus a one-line fix)
fits the engine's 500-character hook cap, about 3 to 4 facts; group command-shaped and task-shaped
traps apart. Drop old-slug provenance lines from the grouped body (the archive guard refuses them),
and run the trigger-coverage skeptic below on the drafted hook before the `add`. Expect about half
of the naive "one line per group" saving. Measured: six git-trap facts became two grouped facts,
385 -> 381 pointers, 1,495 bytes saved; the skeptic found 6 dropped triggers in the first draft.

**A destructive duplicate verdict needs an adversarial second pass.** Before any merge, archive or
drop resting on "this duplicates that" - step 3b's drop of a native entry judged already curated
included - run a second, independent pass whose brief is to find what would be LOST, defaulting to
loss when unsure. Tell it that different wording, a shorter rewrite and a missing anecdote are NOT
loss, and require a verbatim quote from the entry being dropped for every loss it claims. Give each
skeptic (each an `opus` subagent at effort `medium`, review dispatch, see
bitranox:process-agents-subagent-driven-development "Review dispatches") a distinct lens: a second
lesson bundled in the entry and specifics the survivor omits; a later decision that supersedes the
survivor's text and a project-specific delta; for a merge, a trigger or symptom the merged hook no
longer names, and whether it is really one fact. Settle every split YOURSELF by checking the quoted
line against both files, never by majority: a wrong "covered" retires a lesson silently, a wrong
"keep" costs one duplicate. A link or note claiming one fact absorbed the other is not evidence the
lesson survived, and low word overlap is normal for a well-curated fact, so a scanner score cannot
clear a pair either. (Measured: skeptics overturned 18 of 27 "safe to drop" verdicts, a 2-to-1
majority was wrong where the lone dissent carried a quote, and a trigger-coverage skeptic found a
dropped trigger in all 5 drafted merges.)

**Check a merged hook against each member's LIVE pointer hook.** Read every member's current hook
(`factedit.py show --slug <slug>`), never a review draft or an earlier copy, and keep every trigger
each live hook names, in other words where needed: the merged hook may run up to the engine's hard
cap rather than drop a trigger to reach the soft cap. A claim on which the members disagree (two
accounts of one behaviour) is settled with an instrument, a probe or the source, before the merged
body is written. A loss check reads each body with `factedit.py show --prose-only`: the frame
`show --body` prints first repeats the current hook, so a search of the whole output finds every
dropped clause there. (Measured: drafted from a day-old review, 7 of 26 merged hooks dropped a
trigger and 2 carried a false statement; a pass against the live hooks caught all 9.)

## The placement routing prompt (verbatim - lives only here)

> Given this fact (title + hook + body) and the scope descriptors of every level on the chain:
> choose the NARROWEST level whose PLACE-HERE covers everywhere the fact applies; never a level
> where some children would find it noise (unless it is true for ALL); a fact naming one
> project's files belongs AT that project (move DOWN); route by WHERE THE HOOK MUST FIRE, not by
> what the fact is ABOUT - a fact about tool X whose trigger fires in every CONSUMER of X belongs
> where the consumers are (the common parent), not at X's own repo, or the hook never loads where
> the symptom appears; EVIDENCE, not wording, decides reach; tie or unsure -> keep + UNSURE.
> When the tree has a topic list (`topics-show` exits 0), decide the KIND of reach first: a fact
> that holds wherever a stack or tool named on the list is used, in more than one branch, is
> placed by TOPIC - answer with topics from the list, not a level, and never invent a topic; a
> fact about a place (one project, one container, the whole tree) gets a level as above.
> Return: `LEVEL | CONFIDENCE high/low | WHY`, or `TOPICS a,b | CONFIDENCE high/low | WHY`.

Low/UNSURE never moves and is never tagged. A pinned fact always gets a LEVEL answer, never
TOPICS (it is never placed by topic). A pinned fact is placed by this SAME routing prompt, up or
down, like any other entry - `move` carries the pin through unchanged and never refuses on it.
Only a pinned fact's CONTENT is out of reach: the engine REFUSES an ordinary `add` on a pinned
slug (`PinnedEntry`); `amend-pinned` is the deliberate way through and is human-only - report a
pinned fact whose content looks wrong, never rewrite it or call `amend-pinned` on its behalf.
Tree-top promotion additionally passes the corroboration gate: a user-stated concrete rule promotes
eagerly; a model-INFERRED generalization needs >= 2 DISTINCT PROJECTS. The gate is backed by a
real dwell store (out of the dreamed store, so counting never bumps its mtime) that counts distinct
projects, not sightings - a dream re-reads UNCHANGED fact bodies on every run, so counting
sightings let one act of judgement corroborate itself.
Record each sighting with
`dream_state.py saw-promotable <slug> <ABSOLUTE path of the project the fact came from>` (the
project defaults to the cwd, which is wrong for a fan-out reading other projects' stores, and a bare
name keys a directory that may not exist - see below), ask `dream_state.py should-promote <slug>`,
adding `--source user` when the fact is a user-stated concrete rule (the default,
`--source inferred`, judges a model-inferred one), and obey the word it prints: `promote` with exit
0 or `hold` with exit 1, an answer either way. After an actual promotion run
`dream_state.py promoted <slug>` to clear every project's sighting at once. HOLD keeps the fact at
the project level until a SECOND project sights it.

**A `promote` is only as good as the keys behind it.** The dwell store
(`~/.claude/self-improve-audit/promotion-candidates.json`) maps each slug to the project KEYS that
sighted it, each `sha1(os.path.abspath(project))[:16]` - hashes, not names - and `saw-promotable`
never checks that the path exists. A bare project NAME is resolved against the cwd into
`<cwd>/<name>`, a directory that may never have existed, and it still counts as a second project.
So when recording, always pass the project's ABSOLUTE path, never a bare name and never the cwd
when the fact came from elsewhere. Before acting on a `promote` for a model-inferred fact (a
`--source user` verdict rests on no key), resolve the slug's keys: hash the candidate directories
(the tree's level dirs, and any project dir a sighting may have named) the same way and match, with
a positive control (at least one key must resolve, or the resolver is broken). Require two keys that
name real, DIFFERENT directories. A key that matches no directory is not corroboration, so treat the
verdict as `hold`: a hold costs one more dream, a wrong promote a line that loads in every session
under the tree top.

**The corroboration gate answers a PROMOTION question, never a MISPLACEMENT one.** Promotion asks
"does this project-level fact generalise?", and holding it until a second project sights it is
right. Re-homing asks something else: a fact captured by cwd ACCIDENT, already written generally,
sitting at a level whose PLACE-HERE excludes it, is not a promotion candidate - it is misfiled.
Gating that on corroboration parks a general rule where its hook can never fire, and the gate
returns `hold` correctly by its own rule, so the reading looks careful while it preserves the
defect it was asked to fix.

Decide which question you are asking from the fact's HOOK and the level's PLACE-HERE:

| hook names the project | PLACE-HERE covers it | what it is     | what to do                                                                   |
|------------------------|----------------------|----------------|------------------------------------------------------------------------------|
| yes                    | yes                  | a promotion    | honour the hold                                                              |
| no                     | no                   | a misplacement | re-home it, and record the sighting anyway; to the tree top as the mode says |

Record the sighting in the re-home case too - it costs nothing, and the fact may still be a
genuine promotion candidate later.

A misplacement re-home to the tree top is the one re-home the mode decides (see Mode). The top's
block loads in every session of the tree, and the misplacement test passes for nearly any lesson
written generally, so in propose mode the move is PROPOSED in the report with its cost (the fact
and the bytes it adds to the top block) for the user's approval and the fact stays where it is; in
auto mode the move is applied and its cost is printed in the report; a manual run under `off`
proposes it, as propose mode does. A re-home to any level below the top is applied in every mode.

**Reading a high tree-top share.** When a placement pass sends most upward moves to the tree top
and names the intermediate rungs almost never, do not read it as the router skipping rungs. Name
the rival first: only an ancestor common to EVERY branch the hook fires in can hold a fact, so the
number of rungs between a fact and the top is not the number that could hold it. In a tree whose
top-level children are non-nested siblings, a fact firing in two branches has no common ancestor
narrower than the top, and a lesson about the shell, git, the agent harness or test design fires
in all of them - there a high top share is the expected reading, and "fixing" it (forcing a
per-rung walk) aims at a mechanism that is not there. Test it before proposing any fix: adjudicate
the tree-top proposals against each fact's enumerated ancestor chain. Trust a clean "the top is
right" result only beside a LIVENESS PAIR: re-present facts already filed at an intermediate rung
in the same shape and require the adjudicator to return that rung for a clear share of them.
Without that pair, "the top every time" cannot be told apart from an instrument that cannot answer
anything else.

## Verification contract (every run ends with this)

Fail-loud engine calls throughout (strict env, require each command's success line, abort-and-show
on a miss; the command table is in `bitranox:meta-self-improve` -> references/memory-backend.md).
Post-run: re-derive the manifest and diff against the pre-run one. The store is shared by every
session on the host, so a fact can appear or change mid-run: a diff row that matches no decision
this run took is a PEER session's work, not your subagents'. Confirm with `ListAgents`, leave those
rows alone, and at commit time stage path-scoped (never a bare `git add -A`, which sweeps the peer's
in-flight files into your commit) and `git restore --staged` anything a live peer is still writing.
Compare what is staged with the run's own path list as `git diff --cached --name-only
--no-renames`: an archive or rename stages `facts/<old>.md` deleted and `.archive/<old>.md` added,
and with git's default rename detection `--name-only` prints only the new path, so the deleted one
is missing from the list and a set-equality check fails on a fully staged commit.
At nap commit, a fold target whose pre-nap backup already differs from `git show HEAD:facts/<slug>.md`
was dirtied by a peer before you touched it - leave it out of your commit.
An applier subagent can keep writing after it reports, and its last handoff can arrive after
your store commit. Before calling the store committed, run `git status --porcelain` on
`facts/<slug>.md` for every slug named in any handoff received since that commit, and commit
what changed in a follow-up commit (measured: three late edits landed after a crosstree dream's
store commit and needed a second one). A brief for a subagent that edits fact bodies says a
`[[link]]` it adds may point only at a fact on the edited fact's own ancestor chain (a link to a
sibling subtree or a level below resolves for no reader of that fact), and the main session runs
`reconcile_memory_index.py --check-tree` after it reports, which names such a sideways ref.
A fold brief also diffs every verbatim user quote in a
folded body against its source line: the quote is kept byte for byte, typos included
(`bitranox:meta-dream-nap`, step 1 rule (d)).
`reconcile_memory_index.py --check <chain narrow->broad>` must end `TOTAL problems: 0`. For a
TREE-WIDE run (meta-dream-tree and the crosstree variants) ALSO run
`reconcile_memory_index.py --check-tree <anchor>` and require `TOTAL tree problems: 0` - the
chain-only `--check` structurally cannot see a slug DUPLICATED across sibling chains (slugs are
tree-unique), which `heal` also misses.

In a tree with a topic list, run `render-topics` before these checks (tree scope for a tree-wide
run, chain scope for a nap): `--check-tree` reports a line that is missing, differs from its
body or stands outside its fact's placement as `render drift`, and `--check` reports a
`repeated line` that a level above already holds.

**A `decoy anchor` line is data loss in progress, not clutter: drain it, then move it out.** It names
a `.claude-memory` left BELOW the tree top. The engine ignores it (the anchor is the topmost dir
holding a `CLAUDE.md` and a store), but the walk-up retrieval recipe stops at the NEAREST store, so
it serves a stale body or an empty stub while the real body at the top goes unread, and a body
that exists only there leaves its pointer resolving to nothing. In this order: (1) for each body
only the decoy holds, re-add it through engine `add` at the level that owns its pointer (one no
pointer names goes where the placement routing prompt sends it); (2) for each that also exists at
the anchor, compare the prose - a size delta of a few dozen bytes is usually CRLF, not loss, a stub
is never the one to keep, and a real difference is decided before anything is removed; (3) only
then move the directory OUT of the tree, into the backup root
(`~/.claude/self-improve-audit/backups/<key>-<ts>/`), which keeps it recoverable; never delete
it. Removal is not durable - a
removed decoy has been seen to come back with new files - so after any dream or store migration
re-run `--check-tree` and also assert the invariant directly:
`find <anchor> -type d -name .claude-memory -not -path '*/.claude-memory*/*'` must print exactly
one path, the anchor's own store (the `-not -path` drops stores nested in a backup copy, which
`--check-tree` skips too). The dream is not finished while a second path prints.

Report counts (merges, placements with direction, prunes, pinned untouched, facts and levels
tagged, the lines `render-topics` added and removed per level as it printed them, and every
proposed change to the tree top's topics), then the
`pointer blocks` lines `store_manifest.py verify` prints, as printed: one per level whose block
changed, top first, with bytes and pointers before and after and how many slugs arrived and left.
Name every slug that arrived at the tree top (verify's `--json` lists them in `data.levels[]`).
Every misplacement re-home to the tree top is listed beside them with its cost: as a proposal
awaiting the user's approval in propose mode and under `off`, as applied in auto mode. A tagged
fact whose line would land at the tree top is listed the same way, with the topics no level has. A
corroborated promotion to the top is listed as applied, with its cost, in every mode; a candidate
the gate holds stays where it is and is listed as held, by slug, with no cost. A promotion to a
common ancestor below the top (a duplicate merged at its levels' common parent, a crosstree lift to
the lowest common ancestor) is listed as applied too, by slug, with the level it landed at and its
cost there: the UTF-8 length of its pointer line plus the newline, the bytes it adds to a block
every session under that level loads. When the run covered what the
nudge asked for, run `dream_state.py done --kind nap` (a nap) or
`dream_state.py done --kind tree --dream <dream id>` (meta-dream-tree, whose `done` refuses until
each of its Jev shadow sites logged rows for that id or was skipped with a reason); a bare `done` is
refused. A run that has Jev shadow sites (meta-dream-tree and the crosstree variants; a nap has
none) also reports one `jev shadow:` line, one entry per site in one of the four forms defined once
in `bitranox:meta-self-improve` -> references/jev-shadow.md, "The report line".

## Tier note (inline deep judgments)

Placement/promotion judgment runs INLINE on the session model (it needs the whole loaded scope).
Below opus-class -> offer switch-model-or-continue per "The session model is fixed" in
`bitranox:process-agents-subagent-driven-development` (a /model switch keeps the conversation;
opus is the universally-available deep tier, fable sits above it but needs paid API credits, and
a fable session may equally switch DOWN afterward to save cost). Auto mode: continue + log.

## Toolbox pass (consolidate + contribute the local tools)

The per-turn loop (`bitranox:meta-self-improve` step 6) CREATES and ENHANCES the agent's local tools;
the dream is where they get CONSOLIDATED and CONTRIBUTED - the tool analogue of what a dream already
does for memory (dedup/merge, and skill-fit contribution). Each dream mode states its delta; the
mechanics live here once.

The toolbox is MACHINE-GLOBAL, not per-tree: a personal skill at `~/.claude/skills/toolbox/`. List
the live inventory with `uv run ~/.claude/skills/toolbox/tools/toolbox.py list` (name + one-line
purpose) - the same set regardless of which tree the dream runs in. If that path does not exist,
there is no toolbox yet: skip this pass.

**This pass is SPLIT, and its two halves run at OPPOSITE ENDS of the run. The inventory READ comes
FIRST, before dedup, placement and prune; only the CONSOLIDATE/CONTRIBUTE judgement below is
end-of-run work.** Those three passes are precisely the ones whose scans a shipped tool usually
already implements, so scheduling the whole pass late means hand-rolling in one step the tool the
next step would have named. Measured twice on one machine: 2026-08-21 (tree dream) and 2026-09-02
(nap), a status-claim scan was hand-rolled during the prune pass while `statusrot` already answered
that exact question. The second time cost more than roughness - the hand-rolled version had no
access to the tool's PERSISTENT BASELINE of which claims were already cleared against their owners,
so it reported 10 uncategorised hits, all dismissed, against the tool's 19 categorised candidates of
which 9 were unexamined since that baseline. A hand-rolled scan's clean result reads as reassurance
whether or not it could ever have found anything. So run the `list` at the START and keep the names
in view; each skill schedules it as an early numbered step for this reason.

**PROPOSE-ONLY.** The dream DETECTS and PROPOSES; it never edits tool code. A merge/enhance/removal is
a TDD code change and runs through `meta-self-improve`'s propose-first build (which owns the RED-test
+ fix + the tool's local git repo). The dream's job is to surface the candidate, honoring the mode
knob (propose: list; auto: queue via `contrib_queue`; off: skip).

- **CONSOLIDATE** (the `tree` delta): from the inventory, flag NEAR-DUPLICATE tools (two tools with
  overlapping purpose) -> propose merging into one parameterized tool; flag a STALE/superseded tool
  (its docstring/paths name something deleted, or a newer tool covers it) -> propose flagging. NO
  usage-based pruning - the "Removal" policy in dream-passes.md applies to tools too (use cannot be
  measured, so a quiet tool is not an unused one); remove only on proven redundancy, never
  because a tool looks unused.
- **CONTRIBUTE** (the `crosstree`/`-deep` delta): judge which LOCAL tools are broadly useful to OTHER
  users -> propose contributing upstream via `contrib_queue` + the upstream loop (references/
  upstream-propagation.md), landing in a shared `meta-toolbox` skill or a relevant existing skill -
  the tool analogue of the skill-fit step. ALSO surface a chore that recurred across MANY sessions
  (visible to the cross-session view, missed by a single turn) -> propose a NEW tool. Default stays
  LOCAL; contribution is never automatic.
- **`nap` delta**: run the inventory READ like everyone else - it is one command and the nap's own
  dedup/placement/prune passes are what it protects - then DEFER only the CONSOLIDATE/CONTRIBUTE
  judgement to the tree/crosstree dream (add "toolbox consolidation" to nap's reported deferred
  list); that half is machine-global work, outside nap's chain-only, minutes budget. "Defer the
  toolbox pass" has never meant "skip the inventory": a nap that reads it late hand-rolls exactly
  like a dream that does.
