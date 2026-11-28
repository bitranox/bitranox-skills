# Review checklist: process-agents-subagent-driven-development, four section bodies to references (2026-11-28)

Change covered: the bodies of four sections moved verbatim to new reference pages, each heading
kept in SKILL.md with a stub naming when to read the page and what it holds:
Pre-Flight Plan Review (from "Check the plan's SHAPE" on) -> references/pre-flight-checks.md;
Constructing Reviewer Prompts (all bullets) -> references/reviewer-prompts.md; Final Whole-Branch
Review (from "Dispatch it to a fresh `opus` agent" on) -> references/final-review.md; File
Handoffs (all bullets) -> references/file-handoffs.md. Four rows join the Reference Files table.
One test widened to read the reference pages.

Decisions: d-20261128-8f1f794c

## Evidence

- [x] Step 0b ran: `show process-agents-subagent-driven-development` (35 entries). The rejected
      entries (headless-plan-text-findings x2, failure-modes-lens-inside-final-review) and the
      removed ones are untouched by a verbatim move; every live anchor still occurs once in the
      skill's Markdown: `skill_decisions.py check` 0 findings, run after the new pages were staged.
- [x] Lossless: every non-blank line of the old SKILL.md occurs in the new SKILL.md or a page,
      except 7 deliberate repoints ("above"/"below"/"see File Handoffs" pointed at the page that
      now holds the target, plus the failure-modes section's pointer to the plan-mandated rule).
- [x] Size: `claude --plugin-dir ./plugins/bitranox plugin details bitranox` (11.29.8 working
      tree): ~18.6k on invoke, from ~30.3k on the installed copy. Still above 10,000: the kept
      sections are read section by section by tests (When No Human Can Answer, Failure-Modes
      Review, Attended Mode, Review dispatches), cited by other skills (Model Selection,
      Concrete tiers), or used on every task (Handling Implementer Status, Red Flags,
      Rationalizations). OPEN-WORK [60] records the second pass.
- [x] Outside citations: other skills and hooks cite "File Handoffs", "Concrete tiers",
      "The session model is fixed", "Final Whole-Branch Review", "Pre-Flight Plan Review" and
      "When No Human Can Answer" by heading; every heading stays in SKILL.md.
- [x] Routing probe (text only, `claude -p --tools ''`, SKILL.md without its pages, from a dir
      with no CLAUDE.md), seven questions: opus 7/7 and haiku 7/7. The five moved topics were
      routed to the right page by the stub sentence; the two kept ones (Minor gets no fix round,
      opus at effort medium for a review) were answered inline.
- [x] Tests: test_plan_executor_no_human_mark_text.py counted pointers to "When No Human Can
      Answer" in SKILL.md only; two of the five moved to reviewer-prompts.md. Both whole-skill
      checks there now read SKILL.md plus every reference page (a window never spans two files).
      RED: mutation_arm dropping the mark before the moved pointer in reviewer-prompts.md:
      KILLED with the expected assertion. The failure-modes and model-tier tests and the skill's
      own tests: 140 passed.
- [x] Fix-round check over SKILL.md's added lines: one stub line over 100 columns, reflowed;
      the four page intro lines reflowed under 100 columns.

## Gaps declined

- A second pass to reach about 10,000 tokens would move tested, user-decided sections (When No
  Human Can Answer, Failure-Modes Review) and change their tests; the peer session that owns
  [45], a rewrite of this executor, asked for a verbatim move only. Recorded in OPEN-WORK [60].
