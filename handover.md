# Handover - queued-contrib PR #7: open, needs a merge with master before the user's merge go (2026-12-13 12:31 CET)

## In flight (read first)

- PR #7 (branch `contribs-20261211`, worktree `.claude/worktrees/contribs-20261211`) delivers the
  user's "All 200 bitranox fixes" sweep: OPEN-WORK [32]. Both commits are pushed: `26b6f820`
  (the 204 fixes; CI passed on all four jobs) and `d37711c4` (E148 rule; pre-push gate passed, CI
  not watched yet). The PR's bump is 12.8.0, but master is now 12.9.5 (a peer shipped its own
  12.8.0), so the next step is a merge plus a re-bump, never a hand-merge of the version files.
- Five tool-repo twin branches are COMMITTED, NOT PUSHED, each at
  `<repo>/.claude/worktrees/contribs-20261211`: apps/utils/bmk, libs/lib_layered_config,
  libs/bitranox_template_py_lib, libs/lib_log_rich, apps/utils/pwshpy. Pushing or releasing them
  needs the user's go.
- Nothing runs in the background: no subagent and no background shell is live.
- Durable copy of the sweep's state (the session scratchpad will not survive a reboot):
  `.bitranox/handover-20261213/` (gitignored). `deliver/entries.jsonl` holds all 235 entries with
  their queue keys; `deliver/scratch-bNN-*/verdicts.txt` holds each verdict.

## Decided, and why

- E148 (user, 2026-12-11, "Add the rule"): the meta-skill-writer rejection d-20261115-0a37a1d3 is
  superseded by d-20261211-8c995fbe. Logged verbatim in EXECUTION-USER-REVIEW.md.
- In `shell-prefix-selfref-guard.py`, statements are now split on the raw command text: blanking
  an escaped `\ ` let a following `#` swallow the next statement. A replay over 269,097 recorded
  Bash calls gives the same 4 firings as before the fix, all of them real blocks.
- `coding-python-logging` and `coding-python-pwshpy` changes are in the PR, with their twins
  committed in the tool-repo worktrees.

## Still open (detail in OPEN-WORK.md)

- [32] finish PR #7, then close 222 queue entries, end the meta-skill-writer receipt
  (`skill_receipt.py end`), remove the ten `q-bNN-*` worktrees, and tell peer "skill A/B" the merge
  sha (it waits to edit process-test-design and the coding-python-* skills).
- [33] decide the 13 deferred entries. The E022 question is pending: the user asked to clarify
  before answering.
- [34] the 2026-12-07 dream proposals, never asked yet.

## Exact next action

In `.claude/worktrees/contribs-20261211`, run `git fetch`, then
`uv run plugins/bitranox/hooks/bump_version.py --merge` (it merges origin/master and renumbers
the version). Then re-run `build_skill_docs.py` and `build_skill_triggers.py`, gate with
`bash githooks/pre-push < /dev/null`, push, wait for CI (`ci_wait.py --ref HEAD`), and ask the
user for the merge go. In parallel, ask the user what they wanted to clarify about E022 ([33]).

## How to verify

- `gh pr view 7 --json headRefOid,mergeable` and `gh pr checks 7`
- `git -C <tool repo>/.claude/worktrees/contribs-20261211 log -1 --oneline` for each of the five
  twins
- `python3 plugins/bitranox/hooks/skill_decisions.py check meta-skill-writer` (in the PR worktree)

## Lessons for the next nap

- When a handover is overwritten by a watcher checkpoint while it holds items not yet in
  OPEN-WORK.md, they survive only in the transcript (recovered here from the Write call's input);
  reconcile into OPEN-WORK.md before every overwrite, the checkpoint included.
- When an AskUserQuestion option carries a premise about a tool's behaviour, read the code first
  (bmk `admitted_releases`): the premise hook refuses the first ask anyway.
- tooling: `repo-gate.py --mirror-of` run from a marketplace linked worktree reports DRIFT for a
  twin that was applied in a tool-repo worktree; the commit and push gates accepted it.

> Read this, then replace the first line with `# STALE - read <date>, work continued`. Do not
> delete it - if this session ends badly it is the only record of where things stood.
