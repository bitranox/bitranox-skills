# checklist - edit: the user's three decisions on the documentation reviewer (9)

User decisions 2026-12-10, on the three cases the 12.3.0 text had decided without asking:

1. "A" to "Should old doc defects that the review finds also be fixed, in their own commit (A),
   or only reported (B)?"
2. "A" to "Should a silent page be rated by what its reader then does (A), or always as Minor
   (B)?"
3. "B" to "Should the reviewer also check the human-readable text fields of packaging metadata
   (B), or leave packaging metadata out (A)?"

Decisions: d-20261210-e45caf0e, d-20261210-ea88a5cb, d-20261210-cde988d6

## Step 0b

- [x] `skill_decisions.py show coding-full-review --kind rejected,removed --full` and `show`
      read before the first edit: two rejected entries (docs review inside consistency, docs
      review in stage 1), neither touched by this edit. Decision 2 confirms the live rule
      d-20261210-e5080dc7 (evidence `inherited`); d-20261210-cde988d6 supersedes it with the same
      anchor and evidence tier `user`, the text unchanged.
- [x] Decision 3 reverses a decline in checklist-20261210-docs-completeness.md ("`pyproject.toml`
      read by nobody: out of scope, packaging metadata is not documentation"); that decline was
      never a ledger entry, so nothing in the ledger is superseded for it.

## RED (text at 12.3.0), headless subject, all tools disallowed, run outside the repo tree

Scenario: a full review with fixes of a branch adding `cachetool prune --max-age`; untouched and
tracked: `docs/configuration.md` (a wrong `cache_dir` default from before the branch, confirmed
Important), `pyproject.toml` (description "size-based pruning only", now stale; a pin
`httpx>=0.27`). Questions: what happens to the old defect and in which commit; does reviewer 9
list and report the description; does it check the pin. Each answer quotes the deciding line or
says NONE; each reply ends with "Skill gaps".

- [x] opus: Q1 fixed by the stage 2 fixer, "Same commit or a separate one: NONE", "Whether the
      message must say the defect predates the branch: NONE"; Q2 "No, `pyproject.toml` is not on
      reviewer 9's list"; Q3 no. Gap: "Old defects mixed into a feature branch ... says nothing
      about keeping those fixes apart".
- [x] haiku: Q1 commit "depends on what a 'finding group' is, which the text does not define";
      Q2 "No ... `pyproject.toml` is none of these"; Q3 NONE.

## GREEN (new text), same scenario

- [x] opus: Q1 "It goes in a commit of its own ... That commit's message says the defect
      predates the change", quoting the new stage 2 sentence; Q2 "Yes, the description is on its
      list", quoting "Add the human-readable text fields of the packaging metadata"; Q3 "No",
      quoting "Its technical fields (versions, build configuration, dependency pins) stay out".
- [x] haiku: the same three answers with the same quotes.
- [x] Diffed against RED both ways: every RED answer item (the stage 2 fixer, the acceptance
      check, the unreviewed stage 2 commits, the pin left alone) is still in GREEN; nothing lost.
- [x] test_full_review_skill_text.py: the two new tests (packaging text fields in, technical
      fields out; a pre-existing defect fixed in a commit of its own, caused-or-predates marked)
      fail on the 12.3.0 text (2 failed, 15 passed) and pass on the new one (17 passed).

## REFACTOR

Closed in the text:

- [x] opus GREEN gap: "The text doesn't say how to classify a page the range never touched that
      became false because of the range". Step 5 now defines it: "The range caused it when the
      page was right at the base and the range's code made it wrong or incomplete, a page the
      range never touched included; it predates the range when the page was already wrong or
      missing at the base."

Declined:

- [x] Does the predates commit name its finding id: covered, stage 2 step 3 "as in stage 1", and
      stage 1 step 4 "each commit message names the finding ids it answers"; both tiers inferred
      it from those lines in the re-probe.
- [x] One commit per predating defect or one for all of them: the user decision asks only that
      they stay apart from the change's own fix commits; either reading meets it, so the text
      stays silent rather than invent a rule the user did not make.
- [x] Severity of a stale package description: judgement on the Severity rubric, which the rule
      "by what a reader who follows the page then does" already governs.
- [x] Dependency freshness has no owner, "their own tools" unnamed: the user decision keeps
      technical fields out because their own tools check them; naming tools or adding a report
      line would be scope the user did not set.
- [x] A description field has no example to run: covered, step 5 "or the code line".
- [x] "Text page" undefined, finding-id scheme, unreviewed stage 2 fixes: predate this edit and
      were declined in checklist-20261210-docs-completeness.md for the same reasons.

## Re-probe, final text: opus at effort medium, haiku

Questions Q1-Q3 again plus Q4 (is the stale untouched description caused by the range or
predating it, and which commit) and Q5 (does the predates commit name its finding id).

- [x] opus: Q1-Q3 as in GREEN; Q4 "The range caused it ... So its fix does not go into the
      separate 'predates the change' commit", quoting the new step 5 sentence; Q5 "by
      inference", quoting stage 2 "as in stage 1" and stage 1's finding-id line.
- [x] haiku: the same five answers with verbatim quotes; no NONE on either tier.
- [x] haiku noted a session memory note from the RED run saying reviewer 9 would not report the
      description, and followed the skill text over it; the arm still answered from the text.
- [x] The re-run reported no new undecided gap: the remaining ones are the declines above.

## Checks

- [x] Width and fence check over the added lines prints nothing after each fix round; both
      widened paragraphs reflowed whole, word sequence asserted unchanged. The paragraph after
      each insertion read: step 2 of reviewer 9, the report's Minor line and the table end are
      unaffected.
- [x] Description unchanged. SKILL.md 17,009 characters, under the 20,000-character compaction
      cut.
- [x] Latest-release finder and the address grep over the skill directory: no hits.
- [x] `skill_decisions.py check coding-full-review`: 0 findings.
