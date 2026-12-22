# skill-writer checklist - meta-context-watcher (2026-12-22, backlogview, backlogcheck, prwatch)

Decisions: d-20261222-eff218ae, d-20261222-2f4e806d

- [x] Step 0b: `show --kind rejected,removed --full` read; nothing rejected is adopted.
- [x] RED, opus and haiku, three questions (what is open in three sibling backlogs; are three items
      already done; may a "blocked on the maintainer" line be repeated): both tiers worked by hand
      with `backlog_list`, `git log` and `gh`.
- [x] GREEN, same questions, both tiers: the first runs `backlogview` over the three files, the
      second runs `backlogcheck` and then the history searches, the third reads
      `references/stale-pr-verdict.md` first. The hand checks of the RED arm are all still there.
- [x] Gaps closed: where `<plugin>` is, that several files can be given, and which source decides
      when the script and the last segment disagree (point 2).
- [x] Re-probe of the two touched questions on the final text, both tiers: right first step in all
      four. Remaining gaps, each decided:
      - the reference page's commands are not in SKILL.md: declined, SKILL.md sends the reader to
        `references/stale-pr-verdict.md`, which holds them.
      - no category for waiting on a third party, no merged ranking over several repos: declined,
        judgement the skill leaves open; ranks are per file.
      - how to find sibling repos, no git repository in the working directory: declined, properties
        of the probe's empty directory.
      - what `backlogcheck` prints: declined, `compuse-toolbox/references/tools.md`, its section.
- [x] Every added command was run from this repo: `backlogview.py` on two files, `backlogcheck.py`
      with `--fetch` and with `--pr-repo`, `prwatch.py --once`.
- [x] Width and fence check over the added lines printed nothing.
