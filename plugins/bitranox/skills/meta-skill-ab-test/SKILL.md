---
name: meta-skill-ab-test
description: Use when comparing a shipped bitranox skill against one or more modified variants on one real task in the real project repository - judging exact cost and token usage per run and which code came out better, pairwise from the diffs - or when tempted to judge a skill change from transcripts alone, to hand-roll an A/B harness, or to re-run an arm that already cost money. Keywords - A/B test, variant, control arm, abtest, pre-registration, PREREG, seal, void arm, floor, workpiece.
---

# A/B testing a skill against its variants (meta-skill-ab-test)

Provisional text: the harness ships and runs; the full guide (report, worked example) follows in
a later release. Every subcommand below runs as
`python3 <this skill's dir>/scripts/abtest.py <subcommand> <run_dir> [--json]`;
`--help` on each subcommand lists its options. Exit 0 yes, 1 no, 2 could not run. `--json` prints
one pretty-printed envelope across many lines, so a caller parses
the whole stdout as one JSON document, never line by line. Each arm runs the shipped `claude -p`
in a nested git worktree of the real repository with its own config dir and a frozen plugin
checkout; the memory store is not written (`BITRANOX_MEMORY_WRITES=off`) and any change to it is
recorded for adjudication, never a void.

| Subcommand  | One line                                                                                          |
|-------------|---------------------------------------------------------------------------------------------------|
| `init`      | writes `abtest.toml` (the profile), `task.md` and `PREREG.md` skeletons into a new run dir        |
| `seal`      | validates them, records the acceptance suite's hash and commits them; the inputs are frozen       |
| `run`       | the serial interleaved arms (`--dry-run` first, `--only C` for one arm); resumes from its journal |
| `score`     | per-arm cost from the stream, floor result, void rules and store-change flags                     |
| `prune-run` | deletes the run's branches, worktrees and hook dirs in the workpiece; leaves nothing of the run   |

A live run requires `[run] sandbox` in `abtest.toml`: `"bwrap"`, `"bwrap-host-proc"` (the same
with the host's `/proc` read-only, for an LXC container; other processes' command lines stay
readable there) or an explicit `"none"`; `prune-run` and `score` show which one each arm ran under.
A `[[variant]]` with `remove_skill = true` (no `dir`, no `markers`) is a bare arm that runs the
plugin without the skill under test, and a variant's `task_file` gives that arm its own prompt,
sealed and recorded per arm with its sha256 (a bare arm's prompt must not name the missing skill).
An acceptance suite kept outside the workpiece is named by `[floor] suite_from = "<absolute path>"`:
`seal` copies it from there, and `suite` stays the path the sealed copy takes in each arm's worktree.

A fresh worktree holds only tracked files, so build output the workpiece keeps untracked (a vendored
protoc, a downloaded toolchain) is missing there and the arm's build fails for a reason that is not
its code. `[workpiece] link = [".packages"]` symlinks each such path (relative to the workpiece
root; `third_party/protoc` works too) into every arm's worktree before its session, and the arm's
`result.json` lists the entries under `linked`. `seal` refuses an entry that is missing, tracked,
not ignored, or ignored only by a dir-only pattern: `.packages/` does not match the symlink, so an
agent's `git add -A` would commit it. Then also ignore it as `/.packages` (in `.git/info/exclude`,
say; the `.packages/` line may stay) and run `seal` again. An entry gone by an arm's start fails
that arm before its session. The link points at the workpiece's own copy: under either bwrap kind
it is read-only, so a build writing into it fails there, and under `sandbox = "none"` such a write
changes the workpiece's real copy. An environment variable naming the tool (`PROTOC`) still needs
`[run] env_keep`. Removing the arm's worktree, which each arm does at its end, deletes the link,
never its target.

The run dir is a new directory OUTSIDE the workpiece, its own git repo (`seal` commits there,
never into the workpiece); `init --repo <workpiece> --base <commit> --skills-ref <plugin commit>
--skill <name>` names the repository, the commit every arm starts from, the frozen plugin
checkout and the skill under test, and the profile's `[run]` holds the model (`opus` only) and
the arms, `C` being the shipped control. `score` reports USD and new tokens per model from each
arm's stream. An arm's elapsed time is `wall_s`; `last_result_duration_ms` covers only the last
segment when a background-task wake-up made `result_events` above 1. An arm's work is its commits on
the workpiece branch `abx/<run>/...` plus `arms/<label>/uncommitted.patch`: judge the diffs pairwise
BEFORE `prune-run`, which deletes those branches and keeps the run dir; first it writes every branch
of the run (set-aside attempts and killed arms included, which an arm's own `bundle.git` does not
hold) into `<run dir>/branches.bundle`, and
deletes nothing if that fails. It also removes, by exact path, a worktree an arm registered itself
under `arms/` (a parallel node's), with its branch. Never delete a run dir by hand: it can hold the
pinned plugin checkout (`--skills-repo` worktree), still registered in the skills repository, that
later runs start from. Remove the arm data inside it and leave that checkout.

Each `score` line also reads `subagents=`, `ideas=`, `suite=` and `gate=` from the arm dir; they
inform, they never void. What each counts, and how `suite=` and `gate=` classify a failing log
(`does_not_compile`, `tests_failed(<failed> of <total>)`, `build_prerequisite_missing(protoc)`,
`failed`, `did_not_finish`), is in `references/score-fields.md`.

Do not judge a variant from transcripts (the design's reason for this skill), do not run arms in
parallel (serial interleaved arms isolate CPU, quota and the prompt cache; the design's
measured reason), and do not edit the sealed inputs mid-run: `run` refuses
them. The paid arm is started by the user in their own terminal, never from a tool call: hand them
`python3 <this skill's dir>/scripts/abtest.py run <run_dir>` after a clean `--dry-run`.

## Designing the grid

- **A rewrite needs its source as an arm.** When the variants are your rewrites of ideas taken
  from a source document, add one arm that delivers the source document verbatim: a `[[variant]]`
  whose `dir` holds a `SKILL.md` made of the shipped frontmatter and that document, unchanged
  (the overlay replaces the shipped file). Without it the grid cannot say whether the rewrite
  helps or hurts. Check the grid for it before `seal`.
- **A bare arm is only a no-skill arm.** A `remove_skill` arm does not stand in for a "dynamic
  workflow" arm: a bare agent never uses the Workflow tool unless its prompt asks, so that
  comparison needs its own arm with a `task_file` that asks. Removing a skill also leaves its
  name in other skills' prose (measured: about 85 files named the executor skill under test), so
  state that confound in `PREREG.md`.
- **A fix round does not converge.** Measured on two arms: a fixer handed the remaining confirmed
  findings raised a 20-item checklist from 2 to 8 to 18 and from 12 to 13 to 19 (single judge
  counts, not code-checked), yet a fresh defect hunt still found 6 to 7 open items per arm, and
  both fixers independently wrote the same new flaw. Run a fresh hunt after every round, record
  which defects each round introduced, and never report a round as converged from the checklist.
- **Run each fix round as its own run dir, measured like an arm.** A fixer is an arm too: its
  cost, sandbox and floor must be recorded the same way. Per arm and round: `init --base <the
  arm's current branch tip>`, one `[[variant]]` with `remove_skill = true` (the fixer runs without
  the skill under test), one `task_file` holding the fixer prompt (identical for every arm) plus
  that arm's confirmed defect list, `seal`, then `run --only` that variant. Keep the arm's branch
  until its last round (`prune-run` deletes it). Example: 4 arms x 3 rounds is 12 run dirs.
- **Write the fix-round counting rules before reading any arm's report, and apply them to all.**
  (1) A fix that resolves a plan-mandated defect by departing from the plan text resolves that
  class; a hunt item reporting the departure itself is not new. (2) A defect the fixer prompt
  itself requires (a committed FIXER-NOTES.md) is the harness's and is excluded for every arm.
  (3) Split new items into introduced-by-the-round and pre-existing-missed (code the round did not
  write); both count in the tip total. (4) Strip from each fixer's defect list every reference only
  its source can resolve (other blind labels, the checker's hunt ids, private path shorthand) and
  rewrite it to a legend handed to every fixer alike. (5) When a rule is extended mid-experiment,
  first check every earlier arm and round for a case it would change, and apply it to all or record
  why not. Measured: a checker scored a plan-mandated fix as NEW medium and the fixer prompt's own
  notes file as NEW low.
- **A marker the overlay only names is never written.** `score` counts a marker only when a tool
  call WRITES it, so each idea's marker comes with an explicit instruction to append it to a named
  file (the progress ledger) when the idea acts, e.g. "Ledger: `[abx] idea=1 plan-review: N gaps
  found, M amendments`". Judge whether an idea fired from the dispatch record too (`subagents=`,
  WebSearch calls), never from `ideas=` alone. Measured: an arm ran its lens review twice and
  scored `ideas=none`.
- **A text drafted from a run's judged results needs another workpiece.** A skill or variant
  written from an earlier run's defect catalogue, checklist or hunt findings, measured on that same
  workpiece, reads the answers its judges score against, so a lower count shows recall, not the
  skill. Measure it on a different workpiece and record in `PREREG.md` which catalogue it was
  drafted from. Example: a consistency-lens skill drafted from one run's consistency classes.
- **An idea that needs extra worktrees cannot fire under bwrap.** Either bwrap kind keeps the
  workpiece's `<common>/worktrees/` read-only (so an arm cannot prune other sessions' worktrees),
  so `git worktree add` fails and a parallel-waves executor falls back to serial. Drop such an idea
  from a sandboxed grid, and check the arm's `ideas=` line for its marker before judging it.
  Measured: a parallel-waves variant logged "not run - ... no worktree can be added".
- **An appended step needs the earlier completion sentences rewritten.** When a variant's
  `task_file` appends a step to the shared prompt, search the earlier text for sentences that end
  the work ("the work is done only when Step 4 is", "no further loop") and rewrite them before
  `seal`, or the arm stops before the appended step and the idea never fires. Measured: a run had
  to be resealed when two such sentences were found before the paid run.

## Before and during a live run

- **Size `deadline_s` from the longest expected arm, not the skeleton's 14400.** `run` will not
  start an arm whose deadline outlasts the real login (it pauses before the arm); the CLI login
  lasts about 8 h and refreshes only near its expiry, so a 4 h deadline pauses a run for hours.
  When `run` pauses with "expires within the arm's deadline", the user types `/login`, which
  renews the login at once, then runs the same `run` command again to resume; a cheap `claude -p`
  call does not renew it, so otherwise the run waits until the last minutes before expiry.
  Size it, and `max_tokens`, from the slowest arm's measured per-task cost times its task count
  (a quality-mode arm with reviews, never a guess): cheap-mode arms took 12 to 42 minutes (7200
  is ample), a quality-mode arm with reviews 5 h 06 min for 12 tasks. A deadline past the ~8 h
  login never starts an arm; keep it at most ~7.5 h, with a `/login` right before each long
  arm. An arm that needs longer does not fit: put cutting its task list to the user before
  `seal`. Set it before `seal`: `abtest.toml` is frozen there, `run` refuses a committed change to it after the seal as well as an
  uncommitted one, and `seal` does not run twice, so a wrong value then means a new run dir.
- **`max_tokens` is frozen at the seal too.** An arm that ended with stop reason `token_cap`
  reruns under a higher cap only in a new run dir: `init`, copy in every variant, the task files
  and `PREREG.md`, then the old `abtest.toml` with only `max_tokens` raised, `seal`, and `run`
  with `--only` and the arm's name (`--only V2`, not `r1-V2`). An arm of the old run that ended
  `finished` never reached the old cap, so its diff can still be judged beside the new run's
  arms; its cost was measured in another run, so say so beside it.
- **Keep the memory store quiet for the whole run.** Each arm loads the `CLAUDE.md` and
  `CLAUDE.local.md` of its worktree and of every ancestor directory at its start, so a session
  that places a memory fact or dreams between two arms gives the later arms another memory
  index. `BITRANOX_MEMORY_WRITES=off` stops only the arm's own writes, and the store guard compares
  only an arm's own start and end. `run` records the sha256 of each such file in the arm's
  `result.json` (`context_files`), and `score` flags an arm whose files differ from the first
  arm's (`context differs from r1-C: 1 file (<path>)`; `context_drift` in `--json`, `null` for an
  arm recorded without it). The flag never voids the arm: judge whether the changed file could
  have mattered to its task.
- **Commit a `PREREG.md` amendment the moment you write it.** `run` refuses any uncommitted or
  untracked change under the sealed inputs; an amendment left uncommitted stops every later
  `run` call until it is committed.
- **Tell every arm that nobody answers, and see which arm asked anyway.** A headless arm that ends
  its turn with a question for the absent human looks finished in every other field. Set
  `[run] unattended_note = "..."` before `seal` (`abtest.toml` is frozen there, so a note
  forgotten then needs a new run dir): `run` appends that one text to every arm's prompt alike,
  after a blank line, the bare arm's too (so it must not name the skill under test, or the bare
  arm is pointed at it). An arm that executes a plan under
  `bitranox:process-agents-subagent-driven-development` takes its no-human routing only when the
  note holds the words "no human" or "full automatic" ("There is no human in this session" does)
  or one of the variants that skill lists; a note without them leaves that arm free to end its
  turn on a question. Each journal row and
  `result.json` carry the note's own sha256 as `unattended_note_sha256` (`null` without a note).
  `score` reads the session's last model text
  from `stream.jsonl` into `last_text` (one line) and sets `ended_with_question` true when its
  last character is `?`, else false; an earlier question does not count, and both are `null`
  when the stream is missing or holds no text. A true one is a FLAG on the arm's line
  (`ended with a question: <at most its last 200 characters>`) and in the `--json` `flags`, never a
  void, so judge from the diff whether the arm finished its task.
- **A live run spends the account's usage windows, not only USD.** Measured: one long arm used
  about 7 percentage points of the 7-day window's utilization, and about three long arms filled
  the 5-hour window. A usage-limit notice mid-arm pauses the run and SETS THE ATTEMPT ASIDE: on
  resume that arm starts again from scratch, so a 5-hour hit pays for the arm twice (measured: a
  94-minute attempt discarded). Before the user starts a run, state its weekly cost (long arms
  times about 7 percentage points) and plan no more than two long arms per 5-hour window; the
  stream's `rate_limit_event` records carry the current `five_hour` and `seven_day` utilization
  to size the grid from. `run` has no option to stop after a number of arms: it goes on until a
  usage-limit notice pauses it, so fit the grid to the room left in the windows before the user
  starts it.
- **One `run` per run dir, and SIGTERM stops it cleanly.** `run` holds an exclusive lock on
  `<run dir>/run.lock`, the holder's pid written in it; a second `run` on the same run dir exits 2
  naming that pid and touches nothing of the first. To stop a run from a script, send SIGTERM to
  that pid (the harness ends the session's process group itself): it takes the Ctrl-C path, so
  the arm in progress gets its `result.json` and an `interrupted` journal row, its session is
  ended, its config dir with the credentials copy is deleted, `run` exits 130, and the same
  command resumes with that arm from scratch. The kernel releases the lock when the process ends,
  however it ends, so a killed run leaves no stale lock; the file itself stays and keeps the last
  pid, so check that pid is still an `abtest.py run` before signalling it. SIGKILL skips the
  Ctrl-C path (no `result.json` and no journal row for the arm, and under `sandbox = "none"` the
  session may keep running in its own process group; bwrap ends it with the run); the next `run`
  deletes the config dir it left, renames the attempt to `<label>.attempt-<k>` and runs the arm
  again from scratch.
- **`--dry-run` is not light.** It skips only the session: every arm still gets its worktree and
  the full floor (the gate and the acceptance suite), which takes minutes per arm and competes for
  CPU with a live arm, so never run it beside one, for this run dir or any other. A killed dry
  run leaves arm dirs, branches and a worktree behind; the next `run` sets them aside, and
  `prune-run` removes them. It installs and checks every arm's frozen plugin, and `result.json`
  keeps `frozen.hashes` (each skill file's sha256; empty for a `remove_skill` arm). A dry arm
  whose gate failed, or whose suite did not run to its end, is journaled `dry-failed`: `run`
  answers 1 and the next `--dry-run` runs it again (a suite that ran and failed at the base is
  a normal dry result). The floor runs outside the sandbox: see `references/run-setup.md`.
- **A dry run cannot prove a session-level precondition.** It skips the session, so it cannot show
  that an arm can read a file outside the workpiece or that a tool (WebSearch) works in the
  sandbox. Check such a precondition from an earlier arm's `stream.jsonl` on the same workpiece
  and sandbox kind (a successful Read of the file, a WebSearch tool_result), or with a one-task
  probe run, and name the evidence in `PREREG.md`.
- **A pinned `skills_ref` must exist in the skills repo `run` uses.** `run` cuts each frozen
  plugin from the marketplace clone unless given `--skills-repo`; a commit that clone does not
  hold (an unpushed or dev-checkout commit) needs `--skills-repo <a clone that has it>` on every
  `run`, the dry run included; `run` refuses before any arm when that repo lacks the commit.
- **More setup facts live in `references/run-setup.md`:** what `seal` refuses (an abbreviated
  `skills_ref`, a run dir with no `[[variant]]`, a suite directory), files the sandbox hides, a
  gate that needs a writable home cache or a home config, a tool the gate installs from the
  network, a workpiece that needs a remote host, and an arm without skills other than the one
  under test. Writing a hidden acceptance suite: `references/acceptance-suite.md`.

## Judging the arms

The verdict comes from blind judges reading each arm's diff against the spec, never from the
acceptance suite. A suite checks names, so an arm can fail it on a few missing symbols while its own
gate passes. `suite=` and its count say how far an arm got before it stopped (completeness), never
how good its code is: an arm that stops early scores low whatever it wrote. Report that count beside
`commits=`, the tasks done of the plan (from the diff) and how the arm ended (`ended_with_question`,
`last_text`), and let the judges rate quality. The pairwise comparison is the checklist of step 2
read across the arms.

**Blind the diffs before any judge reads them, then check exposure yourself.** Arms name
themselves in code and messages. Before step 1, build the judge dir:

```bash
python3 <this skill's dir>/scripts/abjudge.py --arm <run_dir>/arms/<label> --arm <next arm> \
  --out <new neutral dir> --key <file outside it> --name-term "<words that name an arm>"
```

Arms may come from several run dirs with one base commit. Repeat `--name-term` for each name (and
each spelling of it) that `abtest.toml` does not hold, such as a mode an arm ran in. Each
`solution-<letter>`, in random order, holds `diff.patch`, `statements.md` and `tree/`, the whole
tip, where a judge may look up what the diff touches.

- **Exit 0:** nothing left to read. **Exit 2:** nothing written.
- **Exit 1:** built, but no judge starts until you settle each `to_read` and `leaks` entry by hand:
  write `REDACTED` over a word that names the arm, in `diff.patch` and in the same file under
  `tree/`; leave ordinary code. A rerun lists the same places, so do not wait for exit 0. A name
  inside a binary needs a new build with a new `--out` and `--key` and the file's path in the
  repository as `--exclude` (`assets/a.bin` for a leak listed as `tree/assets/a.bin`).
- **The key file** says which solution is which arm: never give a judge its path or content. Skim
  its `dropped` statement lines and put a reason lost there back into `statements.md`, unnamed.
- **Uncommitted work is left out.** A printed `note:` names each solution it concerns: put that
  arm's `uncommitted.patch` and the files of its `untracked.tar` (either can be missing or empty)
  beside its `diff.patch`, names replaced by hand.

A leak found after a judge ran is reported beside its result. Blinding also hides an Exposure
defect (a home path, host or private branch the arm committed) and the script looks for none: scan
each UNBLINDED tip against the base for added private names and settle every hit by hand, the same
way for every arm (measured: 3 of 12 tips, invisible to the blind checkers).

1. **One blind judge per arm** (`opus`; the diff, the spec and the arm's statements, nothing else;
   arms relabelled) reports each requirement as met, partly or not, with the code lines, plus
   spec defects the arm found and corrected, plus bugs.
2. **One shared checklist** built from the union of those findings. Each item is a SINGLE property,
   scored FIXED or PRESENT (the defect it names), NA or PARTLY, or SOUND-DEPARTURE under the rule
   below; split a compound item in two. Measured over 3 arms: two judges agreed on 58 of 60 cells
   and both disputes were compound items.
   Give each item ONE severity, with its reason, set when the checklist is built and never per
   arm; a count then reads severity x PRESENT. Measured: per-arm verifiers applying one written
   definition rated 11 of 23 high for one arm and 1 of 22 for another.
3. **Two independent `opus` judges with different arm order** (the diffs, the spec and the arms'
   statements only) run the checklist. They are new judges, not the ones from step 1. You settle
   each disagreement by reading the code, never by averaging.
   Every judge brief says "judge every cell yourself; dispatch no subagents", so both judges use
   one method; otherwise their agreement rate means less than it reads (measured: one judge
   delegated a part to five sub-judges, the other judged alone).
4. **A defect hunt per arm** (`opus`; the diff, the spec and the arm's statements only) covers
   what the checklist lacks.
   Add one dedicated failure-modes hunt per arm that follows `bitranox:coding-failure-modes`'
   reviewer procedure (variant table from the spec BEFORE reading the code, each variant judged
   against the whole diff); a broad hunt carrying failure modes as one lens does not replace it.
   Measured: four rounds of 8-lens hunts missed a defect built from three tasks' pieces, each
   correct alone; two dedicated hunters found it. Settle their findings in code: they over-rate.
   When each arm's hunt has its own verifier, normalise severity and departure rulings per defect
   class across all arms (one rating per class, with its reason) before any tally that feeds a
   ship bar, and report what changed (measured: one class rated low in one arm, higher in another).

**The decision rule reads one count, named before any arm runs, and never the suite.** A
`PREREG.md` ship bar or decision rule never uses acceptance-suite pass or fail counts (report them
for completeness only): a suite fails on interface mismatches, and a plan review that improves an
interface makes such a mismatch more likely (measured: 13 of 29 finished arms never compiled the
suite, the best-judged arm among them). Where the judging yields more than one defect count per
arm (the step-2 checklist and the step-4 hunt), the rule names the ONE count the bar reads; use the
checklist, because a hunt charges a defect only to the arm whose own hunter found it (measured: the
two counts flipped one arm's verdict, 8 > 7 against 4 <= 4).

**A departure from the spec that is sound on its merit is no defect, stated or not.** Where an
arm's code departs from the spec (a changed number, set, order or signature, or a condition the
spec does not carry), the judge rules on the departure itself and quotes the lines for each
question:

- Is there a ground in the spec text: the spec is unclear, incomplete or contradicts itself on
  that point, or its version would break something the judge can name with an input?
- Does the change resolve it without creating a defect of its own? Where the arm chose between
  two contradicting lines, the judge checks whether the rest of the spec speaks against the
  side it chose.

Both yes scores SOUND-DEPARTURE: it counts as no defect in every tally and is listed apart, per
arm, with the judge's ruling, for the spec's owner. Otherwise the departure is scored PRESENT and
counted like any other defect. A departure that breaks a caller outside the arm's change is
ruled on the same way, and its entry names the callers it breaks where the judge knows them. Two
arms that depart soundly from one spec point in different directions are a finding about the
spec, reported with the comparison. So are arms that all depart from one pinned point in the
SAME way: when every arm fails the same hidden-suite tests, check first whether each changed
that point (each stating why) before reading it as a shared completeness loss.

The arm's statements are its commit messages, its hand-over (the session's last message) and any
decision log it kept under `.bitranox/`; `abjudge.py` writes them to `statements.md` without the
lines that name the arm, its skill or its variant. Hand that file to every judge, verifier and
hunter beside the diff. It helps the judge find the ground for a departure; what the code
does is read from the diff, and the judge rules on the merit whether or not the arm gave a
reason, so a run judged without statements scores the same way. For each departure the judge
also records a flag, `stated` (a commit message or the hand-over names it) or `silent`, and the
flag is reported beside the SOUND-DEPARTURE list and never counted. Where the judges were given
no statements, the flag is `silent` and the report says the statements were not seen.

**More judging steps live in `references/judging-more.md`:** the user's decision log as part of
the spec, a hunt finding that overrides a checklist cell, an arm redefined mid-experiment, an
OS stage run outside the sandbox, a review lens an arm adds, attributing a fix to a reviewer,
reviewing an arm with `/code-review`, and landing the chosen arm's code on the workpiece.
