# checklist - edit: clean architecture as reviewer 6 of the full review

User request 2026-12-10: asked "is `coding-clean-architecture` a part of the full review skill ?",
told it is not and offered it as a stage-1 reviewer when a change touches code, the user said
"yes".

Decisions: d-20261210-d34336a7, d-20261210-16d37fd2

## Step 0b

- [x] `skill_decisions.py show coding-full-review --kind rejected,removed` read before the first
      edit: two rejected entries (documentation review inside consistency, documentation review
      in stage 1); this edit touches neither.
- [x] Live rule anchors checked: "The number is the priority when two stage 1 findings touch the
      same lines", the added-reviewers backticks and "Data architecture and performance judge code
      that ships" stay verbatim. "Dispatch the consistency reviewer (8) and the documentation
      reviewer (9) together" changes its numbers, so d-20261210-9607dc62 is superseded by an entry
      with the same decision and the new numbers.

## RED (text at 12.5.0), headless subject, no tools, `--setting-sources project` (no user plugins or hooks)

Scenario: a full review of a Python branch that makes the domain import an adapter row type, has a
use case return `fastapi.responses.JSONResponse`, and implements an application port's Protocol in
the domain. Q1: which reviewers run, and which one owns these three defects; Q2: say so if no
listed skill is about layering.

- [x] opus: "the skill text does not say ... No row is described as being about where code
      belongs across layers"; Q2 "None of the listed skills is described as being about
      layering".
- [x] haiku: "No skill is named as owning cross-layer placement. The closest by name is
      `bitranox:coding-data-architecture`"; Q2 "doesn't establish that any listed skill is about
      layering".

## GREEN (new text), same scenario

- [x] opus: "The owner is `bitranox:coding-clean-architecture`, row 6", runs because the change
      edits code outside tests; Q2 "Yes ... row 6 is the listed skill about where code belongs
      across layers and ports".
- [x] haiku: "The reviewer that owns all three defects is `bitranox:coding-clean-architecture`
      (row 6)", quoting "it moves code between layers and ports".
- [x] Diffed against RED both ways: every other reviewer and its run condition is still named in
      GREEN, renumbered; nothing lost.
- [x] An earlier GREEN run from the same probe directory without `--setting-sources project` is
      void: the user's Stop hook turned it into a memory capture, and `.remember/` notes the RED
      run had left there were fed into it. Both moved aside; the re-run wrote nothing.
- [x] test_full_review_skill_text.py on the new text: 18 passed. Copied onto the 12.5.0 tree:
      7 failed, 11 passed (the table order, the code-only condition for architecture, the stage 2
      numbers, the documentation section heading (10), and the proposal naming layering).

## REFACTOR

- [x] The requesting skill's full-review option now names "layering (clean architecture)" among
      the reviewers, so the proposal the user sees matches the table.
- [x] The companion sentence says the architecture reviewer also routes Bash, which the router
      does and the other review skills do not.

## Checks

- [x] Size: `claude --plugin-dir plugins/bitranox plugin details bitranox` gives coding-full-review
      about 6.2k tokens on invoke, well under the 10k split point.
- [x] No line over 100 columns outside the table, the front matter and the two long plugin paths.
- [x] ASCII only.
