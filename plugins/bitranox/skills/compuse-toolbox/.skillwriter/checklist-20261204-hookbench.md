# skill-writer checklist - compuse-toolbox (2026-12-04, new jig hookbench)

Decisions: none - a new Tools row and entry under the existing rule d-20261126-6b023d25; the jig's own choices are in its module docstring Decisions block

- [x] Step 0b: `show --kind rejected,removed --full` printed three rejected entries (a code
      decisions ledger, ci_wait's CI_RC= line, gate's --name help text); none is touched here.
- [x] RED, retrieval scenario (time a plugin's hooks, installed release against a checkout, also
      on Windows), Tools excerpt WITHOUT the row, opus and haiku: both wrote their own timing
      script. opus: "none of the table's tools fits, so I would write my own script"; haiku:
      "The Tools table has no timing tool". Both had to invent the home isolation themselves.
- [x] GREEN, same scenario, excerpt WITH the row, opus and haiku: both chose hookbench and wrote
      `--arm old=... --arm new=...` with `--scenario "PreToolUse Bash"`, `--per-script`, and
      `--bash` pointing at Git Bash on Windows. 2 tiers x 2 arms = 4 cells.
- [x] Skill gaps from GREEN, each decided:
      - arm interleaving, which home variables are redirected, the Git Bash default: closed
        already in `references/tools.md`, `## `hookbench`` (the probe saw the table only).
      - scenario names and whether a Bash call includes PostToolUse: closed, the entry now lists
        the seven scenarios and says one Bash call is its PreToolUse plus PostToolUse row.
      - exit 1 has two causes: closed, the entry names `rcs` and `leftover` in `data`.
      - script path, JSON schema in full, the statistic for "faster": declined. The skill's base
        directory resolves `scripts/`, `--json` prints the envelope, and the entry says
        `separated` shows a separation, not its cause; the decision rule is the caller's.
- [x] Every command the row adds was run: `python3 scripts/hookbench.py --arm installed=<11.36.1
      cache> --arm worktree=<checkout> --scenario "PreToolUse Bash" --scenario "PostToolUse
      Bash" --reps 3` exited 0 with 1 process per arm, ranges overlapping (88/89 ms, 75/75 ms).
- [x] The launch is plain `python3`: a probe showed a child of a `uv run` script resolves
      `python3` to uv's environment (PATH's first entry), so the row and the entry say
      `python3`, and the jig takes a launcher's venv bin dir off the hooks' PATH as well.
- [x] Tests: `tests/test_hookbench.py`, `test_skill_tools_index` (row and heading in the
      same place), toolbox-nudge's new hookbench rule and its no-clock control, and the
      runs-your-commands classification; mutation_arm battery 4 of 4 killed.
- [x] Added lines are one table row and one entry paragraph, the same one-line form as every
      other row and entry in those files.
