# Architecture

This chapter answers: how the memory is stored on disk, which component owns each job, and what
runs at every hook event. It is the technical companion to [concepts.md](concepts.md); the
authoritative specs live next to the code and are linked from each section.

## The store

Knowledge is organized in **knowledge trees**. A tree is any directory subtree whose top carries a
`CLAUDE.md`; the topmost such ancestor is the tree's **anchor**. A machine can hold several
independent trees, discovered by walking the configured `discovery_roots`.

Your home directory, the temp directory and `/` are never an anchor. The root of a Windows drive or
network share is one only when it holds both a `CLAUDE.md` and a `.claude-memory/` folder. The engine
makes a tree's first store itself, but not below a folder that already has one: a second store would
hide the facts in the first, so the write stops and says what to do. Recall does not search a store
at the root of a drive or share; its index lines are loaded as usual.

Each fact has two parts:

- **A pointer line**, always loaded, inside an engine-managed fenced block in the
  `CLAUDE.local.md` of the level (altitude) the fact applies to:

  ```markdown
  - [Title](mem:<slug>) - trigger-first hook <!-- bx:pin -->
  ```

  The block also carries the level's **scope descriptor** (what belongs at this level versus
  above/below - the routing key for consolidation), the retrieval recipe that tells Claude how to
  fetch bodies mid-task, and an `## Iron rules` section for pinned entries.

- **A body**, stored exactly once at `<anchor>/.claude-memory/facts/<slug>.md`: frontmatter
  (name, one-line description, type) plus the fact text with explicit **Why** and **How to
  apply** lines. Slugs are unique per tree; `[[slug]]` links connect related facts, pointing
  upward only, never across trees.

Because pointer lines cascade with the `CLAUDE.md`/`CLAUDE.local.md` chain, a session in any
project always has its own line of altitudes loaded: project, each ancestor, anchor.

Full spec: [`plugins/bitranox/skills/meta-self-improve/references/memory-backend.md`](../plugins/bitranox/skills/meta-self-improve/references/memory-backend.md).

## The engine: the single write path

Every mutation of the store goes through
[`plugins/bitranox/hooks/memory_engine.py`](../plugins/bitranox/hooks/memory_engine.py) - skills
call it, humans call it, nothing writes store files directly (a guard enforces this, see below).
It is fail-loud: every subcommand ends in an explicit success line or a non-zero exit.

| Subcommand                | Job                                                                    |
|---------------------------|------------------------------------------------------------------------|
| `add`                     | Upsert one fact (pointer + central body); same slug updates in place   |
| `move`                    | Re-level one fact: relocate its pointer line within the tree           |
| `heal`                    | Self-heal missing or malformed pointer blocks across the chain         |
| `set-scope`               | Upsert a level's scope descriptor                                      |
| `ensure-memory-structure` | Scaffold missing `CLAUDE.md`/`CLAUDE.local.md`/blocks up to the anchor |
| `tree-top`                | Print the tree top, store path, and bootstrap flag for a directory     |
| `ensure-all-trees`        | Discover every tree under the roots and scaffold each (dry-run first)  |

`reconcile_memory_index.py --check` is the consistency audit (dangling pointers, orphan bodies,
cross-tree links); every consolidation must end it with `TOTAL problems: 0`.

## Three delivery paths

1. **Always-on**: the pointer blocks load with the `CLAUDE.local.md` cascade - titles and hooks
   are simply present in context.
2. **On-demand**: the block's retrieval recipe has Claude `Read` a fact's body mid-task when its
   hook becomes relevant.
3. **Per-prompt recall**: a keyword scan over other projects' stores surfaces matching notes
   under the prompt - deterministic, deduplicated per session, tunable by the
   `cross_tree_search` and `mcp_search` knobs.

## The hook pipeline

Every command hook launches through [`run-python.sh`](../plugins/bitranox/hooks/run-python.sh)
(interpreter probing, UTF-8 forcing, Git-Bash-only on Windows) with `--hook`, which makes every
failure of the shim itself exit 0 so a broken hook never wedges a turn. Without `--hook` (a CLI or
gate call) the same failures exit 2 (could not run), so a mistyped script path cannot read as a
clean pass.

PreToolUse is the exception: its one registration is an `mcp_tool` handler that calls the tool
`pretooluse` of the plugin's own MCP server `plugin:bitranox:hooks`,
[`hook_server.py`](../plugins/bitranox/hooks/hook_server.py). The plugin's
[`.mcp.json`](../plugins/bitranox/.mcp.json) starts that server once per session through
`hooks/hook-server` (a sh script; on Windows cmd.exe runs `hook-server.cmd` beside it through
PATHEXT, which finds Git's bash), so a tool call starts no process for PreToolUse. The server runs
the same dispatch.json list in one resident interpreter and gives the same answers; a server that
cannot start or answer gives the call a non-blocking hook error and the call runs, and
`hook-server-heartbeat.py` tells the user which calls went unchecked. The tool serves a
PreToolUse event only: since it sits in the model's tool list, arguments naming any other event
are refused with an error and run nothing.

The server can be kept from starting from outside the plugin: `--strict-mcp-config`, or a managed
`allowedMcpServers` / `deniedMcpServers` policy that does not allow `plugin:bitranox:hooks`. The
hooks still load, so every PreToolUse call then runs unchecked and the heartbeat check warns at
the end of the turn. Two answers fail open too: one larger than 8 MiB is sent as an error (Claude
Code refuses a reply line past 16 MiB, which would block by accident), and one that arrives after
Claude Code's hook timeout makes Claude Code drop the connection, so the next call starts the
server again. The server writes one heartbeat per session under
`<config>/bitranox/hook-server/`; the check deletes files there after 7 days without a write. The
check imports `hook_server.py` only when it runs, so a server module that cannot be loaded gives
the guards-off warning, naming the exception type, rather than a crash of the check. A running
session keeps the server it started with until the session restarts, plugin update or not.

Every event with two or more scripts has exactly one registration:
[`hook_dispatch.py`](../plugins/bitranox/hooks/hook_dispatch.py) called with `--event=<Event>`,
which reads that event's ordered script list from
[`dispatch.json`](../plugins/bitranox/hooks/dispatch.json) beside it. The registration's matcher is
the union of the names the scripts react to, and each script whose names are narrower carries them
in its entry's `when` (`"when": "Edit|Write"`), so a tool no hook watches (Read, Grep) still starts
no process. A new hook is an entry in dispatch.json under its event, never a group of its own in
hooks.json. The list lives in a file rather than on the command line because Claude Code heads a
PostToolUse or Stop block with the whole hook command, which as an argument list ran to about 1200
characters. A list that is missing, unreadable or names another event runs no script and says so
in `systemMessage`. The dispatcher runs the scripts one after another in one interpreter, each as if
it were its own process (own stdin, stdout, stderr, argv; cwd and environment restored; code loaded
from its `__pycache__` bytecode), and merges their answers into the one JSON answer Claude Code
reads. A block comes back as a JSON deny or `decision: "block"` rather than exit 2, since an exit-2
message names the whole command (a PreToolUse JSON deny shows the reason alone, a PostToolUse or
Stop JSON block is headed with the command too); every refusal is headed with
`[bitranox: <script>.py]`, so the
reader still sees which guard refused. A Bash call thus starts one PostToolUse process (and none
for PreToolUse, which the hook server answers); the measured cost and the one event that got slower (SessionStart, whose scripts no longer
overlap) are in the dispatcher's Decisions. The table lists each script under its own row;
[`hook_registrations.py`](../plugins/bitranox/hooks/hook_registrations.py) is how code and tests
read hooks.json, with every registration form expanded.

| Event | Script | Job |
|---|---|---|
| `SessionStart` | `session-start.py` | Heal/scaffold the tree, inject retrieval rule, surface nudges + the miss audit |
| `SessionStart` | `session-banner.py` | Inject the skills-first standing instruction (meta-using-bitranox-skills) |
| `SessionStart` | `skill-listing-budget.py` | Raise the user-level `skillListingBudgetFraction` so the installed catalogue keeps its descriptions in the skill listing; never lowers it |
| `SessionStart` compact | `compact-resume.py` | After a compaction, hand back the checkpoint this session saved before it, or say it retired it, put it in its plan file, or saved none |
| `SessionStart`, `Stop` | `tmp-prune-hook.py` | At most hourly machine-wide (`tmp_prune`): start a detached `tmp_prune.py` that deletes dead session scratch and old one-off temp dirs |
| `UserPromptSubmit` | `recall-memory.py` | Per-prompt recall (path 3 above) |
| `UserPromptSubmit` | `skill-router.py` | Nudge up to 2 skills whose triggers match the prompt, once per session |
| `UserPromptSubmit` | `forgotten-backstop-nudge.py` | On a task notification, name the deadline-only background shells whose guarded tasks have all reported, so they are stopped before they fire |
| `UserPromptSubmit`, `Stop` | `hook-server-heartbeat.py` | Say once per call when the hook server registered as an `mcp_tool` PreToolUse hook did not check a tool call of the turn (not connected, closed, cancelled, unanswered, or answered with an internal error), main and subagent transcripts read backward to the last typed prompt |
| `PreToolUse` Bash | `repo-gate-hook.py` | This repo's shipping rules (version bump, skill artifacts, CSO lint, taxonomy): passes a command that cannot commit or push, and loads `repo-gate.py` only for one that can |
| `PreToolUse` Bash | `block-pgrep-self-match.py`, `git-footgun-guard.py`, `git-commit-branch-guard.py`, `commit-tell-sweep.py`, `block-sed-structured-files.py` | Guards against classic shell/git footguns, non-ASCII tells in commits, and AI attribution lines in commits and `gh pr` bodies |
| `PreToolUse` Bash | `block-env-dump.py` | Refuses a command that prints secret-bearing output (an environment dump, `git remote -v`, `git config --list`, a `.env` or credentials file) not narrowed by a filter |
| `PostToolUse`, `PostToolUseFailure` Bash | `redact-command-output.py` | Replaces credentials in a command's output, and in the saved copy of a long one, before the model and the transcript get it; a failed command's output cannot be replaced, so there it asks for the credential to be rotated |
| `PreToolUse` Bash | `sha-literal-nudge.py` | Refuse a full sha typed as a literal the session was never shown (a nudge when no transcript can be read) |
| `PreToolUse` Bash | `block-write-after-sibling-cd.py` | Block a repo-writing call that names no directory when an earlier Bash call of the same message changed directory; nudge a `cd`/assignment that a trailing `&` keeps from reaching a later job |
| `PreToolUse` Bash | `block-commit-beside-sibling-gate.py` | Block a commit, push or PR sent after an earlier Bash call of the same message ran a gate (test, lint, type check, gate.py) whose verdict nobody has read |
| `PreToolUse` Bash | `arbitrary-sleep-nudge.py` | Nudge on a long sleep outside a polling loop; BLOCK a waiter or gate detached with a trailing `&` (a later `wait` collects it; PowerShell exempt) |
| `PreToolUse` Bash | `unbuffered-python-nudge.py` | Nudge a buffered Python whose output can die unflushed: over ssh without `-t`, or detached into a log; quiet for `-u`/`PYTHONUNBUFFERED` |
| `PreToolUse` Bash | `tail-obsolete-count-nudge.py` | Nudge `tail -N` / `+N` given two or more files: uutils tail exits 1 there; write `tail -n N` |
| `PreToolUse` Bash | `block-git-semicolon-chain.py` | Block state-changing steps joined by `;`: two git verbs (a refused commit still lets the push run, exit 0), or a lease/lock/login acquire before a further step |
| `PreToolUse` Bash | `block-masked-gate-exit.py` | Block a gate, or a commit/merge/push/install chained by `&&` into a push/commit/rm/scp, piped into a filter that eats its exit status (`head`, `grep`, `tail`) before a success claim; `pipefail`, `PIPESTATUS` pass |
| `PreToolUse` Bash | `block-or-echo-verdict.py` | Block `grep`/`rg`/`diff`/`cmp`/`git diff` followed by `\|\| echo <verdict>` ("clean", "none", "not found", "different"): `\|\|` also fires on exit 2+, when the tool never looked; a label admitting doubt, a count, or reading `$?` passes |
| `PreToolUse` Bash | `block-index-splice.py` | Block a Python heredoc run by Bash that splices a file between two found anchors (`s[:a] + new + s[b:]`); points at `anchor_edit.py replace-span` |
| `PreToolUse` Bash | `block-truncate-before-read.py` | Block a Python program run by Bash that opens a file for writing before reading it back (`open(p, 'w').write(f(open(p).read()))`) |
| `PreToolUse` Bash | `block-partial-typecheck.py` | Block trusting a pyright run given explicit paths: they replace the config's include list, so `tests/` is never checked |
| `PreToolUse` Bash | `block-unbounded-find.py` | Refuse `find /` with no `-maxdepth` and no `timeout` wrapper; name the roots to search instead |
| `PreToolUse` Bash | `block-worktree-remove-in-use.py` | Refuse `git worktree remove` while a live process still has its working directory inside that worktree; name each holder. Otherwise refuse the first removal of it in a session once when it holds gitignored files that are not build or cache output, listing them |
| `PreToolUse` Bash/Edit/Write | `stamp-clock-nudge.py` | Warn when a write to OPEN-WORK.md, a handover or EXECUTION-USER-REVIEW.md adds a same-day HH:MM far from the clock |
| `PreToolUse` Edit/Write | `open-work-line-guard.py` | Warn when an edit touches an OPEN-WORK.md item that a branch this checkout has not merged changed since the merge base |
| `PreToolUse` Bash | `shell-prefix-selfref-guard.py` | Block `VAR=x cmd "$VAR"`: the current shell expands `$VAR` before the prefix assignment binds, so the argument is silently empty |
| `PreToolUse` Bash | `block-cmd-if-chain.py` | Block an ssh one-liner whose remote cmd.exe `if` is followed by `&`, `&&` or `\|\|`: cmd.exe makes the whole chain part of the `if`, so it runs only when the condition holds |
| `PreToolUse` Bash | `bmk-gate-nudge.py` | Name `bitranox:devops-bmk` the first time a session runs a bmk gate (`make test`, `make push`, a bump, a release) |
| `PreToolUse` Bash | `make-push-args-nudge.py` | Nudge `make push`/`ship`/`commit` whose `ARGS=` or trailing words carry shell metacharacters toward `MSG="..."` |
| `PreToolUse` Bash | `gated-prep-nudge.py` | Warn when a gated verb shares one command with the prep that writes its input: the gate judges the whole command, so a block discards the prep too |
| `PreToolUse` Bash | `git-path-not-here-nudge.py` | Nudge a git path-status question asked from a directory the path is not in, where rc 1 reads like a verdict (untracked, not ignored) |
| `PreToolUse` Bash | `git-revparse-nudge.py` | Nudge `git rev-parse <name>` without `--verify`, which echoes a name it cannot resolve back on stdout |
| `PreToolUse` Bash | `git-ls-files-tracking-nudge.py` | Nudge a bare `git ls-files <path>` used as a tracking test, which exits 0 for untracked and ignored paths, toward `--error-unmatch` |
| `PreToolUse` Bash | `git-wrong-repo-nudge.py` | Nudge one call that changes into two work trees and runs git in each, so two answers about different repos interleave |
| `PreToolUse` Bash | `nudge-detector-footguns.py` | Nudge checks that silently report the wrong answer, such as a relative `find -newermt` under bfs or a pyright with no interpreter pinned |
| `PreToolUse` Bash | `pct-path-nudge.py` | Nudge a hand-typed PATH inside `pct exec` that drops a standard dir such as `/usr/sbin` |
| `PreToolUse` Bash | `sed-line1-range-nudge.py` | Nudge `sed '1,/re/d'` (the range looks for its end from line 2 and takes one block more than meant); refuse when the command also writes the result to a file |
| `PreToolUse` Bash | `venv-guard.py` | Nudge a test, lint or build run under a foreign `VIRTUAL_ENV`, which reports on the wrong environment |
| `PreToolUse` Bash | `warn-inline-powershell.py` | Nudge remote PowerShell passed inline as `-Command` over ssh: `cmd.exe` mangles pipes and quotes before PowerShell parses it |
| `PreToolUse` Bash | `warn-ps1-copy.py` | Nudge a local `.ps1` copied to a remote host (scp, rsync, ssh stdin) unchecked: prefer pwshpy, else syntax-check it locally with `[ScriptBlock]::Create` first |
| `PreToolUse` Bash, `PostToolUseFailure` Bash | `retry-with-a-flag-nudge.py` | `PostToolUseFailure` records a failed command; `PreToolUse` nudges when the pending command is that command plus a flag |
| `PreToolUse` Bash, `PostToolBatch`, `UserPromptSubmit`, `Stop` | `sibling-ledger.py` | Record the shell calls of the current assistant message for the same-message guards; empty the record when the batch resolves, and on a new prompt or a Stop as backstops |
| `PreToolUse` Bash/Edit/Write | `toolbox-nudge.py` | Point at the toolbox jig when a Bash one-liner or a written script looks like a chore a tested tool already does; once per tool per session |
| `PreToolUse` Write/Bash | `jig-repetition-nudge.py` | Nudge when the session seems to solve one job over and over with no jig for it yet: judge, then build one |
| `PreToolUse` Bash/Write/Edit | `recovery-retry-gate.py` | When the call repeats a destructive act that already had to be undone, hand the model that evidence and point at `process-stop-repeating-failure` |
| `PreToolUse` Write/Edit/Bash/Task/Agent | `raw-char-arg-nudge.py` | Flag a raw control or invisible character in what a tool is about to write (a backslash-u escape JSON already decoded); refuse a digit outside 0-9 or a fullwidth form in python source |
| `PreToolUse` Edit/Write/Bash/Skill | `tooling-detour-nudge.py` | Nudge a work session about to fix a marketplace repo's plugin source in place: queue the fix instead |
| `PreToolUse` AskUserQuestion | `missing-mechanism-nudge.py` | Refuses the first ask of each question once (deny reason: measure every option's premise or mark it unverified), lets the re-send through with a one-line reminder |
| `PreToolUse` EnterWorktree | `enter-worktree-first-refusal.py` | Refuses the first EnterWorktree of a session once (deny reason: finish any git pending in the main checkout first, since git aimed at another checkout is refused once isolated); every later entry passes |
| `PreToolUse` Task | `subagent-model-gate.py` | Warn on unpinned subagent model; DENY while a plan execution is armed; warn on a review dispatch not on opus at effort medium |
| `PreToolUse` Task | `subagent-isolation-cross-repo-gate.py` | Deny once per set of repositories in a session a `worktree` isolation dispatch whose brief asks, on a line naming its path, for git work (commit, push, branch) in another repository; the re-send passes |
| `PreToolUse` Task | `subagent-backstop-nudge.py` | At every dispatch, remind the main agent to set an expected-duration ceiling and arm its own backstop |
| `PreToolUse` Task | `subagent-brief-pyright-nudge.py` | Nudge a brief that tells a subagent to run pyright without pinning its interpreter (`--pythonpath`) |
| `PreToolUse` Task | `subagent-brief-fetch-nudge.py` | Nudge a brief that reads or compares state across several repos and never says to fetch first or read origin |
| `PreToolUse` Task/SendMessage | `subagent-brief-must-not-nudge.py` | Nudge a brief whose Must-NOT line is not in the user's logged decisions, is labelled (my reading), or repeats a (my reading) note without its label |
| `PreToolUse` Task | `subagent-probe-capability-gate.py` | Deny a dispatch whose prompt declares it needs no tools unless it goes to an inert agent type (one without Bash) |
| `PreToolUse` Edit, Bash | `skill-edit-guard.py` | Block casual `SKILL.md` edits, Edit tool or Bash shell write (needs the skill-writer receipt AND the skill loaded by the editing agent itself); nudge a Python program writing one |
| `PreToolUse` Edit | `unchained-gate-in-doc.py` | Block an edit that adds a bash block in a `SKILL.md`/`CLAUDE.md` where a gate's exit status is lost to the next line (opt-out: `# unchained-ok: <reason>`) |
| `PreToolUse` Edit | `store-edit-guard.py` | Block direct writes to pointer blocks and `.claude-memory/` (engine-only; its own `OPEN-WORK.md` excepted) |
| `PreToolUse` Edit | `config-edit-guard.py` | Block hand edits of Claude Code `settings.json`; they go through the host `update-config` skill |
| `PreToolUse` Write/Edit/Bash, `PostToolUse` Bash | `decision-claim-guard.py` | Refuse a "not a user decision" review-log entry whose `decision-check` term a CHOSEN option holds, and a "user approved" claim in OPEN-WORK.md, a handover or a commit message that quotes no words the user gave |
| `PostToolUse` | `validate-structured-files.py`, `tell-sweep.py`, `reformat-md-tables.py` | Validate JSON/YAML/TOML/XML edits, sweep non-ASCII tells, realign md tables |
| `PostToolUse` Write/Edit/MultiEdit | `non-ascii-introduced.py` | In every file tell-sweep skips (code, config, data), list by line, column and codepoint each non-ASCII character the write introduced: a backslash-u escape typed into a tool parameter lands as the literal character |
| `PostToolUse` Bash | `ci-watch-nudge.py` | After a push that LANDED, name the sha now building and the command to watch it |
| `PostToolUse` Bash | `grep-ignored-empty-nudge.py` | When a recursive `grep` printed nothing, say a grep shim would skip gitignored files: re-run with `bash -c grep` or `grep_all` |
| `PostToolUse` Task/Agent | `withheld-report-nudge.py` | When a dispatched agent's hand-back was withheld, quote its report from its own transcript |
| `PostToolUse` AskUserQuestion | `user-decision-log.py` | Append each answered question (every option's label and description, the chosen label, notes) to a git-excluded `USER-DECISIONS.jsonl` at the main checkout's root |
| `PostToolUse` Write/Edit/MultiEdit | `touched-paths.py` | Record which files the session touched, so the capture nudge can offer the right `--proj` |
| `PostToolBatch` | `publish-after-failed-edit-note.py` | Say so when a commit, push or PR ran after a file edit of the same message failed, or after a shell call of it a hook refused |
| `Stop` | `self-improve-gate.py` | Detect learning signals in the turn; nudge the capture skill |
| `PostToolUse` (all tools) | `context-watcher.py` | Request the pre-compaction checkpoint mid-turn, as additionalContext, so a long turn cannot pass the save point unasked |
| `Stop` | `context-watcher.py` | Measure context from transcript usage; at the limit, request a checkpoint and continue |
| `Stop` | `ci-watch-gate.py` | Opt-in (`.bitranox-ci-watch-gate`): block a turn ending with an unchecked push, max 3 |
| `Stop` | `decision-review-nudge.py` | Once work has concluded (a met `/goal`, else an opened PR), block once to ask which decisions are still unsettled |
| `Stop` | `user-decision-log.py` | Append each remark the user typed while rejecting a plan (ExitPlanMode), read from the transcript, to the same `USER-DECISIONS.jsonl` |
| `SubagentStart` | `subagent-brief.py` | Tell a subagent how its output reaches anyone: a Write refused by filename, a named agent reporting only through SendMessage |
| `SubagentStop` | `subagent-capture.py` | Scan the subagent's own transcript for learning signals and queue the hits for the main session's capture step |
| `SessionEnd` | `self-improve-audit.py` | Broad-recall scan for signals the gate missed; surfaced once next session |
| `PreCompact` | `self-improve-audit.py` | Salvage learning candidates before compaction discards the detail |
| `PostCompact` | `post-compact-nudge.py` | Record that a nap is owed; prints nothing (PostCompact delivers no context) |
| `MessageDisplay` | `backlog-rank-display.py` | On screen only, show a backlog rank's item title beside it (`[104]` becomes `[104: <title>]`), looked up in the session's and sibling repos' OPEN-WORK.md |

The gate and the audit share their signal patterns
([`self_improve_signals.py`](../plugins/bitranox/hooks/self_improve_signals.py)), so precision
tuning and the broad net never drift apart. That module also owns the config
(`~/.claude/.bitranox-memory.json`) read by every hook and skill.

## The skill layer

- **Trigger-first descriptions**: every skill's frontmatter description states WHEN it fires;
  the repo gate lints this on change.
- **The router map** ([`skill_triggers.json`](../plugins/bitranox/hooks/skill_triggers.json)) and
  **the catalog** ([skills.md](skills.md)) are both GENERATED from those descriptions
  (`build_skill_triggers.py`, `build_skill_docs.py`); pytest sync tests fail when either goes
  stale, so neither can rot.
- **The dream family** shares one core -
  [`meta-dream-tree/references/dream-core.md`](../plugins/bitranox/skills/meta-dream-tree/references/dream-core.md)
  (mode knob, capture-first, backup + manifest, dedup semantics, the routing prompt,
  verification) - while each skill carries only its scope: nap = the cwd's chain, tree = one
  whole tree, crosstree = across trees. A contract test asserts the scope markers and that the
  shared semantics exist exactly once; a parity-matrix acceptance harness (fixture builder +
  asserter with per-scope profiles) verifies each dream's behavior on a synthetic tree, including
  that a nap leaves sibling branches byte-identical.

## Trust boundaries

The memory is machine-local. `CLAUDE.local.md` and `.claude-memory/` are gitignored by default
(the `track_private` knob can opt a PRIVATE repo in); promotion and gathering scrub secrets and
PII at every boundary crossing; cross-tree sharing is always an explicit, labeled copy - trees
never link into each other.
