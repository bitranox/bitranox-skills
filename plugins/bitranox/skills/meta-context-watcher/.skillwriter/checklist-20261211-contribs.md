# checklist - backlog tools take a repo, history-cited ranks, work-repo checkpoint, recommendations

The backlog MCP tools (`backlog_list`, `backlog_add`, `backlog_close`) take an optional `repo`
(hooks/mod_bridge.py `_repo`, hooks/mods/register.ts); `backlog_add` refuses a rank a commit
message in the repo's history cites (hooks/open_work.py `history_cited_ranks`); an origin with a
parenthetical before its colon (`USER (04:59, ...):`) parses as that origin. The skill says to pass
`repo` when the work is in another repo than the cwd's, that a planned rank cited in another line
is taken (refer to the item by position until the add returns), where a watcher checkpoint goes
when the work repo is not the cwd's, to sweep every backlog when a project finishes, and to
describe each recommended item and when it pays off.

Entries: E016, E032, E061, E062, E063, E073, E185, E191, E200, E224.

- [x] Decisions: none - no ledger rule is changed or contradicted; the live anchor "a rank a closed
      item held is still cited by its commits" (d-20261202-cfd2580b) is kept verbatim and the
      tool now enforces what it asked for by hand.

## Verified

- [x] `skill_decisions.py show meta-context-watcher` read before the first edit; `check` after:
      0 findings.
- [x] open_work.py: new tests test_add_refuses_a_rank_a_commit_message_cites,
      test_history_outside_a_repo_takes_no_rank,
      test_an_origin_with_a_parenthetical_is_still_that_origin; RED on the unfixed code (2 failed
      with the history scan and the origin regex reverted), green after. mod_bridge.py:
      test_backlog_tools_act_on_the_repo_named_by_repo, RED with `repo` ignored.
      test_open_work.py + test_mod_bridge.py: 157 passed.
- [x] `claude plugin validate plugins/bitranox` passed; `claude plugin test plugins/bitranox`:
      12 pass, 0 fail.
- [x] history_cited_ranks over this repo (2587 commits): 0.04 s.
- [x] Width over 100 columns in added prose lines: none; non-ASCII in the diff: none.
- [x] on-invoke size 19.1k at HEAD -> 19.9k (`claude --plugin-dir ... plugin details`); the skill
      was over 10k before this change, no split done here.

## GREEN probe (haiku, text-only, bitranox:baseline-probe)

- [x] Six scenarios answered from the new text: checkpoint to the work repo ("never write the cwd's
      `handover.md`"), pass `repo` on every call, refer to a planned item by position, a commit
      citing [910] blocks the rank, sweep gated lines when a project ends, describe the item and
      its payoff.
- [x] Fixed: "takes that rank the same way" read as reserved-or-refused; now "makes that rank
      taken, so the add is then refused".
- [x] Declined: how to tell a live peer's handover (already covered later in step 4), "touched"
      undefined (the gated-line patterns name what to sweep for).
