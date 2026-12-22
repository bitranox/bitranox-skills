# skill-writer checklist - compuse-toolbox (2026-12-22, prwatch, remote_wait, backlogview, backlogcheck)

Decisions: d-20261222-dd17de24, d-20261222-a5e5322b

- [x] Step 0b: `show --kind rejected,removed --full` printed the rejected entries; none is touched.
- [x] RED, retrieval, opus and haiku, one question each on the old text: "what is open in three
      backlogs" NONE, "is this backlog item already done" NONE, "tell me when a new review arrives"
      NONE, "wait for RC= in a log on a build host" a hand-rolled loop around `fleet_ssh`.
      Controls: a local log marker gave `markerwatch`, CI on a pushed commit gave `ci_wait`.
- [x] GREEN, the same six questions, both tiers: `backlogview`, `backlogcheck`, `prwatch`,
      `remote_wait`; both controls unchanged, so no baseline result was lost. 6 questions x 2 tiers.
- [x] Gaps closed in the text: whether `backlogview` takes several files (the row shows two); what
      counts as new for `prwatch` (after the PR's last commit); whether `--marker` and
      `--fail-marker` combine (the row uses both); telling a fail marker from a deadline and a job
      that died (`data.outcome`, `timeout`); that `backlogview` reads the item's own text, not git.
- [x] Re-probe of the three touched questions on the final text, both tiers: right tool and a
      runnable command in all six. Remaining gaps, each decided:
      - thread replies, own replies, `gh` login, waits past 30 minutes (`prwatch`): declined,
        `references/tools.md` section `prwatch` ("a review, a comment, a review-thread comment",
        "Your own account is excluded in every category", "It needs `gh` logged in", `--timeout`).
      - ssh key, dropped connection against a dead host, `--new-only`, interval (`remote_wait`):
        declined, `references/tools.md` section `remote_wait` states each. SKILL.md tells the reader
        to read a tool's entry there before its first run.
      - `backlogview` exit codes, `--ref`, state words: declined, same page, section `backlogview`.
      - `backlogcheck` default root, dating, unmade lookups: declined, same page, its section.
      - gaps on the two control rows: declined, `references/tools.md` sections `markerwatch`
        (`--from start|end`, exit codes) and `ci_wait` (`--event any`, skipped runs, polling).
- [x] Every added command was run: `backlogview` on two files and on a directory with `--ref`,
      `backlogcheck` with `--fetch` and with `--pr-repo`, `prwatch --once` with and without
      `--since` (exit 1, nothing new), `remote_wait` through a stand-in ssh (marker exit 0, fail
      marker exit 1, `--new-only` on an old marker exit 1 at the deadline).
- [x] Description measured with `len()`: 1014 characters. Width and fence check over the added
      prose lines clean; `references/tools.md` keeps its one-paragraph-per-tool form.
- [x] No private host, path, key or user name in the added text; hosts are `admin@host`.
- [x] Scripts ship with tests, and their decisions are in the module docstrings.
