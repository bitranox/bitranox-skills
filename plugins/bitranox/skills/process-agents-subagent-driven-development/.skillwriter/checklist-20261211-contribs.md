# skill-writer checklist - process-agents-subagent-driven-development (contributions 2026-12-11)

- [x] Change: queued contributions triaged against the current text (SKILL.md, references/,
      implementer-prompt.md, scripts/). Applied:
  - E002: a background controller does not end its turn, on a question or `UNFINISHED:` stop
    included, while an agent it dispatched still runs (SKILL.md, Handling Implementer Status).
  - E071, E072: Lens Review lens 4 judges operator output by how the runner delivers it and runs a
    data-shape premise over the whole corpus; the lens reviewer and the brief read the memory
    index of a project other than the session's (SKILL.md, references/file-handoffs.md).
  - E193: the failure-modes rating check judges reach against the documented install and
    invocation lines; a proven-draft application is told to the final reviewer as no plan
    deviation (SKILL.md).
  - E220: after DONE the controller checks the checkout is still on the run's branch and holds the
    task's commits; the implementer commits on the branch it starts on (SKILL.md,
    implementer-prompt.md).
  - E222: the run's mode is never a skip reason for a writer skill (SKILL.md,
    implementer-prompt.md).
  - E188: never kill a process not identified first, in the reviewer read-only wording, the final
    review's instruction 5 and the implementer template's scratch paragraph.
  - E186: a finding about a capability or config effect is confirmed only by finding its consumer
    on the run path (`enforced.py`, a caller outside tests) (references/final-review.md).
  - E187: carried "kept as designed" / "owner or design call" items are put to the partner before
    a milestone closes and before the final message (references/reviewer-prompts.md).
  - E226: a fixer's "pre-existing" concern is checked against MERGE_BASE
    (references/reviewer-prompts.md).
  - E150 (narrowed): each fix commit names the review and finding ids it answers
    (references/reviewer-prompts.md); the review of fix rounds itself is the fix-diff review.
  - E212: Stale brief gains the case of an earlier milestone's fix commits under a later
    milestone's verbatim code (references/file-handoffs.md).
  - E070 (narrowed): report file name kept; the page states the measured guard (a name starting
    with `report` or `findings` is refused) and to check the file exists
    (references/file-handoffs.md).
  - E145: `task_brief.py` prints a stderr `note:` for each multi-word plan heading the task text
    names but the brief does not carry; tests added (scripts/task_brief.py,
    tests/test_task_brief.py).
- [x] Decisions: none - additive rules from queued contributions; no live rule reworded or reversed
- [x] Step 0b: `skill_decisions.py show process-agents-subagent-driven-development` read before the
      first edit; no entry contradicts a live rule or re-proposes a rejected or removed one.
- [x] Mechanism executed: the Write guard measured from a subagent in this build -
      `report-task1.md`, `report.md`, `findings_batch1.md` refused; `task-1-abcd1234-report.md`,
      `task-1-report.md`, `fix-report.md`, `task-1-abcd1234-notes.txt` written.
      `compuse-toolbox/scripts/enforced.py` exists. `task_brief.py` tests: 105 passed in the skill's
      tests dir, plus the six plan-executor and model-tier text tests in hooks/tests (198 total).
- [x] GREEN (haiku, text-only, edited excerpts): background controller with two helpers running ->
      "Do not end the turn. Poll for the two reviewer reports in short calls until both arrive";
      cheap-mode skip -> "Send the task back. The stated reason is the mode"; fixer's
      "pre-existing" crash -> "First check the line against MERGE_BASE ... it is a defect for this
      fix round". Gaps declined: no skip rule for failure-modes or data-architecture
      (implementer-prompt.md "Skip only these four" covers it); how the fix round runs (SKILL.md
      "A Fix That Does Not Hold"); a polling limit for a silent helper (owned by the backstop
      rules of process-agents-dispatching-parallel).
- [x] `skill_decisions.py check process-agents-subagent-driven-development` reports 0 findings.
- [x] ASCII only; added lines at most 100 columns; no history lines, no private hosts or paths.
- [x] Size: `plugin details` on the worktree reports about 26.1k on-invoke tokens; the SKILL.md was
      already far past 10,000 before this change, and the long additions went to references/.
