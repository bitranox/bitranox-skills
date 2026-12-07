# checklist - edit: reach rates plan-mandated defects, Critical defined, throwaway instance

Three questions a report-only `bitranox:coding-full-review` run raised, each settled by a user
decision 2026-12-07: "Reach decides (Recommended)", "Define it in one line (Recommended)",
"Throwaway it starts (Recommended)".

Decisions: d-20261207-033bc3a2, d-20261207-bd6e6bbf, d-20261207-634ef2f1

## RED (text at 12.2.1)

- [x] `skill_decisions.py show <skill> --kind rejected,removed --full` read; no entry is reversed.
- [x] Probe, four questions with quote-back (final-review.md and reviewer-prompts.md in full),
      opus and haiku. Q1 (plan-mandated test that asserts nothing, reached only by a millisecond
      race): both filed Important and reported the plan-mandated and reach rules conflicting.
      Q2 (what makes a defect Critical): NONE on both. Q3 (which database instance, may it be a
      shared one, who starts it, where it lives): NONE on both. Q4 (no server can be started):
      NONE on both.

## GREEN

- [x] Same probe on the new text, opus and haiku: Q1 Minor, labeled plan-mandated, quoting "its
      reach decides, as for any defect"; Q2 quotes "Critical is an Important defect that loses
      or corrupts data"; Q3 quotes "Run them against a throwaway instance you start yourself";
      Q4 quotes "if you cannot start one, report the check as not made, with the reason."
- [x] Tests: test_plan_executor_modes_text.py gains three tests (reach rates a plan-mandated
      defect, Critical's definition and handling, the throwaway instance); all three fail on the
      12.2.1 text and pass on the new one (77 passed with the other executor text tests).

## REFACTOR

- [x] GREEN gap closed (both tiers): the rubric's first paragraph lists "tests that assert
      nothing" as Important and did not say reach can lower it; the reach paragraph now opens
      "reach lowers any kind listed as Important above". Re-probe on the final text, opus and
      haiku, below.
- [x] Declined, covered: routing of a plan-mandated finding after rating; reviewer-prompts.md
      "A finding labeled plan-mandated ... is decided by what its FIX changes" governs every one.
- [x] Declined, covered: Critical against Important overlap; Critical "is an Important defect",
      so a defect that fits both is Critical, with the same handling.
- [x] Declined, covered: an instance someone else started; the text says "you start yourself".
- [x] Declined, covered: network for pulling a container image; reviewer-prompts.md puts who may
      reach a network in the plan's Global Constraints.
- [x] Declined, reviewer judgement: how to provision a given database, list the existing writers,
      and time the two writers so they overlap; container storage (the container is removed).
- [x] Declined, not ruled by the user and left unstated: an instance on another host or a hosted
      sandbox, and whether a check reported not made changes the verdict.
- [x] Re-probe on the final text, opus and haiku: all four answers as in GREEN, quoting the same
      sentences. Its new gaps are covered: "which governs" for tests that assert nothing (the
      reach paragraph's "reach lowers any kind listed as Important above"), a Critical entry-point
      break reached only exotically (it breaks it "for every caller", so it is not exotic), and
      a shared development database ("never a shared ... one"). haiku reported injected memory
      notes with an older answer and answered from the text.
- [x] Width check over the added prose lines: nothing over 100 columns; all ASCII.
