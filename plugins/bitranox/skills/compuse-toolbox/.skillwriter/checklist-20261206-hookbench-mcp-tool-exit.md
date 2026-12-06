# skill-writer checklist - compuse-toolbox (2026-12-06, hookbench row: the mcp_tool cause of exit 2)

Decisions: none - one more cause added to the hookbench row's exit-2 list, the behaviour the jig's own docstring Decisions block already records

- [x] Step 0b: `show --kind rejected,removed --full` printed three rejected entries (a code
      decisions ledger, ci_wait's CI_RC= line, gate's --name help text); none is touched here.
- [x] RED, retrieval scenario (a default hookbench run exits 2 because the new root's PreToolUse
      hook is an `mcp_tool` handler), the old row only, opus and haiku: both answered NONE for
      the cause ("The row never mentions an mcp_tool handler", haiku) and neither could say
      what to run next without guessing scenario names.
- [x] GREEN, same scenario, the new row, opus and haiku: both named the mcp_tool cause and gave
      the remedy, repeated `--scenario` naming the other scenarios. 2 tiers x 2 arms = 4 cells.
- [x] Skill gaps from GREEN, each decided:
      - "a picked scenario" read as possibly excluding a default run (both tiers): closed, the
        row now says "a scenario it runs, all by default".
      - which scenario to drop: closed, the row now says the message names scenario and handler.
      - the full scenario list, the default reps, whether `--scenario` repeats: declined, already
        in `references/tools.md`, `## `hookbench``: "The scenarios are `PreToolUse Bash`, ...
        (all of them by default; `--scenario` repeats to pick some)" (the probe saw the row only).
- [x] Quote-back on haiku after the fix: (1) "a scenario it runs, all by default, reaches an
      `mcp_tool` handler, which bash cannot start", (2) "the message names scenario and
      handler", (3) "leave that scenario out by naming the others with repeated `--scenario`".
      No new undecided gap.
- [x] The row's claim was run: `python3 scripts/hookbench.py --arm old=<installed 11.40.0 root>
      --arm new=<checkout>/plugins/bitranox --reps 3` exited 2 with "arm 'new': scenario
      'PreToolUse Bash' reaches mcp_tool plugin:bitranox:hooks/pretooluse, which hookbench
      cannot start (Claude Code runs it in its MCP client); leave the scenario out with
      --scenario"; the same run with `--scenario Stop --scenario "PostToolUse Bash"` exited 0.
- [x] The added text is inside one existing table row, in the row's own one-line form.
