# checklist - edit: execution handoff offers cheap mode as the default

The handoff offers cheap mode (the default), quality mode (cheap plus four dedicated reviews of
the whole branch) and Attended, and says a plan with no `Mode:` line runs in cheap mode.

Decisions: d-20261206-2e8d4879

## RED

- [x] `skill_decisions.py show` and `show --kind rejected,removed --full` read before the edit.
- [x] Probe on the unedited handoff, opus and haiku: both tiers offer quality mode as the
      default and describe it as a review after each task; neither finds a rule for a plan
      with no `Mode:` line.

## GREEN

- [x] Probe on the edited handoff, opus and haiku: both tiers offer cheap mode first as the
      default, describe quality mode as the four dedicated reviews, and run a plan with no
      `Mode:` line in cheap mode, each with its quoted line.
- [x] `test_plan_executor_modes_text.py::test_the_plan_writing_handoff_offers_both_modes_and_attended`
      passes, and fails on the unedited handoff.

## REFACTOR

- [x] Probe gap closed: the handoff says cheap mode runs when the user names none.
- [x] Declined: a figure for "costs more" (the executor's "Dedicated Skill Reviews" section
      holds the measurement); the position of the `Mode:` line in the header.
- [x] Fix-round checks over the added lines: no prose line over 100 columns, no split code
      span; `skill_decisions.py check` 0 findings; on-invoke size 10.5k before, 10.6k after.
