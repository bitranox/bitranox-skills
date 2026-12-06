# checklist - edit: cheap mode is the default, quality mode is the dedicated skill reviews

The executor has two modes: cheap (the default) and quality (cheap plus four dedicated skill
reviews of the whole branch with one fix round, before the failure-modes review). No mode runs a
reviewer between tasks; the per-task review, its fix rounds, its re-reviews and the WARN items
are gone from the flow. task-reviewer-prompt.md stays as the source of the severity rubric.

Decisions: d-20261206-7d6ad2a1, d-20261206-26a231d7, d-20261206-94185371, d-20261206-3dbca6ae, d-20261206-56998c27, d-20261206-1ff82ba4, d-20261206-87370223, d-20261206-a456fc68

## RED

- [x] `skill_decisions.py show` and `show --kind rejected,removed --full` read before the first
      edit.
- [x] Probe on the unedited text, opus and haiku, "a plan arrives with no mode named - which
      mode runs, and what reviews happen after the last task?": both tiers answer quality mode
      with a review after each task, quoting "Nothing named means quality.".
- [x] The rewritten `test_plan_executor_modes_text.py` fails 4 of 18 cases on the unedited
      skill files in a detached worktree (default, no task reviewer, dedicated reviews, handoff).

## GREEN

- [x] Probe on the edited text, opus and haiku, six questions: both tiers answer cheap mode
      when nothing is named, no reviewer between tasks in either mode, final review then
      failure-modes review with one fix round each, quality mode adding the four dedicated
      reviews with one shared fix subagent in between, the partner's named mode over the plan
      header, no reviewer dispatched twice. Each answer quotes its governing line.
- [x] Quote-back check, opus at effort medium and haiku, eleven questions over SKILL.md and the
      plan-writing handoff, then six questions over the final text: every answer quoted from
      the text, none NONE.
- [x] `test_plan_executor_modes_text.py` passes, 18 cases.

## REFACTOR

- [x] Probe gaps closed: precedence of a mode the partner names over the plan header; the
      intro's one fix round per end review; the graph's fix subagent after the failure-modes
      reviewer; "send the task back" defined as a fix dispatch with the gate's output; the red
      flag on unfixed findings scoped to confirmed Critical and Important; the failure-modes
      dispatch point when the dedicated reviews leave nothing to fix; "read-only on the
      checkout" for the dedicated reviewers; task-reviewer-prompt.md named under Prompt
      Templates as not dispatched.
- [x] Declined: mapping the failure-modes ratings (High, Medium, Low) onto Critical, Important
      and Minor, and a rule for a fix round that leaves an Important finding unfixed (both
      stand as before this edit); splitting the dedicated reviews by system; a rule for a
      malformed `Mode:` line; whether Attended Mode runs the dedicated reviews.
- [x] Fix-round checks over the added lines of every edited file: no prose line over 100
      columns, no split code span, no open fence; no non-ASCII character added; the dot graph
      renders.
- [x] `skill_decisions.py check` 0 findings; on-invoke size 22.3k before, 23.3k after
      (`claude --plugin-dir plugins/bitranox plugin details bitranox`).
