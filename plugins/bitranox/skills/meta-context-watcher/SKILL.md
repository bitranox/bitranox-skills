---
name: meta-context-watcher
description: Use when a session's context is large enough that quality is degrading or compaction is close, when the context watcher asks for a checkpoint before auto-compaction or a compaction hands a saved checkpoint back, or on "write a handover", "hand this over", "context is getting full", or "let's start a fresh session". Also use when a session picks up from an existing handover.md, handover-<name>.md or OPEN-WORK.md, or is asked what to do next - "read the handover", "what next", "what's next for <project>", "what is still open", "list the open points" - when unfinished work or an unmet user request must outlive the session and belongs in the standing backlog, when open items keep sinking under whatever was worked on last, or on "add this to the backlog", "clean up the backlog"
---

# Save the task state before the context wall

A long session gets worse before it gets full. Accuracy falls from roughly 300-400k tokens on a 1M
window and from about 50k on a 200k one, while Claude Code does not auto-compact until its
auto-compact window (`CLAUDE_CODE_AUTO_COMPACT_WINDOW`) is nearly reached - and a compaction keeps
a summary while the working detail goes.

The accuracy figures are Chroma's 2025 context-rot study, read second-hand from a summary rather
than from the paper; where the harness compacts is product behaviour that can move in any release.
Treat both as the order of magnitude that justifies acting early, never as thresholds to tune
against.

## Checkpoint or handover

When context reaches the limit, the context watcher asks for a CHECKPOINT before the harness
compacts: steps 1-6 of the procedure below, then back to the task you were on (step 7c). The
compaction follows on its own, and the checkpoint is handed back to you right after it. Nothing
ends: no `/clear`, no stop. No setting changes this.

A handover the USER asks for ("write a handover", "let's start a fresh session") runs steps 1-8:
write the handover, stop, and send the user to `/clear`. "Watcher checkpoint" below means only the
file written because the context watcher asked for one; a handover the user asked for is never
one, so the checkpoint exceptions (no `OPEN-WORK.md` commit, next action = the task in flight) do
not apply to it.

**Each session writes its own file, `handover-<session name>.md`, for both kinds.** Several
sessions work in one directory, and under one shared name each would overwrite the others' state.
The watcher's save request names your file. When no request named it, print the name:

```bash
bash <plugin>/hooks/run-python.sh <plugin>/hooks/session_handover.py
```

`<plugin>` is two levels above this skill's base directory. The command prints the bare file name,
such as `handover-alpha.md`, or one made from the session id when the session has no name of its
own. When it fails, choose a `handover-<name>.md` that does not exist yet. Below, `<name>` stands
for that part of your file's name. Never write `handover.md`, and never write another session's
`handover*.md`: the one change you make to a file you did not write is the STALE line on the
handover you take over (see "When you are the one READING a handover").

**A per-session handover is never committed, in any repo**, not even where an old `handover.md` is
tracked: neither `handover-<name>.md` nor its `.prev.md` copy. Step 3 adds the ignore line that
keeps `git add -A` from taking them. What must be in git goes into `OPEN-WORK.md`.

## The one rule

**Write only what the next session cannot re-derive.**

It inherits the repository, the git history, the CLAUDE.md cascade and the memory store. Only one
thing dies with this session: what you were part-way through, and why you chose it.

## Two files, because they have opposite lifetimes

`handover-<name>.md` describes ONE MOMENT and is replaced wholesale every time. `OPEN-WORK.md` is
the STANDING BACKLOG and is only ever edited line by line.

Keeping both in one file is what made the backlog rot. A handover is rewritten from what the
writing session has in mind, so every item is re-encoded from memory once per session, and it is
re-encoded in proportion to how recently it was TOUCHED. The item nobody worked loses one
attribute per rewrite: first its method, then its count, then its own heading, until it is a
clause in a sentence. Measured over one day in this repo, five tracked items - an 88-target audit
the user had asked for, a reviewer pass, 206 unframed bodies, 57 flagged candidates, 5 queued
contributions - went from named bullets with counts to absent, with no line saying any of them had
been closed.

The same erosion hits any record rewritten wholesale each cycle (a status summary, a rolling
report), and it is invisible from inside the rewrite: everything the writer remembers IS in the
new copy, and nobody diffs a rewritten record against its predecessor looking for absences. So a
list that must survive lives in a file edited line by line, and the rewritten record points at it
instead of restating it.

| Goes in `handover-<name>.md`                 | Goes in `OPEN-WORK.md`                          |
|----------------------------------------------|-------------------------------------------------|
| what is part-done RIGHT NOW, and its state   | anything not finished that outlives the session |
| what is uncommitted                          | anything the user asked for and has not got     |
| decisions this session took, with the reason | work that is blocked, and on whom               |
| the one next action                          | the ranked list that next action is drawn from  |

`OPEN-WORK.md` sits at the repo root, tracked, one item per line:

```
- [ ] (YYYY-MM-DD) [rank] ORIGIN: what it is | size: how much is left | open: why | next: the action
```

A check that cannot be done before a known time ends its line with one more field, `| due: <time>`:
see "Put that instant in `due:` as well" below.

**Read and edit it through the backlog tools when the session has them.** The plugin registers
`mcp__bitranox__backlog_list` (`state`: `open`, `closed` or `all`, default open),
`mcp__bitranox__backlog_add` (required `rank`, `origin` = `USER` or `FOUND`, `what`, `size`,
`open`, `next`; optional `raised`, which you omit unless you know the first-raised date - the tool
then writes today's with `?` - and optional `due`, for a time-gated check) and
`mcp__bitranox__backlog_close` (`rank`, `reason`). They act on
the `OPEN-WORK.md` at the git top level of the session's cwd and write the line format above; they
refuse a rank any line already holds or cites as `[N]`, and `backlog_add` refuses a `FOUND:` item
ranked above an open `USER:` item, but the rank itself is still YOURS to choose by the rules
below. A checkbox line with no `[rank]` (an older format) is not an item: `backlog_list` returns
it under `unranked` with a `note`, so read those before concluding the backlog is empty.
`backlog_list` returns each item with its wrapped lines joined to it, fields written on those lines
included. The tool ends an item at the first blank line, heading, fence, next checkbox line, or
list marker no deeper than the item's own indent, so a field its author wrote further down (an
indented `| next:` after a blank line, say) comes back empty: a field missing from the tool's
output is no evidence the item lacks it, so read the item in the file before saying a field is
missing. The tools can sit in the deferred-tool list: load the schema first with ToolSearch
(`select:mcp__bitranox__backlog_add`). They act on the repo of the session's cwd unless `repo`
names another: when the work lands in a repo other than the cwd's, pass `repo` on every call, or
the item goes into the cwd's backlog. A session without them (the plugin's mod needs
Claude Code 2.1.259 or newer) edits the file by hand under the same rules.
`backlog_add` refuses with "a new file here would split the backlog" when the cwd's repository
has no `OPEN-WORK.md` but a directory above it has one. That ancestor file sits in whatever
repository encloses yours, so decide by ownership, not by the refusal: when the cwd is a project
of its own (a separate repository nested in an umbrella checkout, with work the umbrella does not
track), pass `create_new: true`; when it is part of the project that owns the ancestor file, add
the item to that file instead.
Neither route commits. In a checkout other sessions share, the file can hold a peer's uncommitted
lines beside yours, and a pathspec commit takes the whole working-tree file under your message.
Run `git diff OPEN-WORK.md` first; when it shows a line that is not yours, stage only your own:
`git hash-object -w` a scratch copy of HEAD's text plus your lines, `git update-index --cacheinfo`
it, and commit with no pathspec (the recipe is in `bitranox:compuse-git`).

**In a linked worktree, the file written is the worktree's own copy.** A session working in
`.claude/worktrees/<name>` adds and closes lines in that worktree's `OPEN-WORK.md`, and the main
checkout's copy, which is where a user who asks to see the backlog looks, does not have them until
the commit reaches it. `backlog_add` and `backlog_close` return the file they wrote in `path`, and
in a linked worktree a `note` naming the main checkout's copy. Before reporting an item as added
or closed, bring the commit to the main checkout (a fast-forward there, when its tree is clean
and yours to touch), or tell the user which file holds it - the only option for a backlog that
is not tracked, since no commit carries it.

**Read the returned `path` before anything else.** Without `repo`, the tools act on the session's
cwd at the moment of the call, and that is not always the tree you are editing: the harness can
reset it to the launch directory, so a worktree session's close can land in the main checkout's
file, beside a peer's uncommitted lines. When `path` is not the copy you meant, put the line back
in that file from the text the tool returned, at its old place and leaving every other line alone,
then make the change in the right copy by hand.

The date is when it was FIRST raised and never changes. `ORIGIN` is `USER:` (their own words where
they gave any) or `FOUND:`. `size` is how much is left; it is the field that disappears first when
a list is retyped, and it breaks ties within an origin, so it is not optional. It is NOT the first
ranking key - see below, where reading it as one is a named failure. A SOLVED item's line is
DELETED, in the commit that records the solving work, and the reason goes in that commit message,
where git history keeps the old line (the `backlog_close` tool deletes it the same way and returns
the line and reason for that message; it neither commits, nor checks whether the file is
tracked, nor reads the file's header). So read the header before you close: when it names a step
that comes first (append the line to an archive file, say), do that step with the line, then
close; the next paragraph overrides only a header that keeps closed lines in place. When you
close several items in one pass, tag each reason `measured:` or `argued:`, because afterwards a
closure settled by evidence and one settled by reasoning look identical, and only the second is
open to reopening. A SessionStart hook prints the top ranks with their age.

That closing rule holds in every backlog, including one whose own header says closed lines stay
as `- [x]` plus `| closed: <reason>`: rewrite that header rule to the delete rule in the same
change, and delete the `- [x]` lines it kept, their reasons going into that change's commit
message. A closed line left in place is noise every session reads, and a header that keeps them
makes the next closure keep one too. Before deleting a line, ask git whether the file is tracked
(`git ls-files --error-unmatch OPEN-WORK.md` exits 0 when it is): in an untracked or gitignored
backlog a deleted line is gone for good, with nothing to diff it back from, so first put any
lasting reason somewhere durable - a CHANGELOG entry, a tracked decision log, a commit message
of the change itself - and name what you deleted in your reply.

**When a multi-step project or plan finishes** (its last phase merged or released), sweep EVERY
backlog it touched for lines gated on it ("PLANNED via <project>", "next: once <project> phase
N", "after <release>") in the same pass. Close each one the project already did, with a
`measured:` reason naming what you checked, and rewrite the `open:` field of each one it
unblocked to lead with "workable now". Left for the next "what next", such a line still reads as
blocked or planned after its work shipped (measured: two lines in two repos still waited on a
project whose five phases had all been released).

**A line can hold more than one item, so read all of it before you close any of it.** Lines
accrete follow-ups: an appended `also:` clause, a dated `| also (<date>) ...` segment, review
triage notes, numbered parts. Before deleting a line (with `backlog_close` or by hand), read its
FULL text and re-home every follow-up the closing work did not address as its own line, with the
line's original first-raised date: deleting a line as one item silently closes the rest. The
reverse holds when you close only PART of a multi-part item: re-test the premise of each part you
keep open (grep the code, the docs, the deployed config it names), because the fix just made can
dissolve a remaining part, and a part kept open on a dead premise is relayed as a live blocker.
Re-test the premise of every follow-up you re-home as its own line, too, before writing it; for
an upstream-PR candidate, search the upstream's merged PRs and default branch for the symbol
first (measured: a re-homed "upstream has no such guard, PR candidate" line was false on
arrival, the upstream had merged it five days earlier).

**Select a line by the rank in its own prefix, never by a bare `[N]` anywhere in the line.** Items
cite each other by rank in their text ("same blocker as [60]"), so a script that deletes or
rewrites every line containing ` [60] ` hits the citing lines too. `backlog_close` matches the
rank only in an open line's `- [ ] (date) [N]` prefix, outside code fences, and refuses a rank
two open lines share. A script of your own anchors its match on that prefix with an extended
regex (`grep -E`, `sed -E`, Python `re`; plain `sed` reads `\(` as a group and deletes nothing):
`^- \[[ xX]\] \([^)]*\) \[60\] `, where `[ xX]` also reaches a closed line in a file that keeps
them. The script counts its hits and writes nothing unless there is exactly one; on zero or
several, read the lines it hit and fix the rank or the pattern first. Measured: a delete
matching ` [60] ` removed two items whose text cited `[60]`, in an untracked backlog where nothing
could diff them back.

**An item belongs in the `OPEN-WORK.md` of the repo whose code needs the change, not the repo you
found it from.** A bug found in a sibling repo, a template, or a project that depends on this
one goes into THAT repo's backlog, its line carried over unchanged with its first-raised date -
create the file there if it has none, tracked or excluded the way that repo keeps its own working
files - and this file's line is deleted, the commit message naming where it moved.
Where a line sits reads as who owns the work: the next session picks the top item of its own
backlog and starts editing another repo's code from here, so a general-purpose library ends up
doing an application's work.

**Before retiring, migrating or summarising a backlog, read its CLOSED items too** - folding an old
`TODO.md` into `OPEN-WORK.md` and answering "what is still open" both count. Scan the FULL BODY of
every item under a Completed/Done/Closed heading, and of every `- [x]` line, for open markers
(case-insensitive):
`NOT built`, `still open`, `stays open`, `REMAINING`, `Wanted:`, `left open`, `Follow-up filed`,
`not yet`. A dated Completed heading describes the parent work, not every follow-up filed beside
it, and the marker usually sits past the first line, so a heading-only or first-line scan misses it
(measured: three never-shipped items among 214 Completed ones). Adjudicate each hit against its
sentence - most are history - check each real one against the code, and carry it over with its
first-raised date before the source file goes: once it is deleted, nothing points at the item.

**Rank in TENS** - 10, 20, 30. An insertion is then a new number instead of a renumbering of
every line below it, which keeps a reorder out of the diff of an unrelated change.

**A rank is also an identifier.** Commits, plan docs, code comments and branch names cite it,
so a re-sort or renumber keeps each item's old rank on its line as a `| was: [N] |` field, and
no new rank reuses a number anything still cites (measured: one re-sort found 35 items cited
outside the backlog, in plan docs, a test file and a branch name).
When you move an item to a new rank, grep the whole file for its OLD rank, a bare `[N]` in other
items' text and any range such as `[2100]-[2260]` spanning it, and repoint each in the same
commit (measured: moving 18 items left five lines citing the old ranks).

**A free rank is free over EVERY line of the file, closed `[x]` lines included.** In a file that
keeps closed lines, a closed item keeps its number and the SessionStart listing shows open items
only, so a number a closed line holds looks free; take it and "rank 40" names two items in every
handover and commit after. A deleted line holds no number, but prefer a fresh number to one just
freed: old handovers and commit messages still name the deleted item by its rank. Read the
whole file before picking, and by hand grep it for the number you chose (`grep -n '\[170\]'
OPEN-WORK.md`): a number another line's text cites ("see [170]") is not free either, because
that citation would then point at your new item.
Grep the history too, `git log --all --oneline --grep '\[170\]'`: a rank a closed item held is
still cited by its commits, and reusing it makes that grep name two items (measured: two new
items took ranks a release commit had just closed). `backlog_add` refuses a rank any commit
message in the repo's history cites as `[N]`; a hand edit needs the grep.
Citing a planned rank in another line's text before the item exists makes that rank taken, so
the add is then refused. Until the add succeeds, refer to the new item by position ("the next
FOUND item below"), and quote its rank only after the add returns it.
The SessionStart block names any rank an open item shares with another line - give the open item
a free number before citing it.

Keep `OPEN-WORK.md` one ranked list, with any notes after it: topical `##` headings collect
every item added after them, since `backlog_add` places an item after the one ranked just below
it and a hand edit appends. Add a hand-written item at its rank position (measured: about 24
unrelated items sat under a "VMware compatibility" heading until a sort found them).

**How rank is decided, in this order:**

1. A `USER:` item outranks every `FOUND:` item. Someone is waiting on the first kind and nobody is
   waiting on the second, and no count changes that. Size is a tiebreak, never the first key: read
   the other way round, a big internal sweep displaces the thing the user actually asked for, which
   is the failure in a new costume.
2. A `USER:` item the USER has deferred sits below the live `USER:` items and still above every
   `FOUND:` one. They asked for it and put it off; they did not stop wanting it. Record who
   deferred it, when, and the user's own reason in the `open:` field - quoted, or the words
   `reason not given`. A deferral with no owner reads as your judgement a week later, and one with
   only your rationale beside it cannot answer the user when they ask why they deferred it.
   A deferred item is never the next action and never a question for the user: the next action
   is the highest-ranked item that is neither deferred nor blocked, and the item waits until the
   user raises it again (measured: a handover's next action asked the user about four items each
   recorded as deferred until the user raises them).
3. Among items of the same origin, the bigger `size` goes first. A big item is the one that never
   fits into a spare moment, so it is the one that starves. An item whose size is unknown sorts
   after the sized ones of its origin, and sizing it is then its own next action.
4. Blocked keeps its rank. Being blocked on the user is a reason to go and ask, not a demotion.
   While a blocked item waits for its answer, work the highest-ranked item that is not blocked.
   Blocked is a value for `open:`, never a third `ORIGIN` - there are two origins and inventing a
   third puts the item in a category nothing sorts. When you park several items behind ONE
   resource (a test window, a node, a device due back), check once that the resource is durable
   and write in each `open:` field what it was checked against: a resource that is transient or
   already gone stalls every dependent with nothing showing it.

**Never infer a date you do not have.** When the source does not say when an item was first
raised, write TODAY's date with a question mark - `(2026-08-31?)` - or the bare word
`(unknown)`, and say `first seen here` in the `open:` field. Both parse, and an undated item
sorts last within its rank because it makes no age claim. An estimated date is worse than an
admitted unknown: age is the entire signal
that makes a long-carried item conspicuous, and a plausible guess silently resets it. The same
goes for `size`: `size: unknown` is a usable line, an invented count is not.

**Write the `open:` field for a reader who cannot ask you when or what you meant.**

- **When an item's state changes, rewrite `open:` to lead with the new state.** Now waiting on an
  external party, nothing owed by us, blocked on a new thing: that goes first in `open:`, not in a
  dated segment appended to the end of the entry. The listing and a top-of-entry read show only
  the opening, so an old `open:` keeps the item looking workable after it stopped being so.
- **A time-gated condition (a cooldown, an expiry, a release window) states an absolute instant.**
  Write the UTC instant it clears and when you wrote the line - `open: cooldown ends 2026-08-31
  22:15 UTC (written 2026-08-30 18:00 UTC)` - never `passed by now` or `in two days`: the reader
  cannot tell when your "now" was, and acting on a condition that has not cleared yet can undo the
  very change it gates.
- **Put that instant in `due:` as well, or nothing brings the item back.** Pass the value as `due`
  to `backlog_add`, or end a hand-written line with it: `| due: 2026-08-31T22:15Z`, or
  `| due: 2026-08-31` when only the day is known (due from the start of that day, local time; for
  "after that day" write the next day). Seconds are optional; the tool refuses any other form, and
  one written by hand is announced as unreadable. Once the time has passed, session start and
  `backlog_list` print `[N] check due since <time>` above the ranked items; an instant written only
  in `open:` or `next:` is never announced. Until then the item counts as blocked; from then on it
  is workable at its rank. When the check must be repeated later, move `due:` to the new time by
  hand and rewrite `open:` and `next:`. A wait with no known end (an answer from somebody) gets no
  `due:`.
- **Cite a commit by its subject, or by a sha from the PUSHED history.** A local sha goes stale
  when its commit is rebuilt (rebase, amend, reset and recommit) before the push. After the push,
  rewrite any local sha a line cites from `git log origin/<default>`, or cite the subject instead.

## What belongs in it

- **In flight** - what is part-done, how far it got, and what state it is in right now. A
  background subagent still running is in flight too: `/clear` resets the conversation, not the
  session process, so it keeps working, can commit and push, and reports into the NEXT
  conversation. Name it, its branch, and what to do with its report. A `run_in_background` shell
  (a deadline timer, a CI wait, a long gate) survives the same way and notifies into the next
  conversation when it ends: name it too, and say whether it is still needed.
- **Committed, or not** - uncommitted work can vanish; the reader cannot guess which they got.
- **Decided, and why** - choices a reader would otherwise reopen, with the reason that settled them.
- **Decided against, and why** - so it is not mistaken for an oversight and redone.
- **Still open, untouched** - ONE LINE each, pointing at `OPEN-WORK.md` for the detail. Never a
  summary of the backlog: a summary is the re-encoding, and re-encoding is what loses it. These two
  were one heading once, and merging them is what let an undecided item sit under a heading that
  reads as decided.
- **Lessons for the next nap** - ONE LINE each, trigger-first ("When <situation>, <directive>"),
  under a heading of exactly that name. The nap captures them; this session does not.
- **The exact next action** - the command or edit to start with, not a direction of travel. **It
  must be the top-ranked open item in `OPEN-WORK.md`, or the file must say plainly why a
  lower-ranked one goes first.** Recency is not a reason. "It is what I was working on", "it is
  nearly done", "the user mentioned it most recently" and "it is small" are the four that get
  written, and none of them outranks a bigger item the user is still waiting on. A watcher
  checkpoint is the one exception: its next action is the next step of the task in flight,
  because the same session goes straight back to that task; the ranking decides what follows it.
- **Files that matter** - repo-relative PATHS, not bare filenames; inferring them is the work
  this file exists to save.
- **How to verify** - the commands that prove the work still stands. Never write HEAD's sha, "tree
  is clean" or "CI is green on HEAD" as a result: the next commit moves HEAD, the one carrying
  `OPEN-WORK.md` included, so the line is stale at once. State the property plus the command that
  checks it (for CI: `ci_wait.py --ref HEAD` from `bitranox:compuse-toolbox`), or quote a result for an earlier, final sha and
  say which commit it belongs to.
  A local gate result describes the tree at the instant it ran, and any later write voids it -
  including a gitignored file such as the `handover-<name>.prev.md` from step 3, which `git status`
  never shows and a CI clone never has, so a test that enumerates files on disk goes red on the next
  local run while CI stays green. A gate run before the wrap-up writes and then reported as "the
  gate passed" is exactly that stale line. Write the gate COMMAND here, not its verdict. To quote a
  result at all, run the gate after steps 2 and 3 have written their files and before step 4, and
  say the handover itself was written after that run.

## What does NOT belong

| Excuse for including it | Why it is wrong |
|---|---|
| "The conventions are important" | CLAUDE.md loads automatically. Restating it wastes the handover. |
| "Recent commits give context" | `git log` re-derives that in one command. Say what is UNCOMMITTED. |
| "Explain how this file was produced" | Provenance is narrative. The reader needs state, not a session story. |
| "Capture the lessons into memory first" | A lesson is ONE LINE under `## Lessons for the next nap`, and the nap captures it. An engine call at the end of a full session is where the tool gets fixed instead of the work: measured over three weeks of transcripts, that capture was the bridge from every handover into an engine fix and a plugin release shipped from whatever project the session was in. |
| "Summarise everything, to be safe" | A handover nobody finishes reading is a handover that failed. |

## Procedure

Steps 1-6 write the file and run for both. Then a watcher checkpoint takes step 7c and nothing
after it; a handover the user asked for takes steps 7 and 8 instead.

1. **Record the lessons, do not capture them.** Each durable thing this session learned goes into
   the handover as ONE line under `## Lessons for the next nap`, worded trigger-first, with no slug
   and no engine call. Do NOT invoke `bitranox:meta-self-improve` here, do not run
   `memory_engine.py` and do not call `mcp__bitranox__memory_add` (the same engine): the file
   sits in the repo, committed or not, so the line has reached the store's front door, and
   `bitranox:meta-dream-nap` / `bitranox:meta-dream-tree` walk it in from there. A lesson about
   the TOOLING (a hook, a skill, the engine) is the same one line, prefixed `tooling:`, and it is
   NOT a reason to open the tool now.
2. **RECONCILE the outgoing handover into `OPEN-WORK.md` BEFORE you overwrite it.** The outgoing
   handover is your own earlier `handover-<name>.md`, and the handover you took over when this
   session began, whatever its name. Read them and take every item that is not finished. With
   neither, go on with what the user asked for, below. Each item either
   already has a line in `OPEN-WORK.md`, or you add it now with its first-raised date, its size
   and its next action - in the `OPEN-WORK.md` of the repo that owns the fix, which is not
   always this one (see "Two files"); an item you believe is finished has its line deleted, with
   the reason in the commit message (or, for an untracked backlog, somewhere durable, as above),
   not in your head. What you do not carry across goes SILENTLY, because a missing
   item looks exactly like an item that was closed - and nobody diffs a handover against its predecessor
   looking for absences. Being able to recover the old text from git is not the same as noticing
   there was something to recover. Do this reconcile FIRST, while the outgoing file is still in
   front of you: afterwards you are auditing from memory, which is the failure itself.

   Add the same way anything the USER asked for in this session and did not get, in their own
   words. A request that lives only in the sentence they typed is one re-ask away from being lost,
   and they will not know to re-ask.

   Decisions and trap notes get the same audit ("do not change X, it looks wrong but is right"):
   grep the code, the tests and `OPEN-WORK.md` for each one, and re-home any that has no other home
   into the code it protects, as a comment or docstring saying WHY, before the overwrite. A trap
   note exists because the code looks wrong, so nothing else records it.

3. **Copy your outgoing `handover-<name>.md` to `handover-<name>.prev.md` first.** With no file of
   that name yet, there is nothing to copy. Git never holds the file, so this copy is the only
   earlier version there is. An overwrite is a one-way step: a rewrite that truncates the old
   lessons mid-sentence leaves nothing showing it unless an earlier text survives to diff against.
   After writing, diff the new file against that earlier text and account for every item that
   vanished. Copy only before a WHOLESALE rewrite, never before an in-place edit such as the STALE
   line: the `.prev` copy is the one step of history, and an unneeded copy replaces the last
   rewrite's backup with a near-identical file. Before replacing an existing `.prev` file, check
   what it holds and diff it first if it backs a rewrite nobody has checked yet. Also grep the
   OUTGOING file for lines that point INTO its `.prev` file ("see handover-alpha.prev.md",
   "carried, not re-typed here"): the copy overwrites the text they point at, so carry the content
   they point at into the new handover (or into `OPEN-WORK.md`, per step 2) before you copy.

   Then keep both files out of commits, in every repo, before you write the handover. At the repo
   root, `git check-ignore -q handover-<name>.md` exits 0 when it is ignored. On exit 1 add the line
   that covers both, to git's own exclude file and never to `.gitignore`, which is the repo's:

   ```bash
   echo 'handover-*.md' >> "$(git rev-parse --git-path info/exclude)"
   ```

   Where a permission mode refuses the write inside `.git`, tell the user that line. An ignore line
   that reads `handover.md` does not match `handover-<name>.md`. Leave a tracked `handover.md`
   tracked.
4. **Write `handover-<name>.md` at the repo root, replacing your own earlier one.** The repo root is
   the WORK repo's, the one the in-flight edits and commits land in, for the handover and the
   `OPEN-WORK.md` lines alike, even when that is not the cwd's repo. The compaction resume still
   finds the file there, since it is written with the Write tool. If the handover will quote a gate
   result, run that gate now, after steps 2 and 3 have written their files (see "How to verify"),
   and say the handover was written after it. Replace your earlier file wholesale, never append to
   it: there is one file per session, and it describes one moment; one with two moments in it leaves
   the reader deciding which half is true. Never stage it.
   `OPEN-WORK.md` is committed where the repo tracks it; for a watcher checkpoint do not commit just
   for that: its edit rides along with the next commit the work makes. Until then git has no copy
   of that edit, and it never has one of the handover: before a step that resets, overwrites or
   removes either file (a release step's `git restore`, a checkout, a stash, `git clean -x`,
   removing the worktree), copy it to the scratchpad and put it back right after that step, whether it
   succeeded or not. The scratchpad does not survive a host reboot, so it never holds the only copy:
   put what runs, what is decided and the exact next action in the work's own `OPEN-WORK.md` line as
   well. Before `OPEN-WORK.md` is committed, check that it carries no secret, internal hostname or
   private address, because a tracked file in a public repo publishes all three permanently.
   Check the names of private repos, projects and orgs as well: the lines about cross-repo work name
   them by default, and a push of a public repo publishes them (measured: a watcher checkpoint in a
   public worktree named two private repos and their GitHub org).
   **An old `handover.md` or another session's `handover-*.md` stays as it is**, apart from the
   STALE line on the one you took over. Read it when it helps; do not overwrite, rename or delete
   it, whether or not its session is still working. The
   compaction resume hands back a checkpoint this session wrote with Write or Edit under its own
   name, or as `handover.md`, or `handover-<topic>.md` when it carries the
   `## Lessons for the next nap` heading; one written only through Bash it lists, never as this
   session's. A later Bash call of yours that changes that same file keeps it yours. Wherever the
   checkpoint lives, stamp it from `date` and correct a wrong stamp with the Edit tool, not `sed`.
   **In plan mode the plan file is the one file you may write.** Add a watcher checkpoint to it
   with the Edit tool, as a section of its own (`## Checkpoint`, with its
   `## Lessons for the next nap`) instead of `handover-<name>.md`, and leave the plan itself intact;
   the harness attaches the plan file after a compaction in plan mode, and the resume names it. Step
   3 does not apply, since no handover is overwritten, and step 5's expiry line is left out,
   since the plan file is never marked STALE; step 2's `OPEN-WORK.md` reconcile waits until plan
   mode ends, so carry the unfinished items into `OPEN-WORK.md` then.
5. **End the file with its own expiry instruction:**

   > Read this, then replace the first line with `# STALE - read <date>, work continued`. Do not
   > delete it - if this session ends badly it is the only record of where things stood.

6. **Re-read it as the next session.** Any line the repo could have told them is a line to cut.

**A watcher checkpoint ends here:**

7c. **Go back to the task you were on.** Tell the user in one line that a checkpoint was saved,
    naming its path, then take the exact next action you just wrote. Do not stop, do not ask
    whether to continue, and do not mention `/clear`. The harness compacts on its own once context
    reaches its window, and the checkpoint is only as current as the moment you wrote it. Do not
    keep it in step with every edit: it is read only when the compaction arrives, which is at most
    the save margin away. If the context watcher asks again before a compaction, write it again.

**A handover the user asked for:**

7. **STOP. The handover is the LAST thing you do in this session.** Writing it ends the session's
   work. Do NOT start a new task, resume the one you were part-way through, or "just finish" the
   small thing first - not even the next action you have just written into the file. Every edit made
   after the handover is work the handover does not describe, so the next session inherits a file
   that is already wrong about the state it exists to report, which is worse than no handover at all.
   If the user asks for something new, write the handover, stop, and let them re-ask after the clear.
8. **Make the `/clear` nudge the last line, then stop.** Say the handover is written, name the file,
   and tell the user to type `/clear`. It is an instruction, not an invitation: "type `/clear` when
   you're ready" hands back a decision nobody asked them to make. You cannot run it yourself -
   built-in slash commands are not invocable by the model - and that is the half that goes missing
   when the wording is rebuilt from scratch, so send it as written, changing one thing only - the
   path:

   > Handover written to `handover-<name>.md`. Type `/clear` to start the next session - I
   > cannot run it for you.

   **An active `/goal` must be cleared too.** When a `/goal` is running in this session (its
   condition comes back to you after each turn; in the transcript, the last `goal_status`
   attachment reads `met: false`), its check re-fires after every turn and asks you to continue the
   work the handover just stopped. You cannot clear it any more than you can run `/clear`, so the
   loop has no exit on your side. Name both commands in the nudge line:

   > Handover written to `handover-<name>.md`. Type `/goal clear`, then `/clear`, to start the next
   > session - I cannot run either for you.

   If the goal's check fires again before the user acts, reply with that same line and nothing
   else: no work, and no new wording each turn.

   `handover-<name>.md` there is the path slot, not a literal to copy. Send the path that reaches
   the file from where the user is standing, and a bare basename only when that is unambiguous: a
   file of the same name in another worktree, checkout or package makes the bare name point at the
   wrong one, and the reader cannot tell which one they opened.

   **Nothing follows it.** Not a recap of what you just wrote, not an offer to keep going, not "let
   me know if you want X first", not a question. A reply that ends by inviting more work invites it
   into THIS session, which is the one thing the handover exists to prevent.

   Anything you genuinely owe the user goes BEFORE that line, in one sentence. A question they asked
   while you were writing is the case that matters: say you are not answering it in this session and
   that they should re-ask after the clear, then send the nudge. Step 7 sends them back to re-ask,
   which only works if they know the question was heard - dropping it in silence reads as ignored.

## When you are the one READING a handover

**Find the right file first.** Run `session_handover.py` for your own file name, with the command
under "Checkpoint or handover". A file of that name whose first line is not `# STALE` is the one to
read. Without one, list the others: the session before you can have had another name, so no file
under yours does not mean no handover. At the repo root:

```bash
find . -maxdepth 1 \( -name handover.md -o -name 'handover-*.md' \) ! -name '*.prev.md' \
  -exec ls -l {} \; -exec head -n 1 {} \;
```

It prints each file with its time, then its first line. Leave out the STALE ones and those of
sessions still running (ListAgents names them). With one left, take it. With several, tell the user
each file with its age and which one you take: the one their words point at, else the newest. Never
pick one silently.

Absorb it, then **mark it STALE in place**, that file and no other. Both alternatives fail: left
untouched, the session after next reads a passed moment as current; deleted, the record is gone the
instant it is read, so a crash mid-task leaves nothing saying where the work stood.

The STALE line is a working-tree edit and stays one: never make a commit just for it (auto mode
refuses an unrequested commit, and a standalone "mark stale" commit is noise). Where the file is an
old tracked `handover.md`, the line goes into the next commit the user asks for; a per-session file
is ignored, so there is nothing to commit. For a tracked one, say in your reply that the file, by
its name, now carries an uncommitted STALE line, so the dirty tree has an owner instead of tripping
the next gate or session.

In a tracked file that line blocks `git merge --ff-only` only when the incoming range changes that
file. Ask git first, with its name for `<file>`: `git diff --quiet HEAD..@{u} -- <file>` exiting 0
means origin did not touch it, so fast-forward with the line in place. On exit 1 the merge is
refused for that file. Put the original first line back with the Edit tool (`git show HEAD:<file> |
head -1` has it; auto mode can refuse a `git restore`, and `git stash` is shared with every
worktree), fast-forward, then read the version origin brought, which is the current one.

**A checkpoint handed back after a compaction is your own work in progress, as of when it was
written.** After an automatic compaction, a `<BITRANOX-COMPACT-RESUME>` block carries the checkpoint
THIS session wrote shortly before, mid-task. Before acting on it, check its next action against what
happened since: work can continue past a checkpoint before the compaction lands. Compare it with the
compaction summary's current work and with `git log` and `git status` in the tree it names. When
they show that action already done, mark it STALE and continue from the summary's step instead. When
the checkpoint names work the summary never mentions (a tracked repo-root handover another
session wrote), it is not yours: continue from the summary and leave that file alone. Otherwise mark
it STALE as the block says and take its exact next action at once. The paragraphs after this one,
from "A gate result in the handover" on, are for a handover from an EARLIER session and do not apply
to it: nothing was cleared, and the task in flight was already chosen against the backlog when the
checkpoint was written. So do not read `OPEN-WORK.md` first, do not classify its lines, do not swap
the task for a higher-ranked item, and do not hunt for survivors of a `/clear`. The task in flight
is the whole piece of work the checkpoint's "In flight" names, every remaining step of it, not only
the next action. A question you have not yet put to the user about a blocked item goes in your reply
without stopping the work. All of those rules apply again when the task in flight is finished and
you choose what comes next. A block saying NO checkpoint was saved means the compaction summary is
all that carried over: when the next step needs detail it lacks, read the transcript the block names
before continuing. A block saying this session RETIRED its checkpoint (it wrote one after the save
request, then set its first line to `# STALE` or removed it) means no save was lost: continue from
the summary's step and leave that file as it is. A block saying the checkpoint is in this session's
plan file means you were in plan mode: read the plan file (attached above while plan mode is on,
otherwise Read the path the block names), check its `## Checkpoint` next action against the
summary as above (when it is already done, continue from the summary's step), and never mark the
plan file STALE, since it is the plan. A block that LISTS checkpoint files (path and age) without
handing one back found none that this session's own records show it wrote: the block hands back only
a file the session wrote with Write or Edit after the save request and that nothing changed since
except its own later calls, never one picked by the cwd or the newest mtime, because sessions share
a checkout and its worktrees. Each listed file may be another session's, or one you wrote only
through Bash. Opening one to see what work it describes is fine. One that describes work the summary
never names is not yours: leave it alone and continue as when no checkpoint was saved. One that
describes the summary's work is still only notes, not your checkpoint: check its next action against
the summary and `git log` / `git status`, and continue from the summary's step. A listed file is
yours only when the summary or the transcript the block names shows you writing that path through
Bash after the save request, and the file's age shows no later change; a matching subject is no
proof, since a peer can work the same task. With that proof, handle it as a checkpoint handed back;
without it, do not edit it or mark it STALE. The checkpoint's lessons need nothing from you: after a
compaction the Stop gate asks for `bitranox:meta-dream-nap`, which captures them.

Never amend a stale handover to update it - write a NEW one under your own name. An edited handover
holds two moments with no way to tell them apart.

**A gate result in the handover is a claim about a past moment, not a property of the tree.** The
session that wrote it usually ran the gate before its last writes, and those can be gitignored
files nothing shows you. Re-run the gate before building on it; a red there belongs to the
inherited tree, not to the change you are about to make. A COUNT the next action rests on (rows,
items, owners, failures) is the same kind of claim: recount it from the data file the handover
cites before building the action on it, because a count retyped from memory drifts, and an
action sized on the wrong count re-runs the wrong rows.

**Read `OPEN-WORK.md` too, and read it FIRST** (for a handover from an earlier session; a
checkpoint handed back after a compaction is resumed first, as above). The handover tells you
where the last session stopped; the backlog tells you what is actually worth doing, and the two
answers are routinely different. A handover's next action is one session's view of one moment, and
the item that has
been waiting longest is the one least likely to be in it.

**Before naming the next item, or saying nothing here can be worked, classify EVERY open line.**
Put each line in blocked, deferred, other-repo or workable, and state that classification with
your answer. Reasoning down from the top ranks stops at the first run of blocked items and
declares the backlog exhausted while workable items sit below it. Each of these is part of the
classification, not an afterthought to it:

1. **List every item, and only items.** `backlog_list` reads items the way the SessionStart block
   does. By hand, match the item shape, `grep -nE '^- \[ \] \([^)]*\) \[[0-9]+\] ' OPEN-WORK.md`:
   a bare `^- \[ \]` also returns the format template in the file's header, and dropping that row
   by a substring such as `YYYY` also drops a real item that quotes a dated filename. Then check
   your count equals the open-item count the SessionStart block printed; a mismatch means a line
   went missing from your list, so find it before you answer. For the state of each item, or for
   several backlogs at once, run
   `uv run <plugin>/skills/compuse-toolbox/scripts/backlogview.py OPEN-WORK.md [OTHER/OPEN-WORK.md]`
   (`<plugin>` is two levels above this skill's base directory). It marks each item shipped, waiting
   on the user, deferred, blocked or `work` from its `open:` and `next:` fields. That is a first
   sort, not the classification: it knows no other-repo, and where point 2's reading of the whole
   entry says otherwise, point 2 decides.
2. **Read each candidate's WHOLE entry, and take its state from its LAST progress segment.** A
   long item is append-only: its opening lines describe the work as first written, and the newest
   segment at its end says where it stands now (fixed, waiting on someone, nothing owed). Quote
   that last segment as the item's state, never the opening lines or a compaction summary's
   paraphrase of them, and live-check any external state it names (`gh pr view`, the release).
   `backlog_list` returns the wrapped entry joined, the last segment at the end of its last field;
   read the entry in the file when it goes on past a blank line, where the tool cuts it.
3. **Check the line is not already done.** Start with
   `uv run <plugin>/skills/compuse-toolbox/scripts/backlogcheck.py --file OPEN-WORK.md --fetch`
   (`--root <dir>` for where the sibling repos lie, `--no-prs` without a `gh` login): for every
   item it lists the commits, tags and PR activity since the raised date in each repo, path,
   commit and PR the line names. It prints evidence, not a verdict, and it cannot see work the
   line does not name. So before listing an item as workable, also search the history
   since its first-raised date for its distinctive text (with `00:00`: git reads a bare date as
   that day at the current time of day, so it drops the day's earlier commits):
   `git log --oneline --since='<raised date> 00:00' -S '<a phrase or symbol unique to the item>'`,
   plus `git log --oneline --since='<raised date> 00:00' -- <the paths it names>`. A hit means
   the work may have shipped; read the commit before offering the item, and re-run any
   measurement the line's premise rests on (a tool version, a reported failure) rather than
   repeating its claim. A commit that only touched `OPEN-WORK.md` is the line's own history, not
   the work. Where
   the item names an evidence or output directory, check that directory's mtime too, since an
   audit can be finished with no commit naming it. This repo's history shows only work that
   landed HERE. For an item whose fix lands in other repos (a sweep across member repos, a trim
   or edit a template distributes), take the target repos from point 4 and run the check in each
   of them: `git fetch`, then the same `git log` against `origin/<default branch>`, or grep that
   ref for the state the item would produce, such as the heading it removes:
   `git grep -c '<heading>' origin/<default branch> -- <file>`. No output with exit 1 means the
   heading is gone only when `git cat-file -e origin/<default branch>:<file>` exits 0: an
   untracked or deleted file answers the same way. Another session can finish such a sweep with
   no commit here, so `no hit` in this repo alone is no answer for it. Run this for EVERY item you
   recommend as next, and put its result beside the recommendation in your reply: the commits it
   hit, per repo checked, or `no hit since <date>`.
4. **Check which repo each line's fix lands in, for EVERY line you list.** A line whose fix lands
   elsewhere is other-repo (see "Before working an item" below). When a line you keep names
   another repo (carried over from a sibling's backlog, moved from a template), say in the listing
   why its fix lands here, so it does not read as scope creep.
5. **List the forge's open work too.** An empty or short backlog is not "nothing open":
   `gh pr list --state open` and `gh issue list --state open` (bot PRs such as dependency updates
   included) show work the backlog never recorded. Classify each like a backlog line; a PR that
   changes files another repo distributes (a CI template's workflows) is that repo's.

**Describe each item you recommend, and say when it pays off.** Name it in plain words (what is
wrong, what the fix does, its size), never by its rank and a cut first line alone: the user knows
the ranks only as numbers, and has to ask "what is [410]" before choosing. Read the item's own
design or decision text far enough to say when its work PAYS OFF. When the payoff waits on an
item that is deferred or blocked, say so beside the recommendation and weigh it against the
smaller items that ship something the user decided and will see; size alone ranks a large
preparatory item above work wanted now (measured: a large item recommended by size was reversed
a turn later, its checks mattering only once a deferred item shipped).

**A recorded "no X available" is a claim about the session that wrote it, not a class.** Before
you put a line in blocked because a host, server, OS release, network link or disk state is
missing, ask whether a disposable stand-in can play that part: a container for another server or
database version, a throwaway VM for another OS release, a network namespace or a container
acting as a router for a reduced MTU or `tc netem` packet loss, a size-capped tmpfs or loop file
for a disk that fills, or real hardware someone else runs, such as a CI runner of that platform.
A stand-in built from what this machine or cluster already has, a guest kept for throwaway tests
and a public image or download included, makes the line workable: building it is part of the
work, not a reason to ask. A stand-in that still needs one thing only the user can give (an ISO,
a licence, a go-ahead to create a guest on shared infrastructure) leaves the line blocked on THAT
thing: look first for whether it already exists (an ISO in the cluster's ISO store, a free
evaluation build), then name what is still missing in `open:` in place of "no X", and ask for it.
Only physical hardware under test that no reachable machine has (a CPU architecture, a specific
device; emulating it is not a stand-in) stays blocked as recorded. In the
classification, name each line's stand-in and what it does NOT reproduce. A stand-in run closes
only what it reproduces: keep a narrower line for the part it did not. When a stand-in fails (a
kernel module refused, an image missing), write what was tried into `open:`, so the next session
does not retry it.

**A line saying a PR is blocked on the maintainer, with nothing open, is a snapshot.** Reviewers,
the maintainer and the user can all post after it was written, and neither PR state nor the check
list shows a review thread. Read references/stale-pr-verdict.md before acting on such a line: it
gives the commands that list later reviews, unresolved threads and comments (for many lines at
once, `backlogcheck` from point 3 lists them), and says what to do with a public promise the user
made on the PR.

**A line saying a PR still waits for a push go, or has not been opened yet, is a snapshot too.** A
long item keeps sub-steps written before the PR existed, and a later session may have pushed it on
the user's go since. Before you put a push question or a "still wanted?" question to the user,
look for the PR itself: `gh pr list --repo <owner>/<repo> --head <branch> --state all`, or
`--author <the account that opens our PRs> --state all --search '<words from the item>'` when the
branch is unknown; a search miss proves nothing until the words are widened. Also check the
target's default branch for the same change landing another way: grep it for a symbol unique to
the change, and judge a hit by its diff fixing the same defect, never by its title alone. An open
PR turns the item into a maintainer wait (the blocked-on-the-maintainer paragraph above applies),
a merged PR or an upstream fix of its own closes it, a PR closed unmerged goes back to the user
with its close reason, and only when none of these exists is the question the user's. Either way,
rewrite the item's line to what you found before you report it.

**After a `/clear`, a background agent the handover names as running is LIVE.** It survived the
clear, may have committed or pushed since, and will report into this conversation. Check its branch
(`git log origin/<default>..<its branch>`) and origin for new commits, and wait for or message it
(`SendMessage` to its name or id) instead of starting the same fix in parallel. When its report
arrives, check it against the deliverables the handover expected from it (a review verdict, a
push, a proposed text) before acting on it. An agent resumed after the clear can have LOST ITS
BRIEF - it may even say so - and then reports only what it remembers: a gate run and a partial
read look like the clean review a merge was waiting for. A missing deliverable is visible only
against the handover's list; re-dispatch with a full brief rather than accepting the partial
report. When the session that wrote the handover DIED rather than cleared, its agents died with
it and will never report: read references/survivors-after-clear.md for how to recover what they
delivered and restart the rest.

**A peer session a backlog line names, and whatever survived a `/clear`, are checked, not
assumed.** Before you ask the user when to hand an item to another Claude session, check that
the session still exists; after a `/clear`, look for this session's surviving subagents and
`run_in_background` shells yourself, because the handover may not name them and `ListAgents`
shows neither a shell nor a finished subagent. Read references/survivors-after-clear.md for the
commands and for what to do with an obsolete shell.

**Before working an item, check which repo its fix lands in.** If that is not the repo you are in,
the item is misfiled: move it to the owning repo's `OPEN-WORK.md`, close it here as moved, and take
the next item that is this repo's own. Work the moved one only from a session in that repo, or
when the user asks for it here.

**An item that continues a skill's procedure (a review sweep, a plan being executed) is resumed by
invoking that skill again,** and where the item's wording and the skill's current text disagree,
the skill wins. The line paraphrases the rule as it stood the day it was written; a skill can
change its exit rule after that, and a session resuming from the paraphrase follows the old rule
while believing it follows the skill. When writing such an item, name the skill and record where
the work stands, never restate the skill's rules.

## When it fires on its own

A hook measures context from the transcript's last recorded usage and asks for the checkpoint
(on `PostToolUse` and on `Stop`) once it crosses
`min(context_handover_pct of the window, context_handover_cap)`. Read references/when-it-fires.md
when it asks about `CLAUDE_CODE_AUTO_COMPACT_WINDOW`, reports a window you did not expect, or
measures more context than the window: it covers where the window comes from, the save margin,
and when it asks again.

## Not the same as its neighbours

- `bitranox:meta-dream-nap` - consolidates MEMORY after a compaction (the Stop gate asks for it
  once one has happened, and it captures the checkpoint's `## Lessons for the next nap`); it prunes
  task state as noise.
- `bitranox:meta-dream-tree` - the periodic store consolidation, which also ends by nudging `/clear`.
- `bitranox:meta-self-improve` - durable facts. The NAP runs it on the handover's lessons; this
  session only records them.

This skill is the only one that preserves TASK state, and it runs BEFORE the wall, not after.
