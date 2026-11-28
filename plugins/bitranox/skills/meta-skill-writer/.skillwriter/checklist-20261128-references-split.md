# Review checklist: meta-skill-writer, reference detail split into references/ (2026-11-28)

Change covered: eight blocks of SKILL.md, each consulted in one situation, moved verbatim into
`references/` pages, with a pointer left in SKILL.md and a row in the Reference Files table:
`bundled-scripts.md` (the four bundled-script sections), `decision-ledger.md` (Step 0b's old-base
worktree commands and the entry format), `probe-validity.md` (four RED paragraphs),
`iron-law-exceptions.md` (the two carve-outs), `fix-round-checks.md` (the width and fence script),
`skill-listing.md` (listing cut, budget drop, reading `skill_listing`), `routing-tables.md`
(upstream linking through the presence gate) and `external-docs.md`. The procedure (receipt,
Step 0b, the Iron Law, RED/GREEN/REFACTOR, the checklist) stays in SKILL.md.

Decisions: d-20261128-c1003711

## Evidence

- [x] Step 0b ran: `show meta-skill-writer --kind rejected,removed --full` and `show
      meta-skill-writer`; the split follows the live rule `lossless-split-recipe`
      (d-20261108-e41e3c35). Rule anchors are counted over every tracked `.md` of the skill
      directory (`skill_decisions.py` `corpus_text`), so verbatim moves keep every anchor.
- [x] Lossless: every non-blank line of the pre-split body (1532) exists, as a multiset, in the
      new SKILL.md or a page. 15 expected misses, each listed: 8 rows of the Reference Files table
      re-padded when the new rows widened it (cells unchanged), and 7 repoints (two crossings in
      SKILL.md to `references/bundled-scripts.md`, the `kind` sentence split between SKILL.md and
      `decision-ledger.md`, "the command exits 2" naming SKILL.md's Step 0b, and "the commit gate
      above" / "target below" in `skill-listing.md` pointing at SKILL.md). "(Step 0b)" in
      `bundled-scripts.md` stays verbatim: it is part of rule d-20261106-3b3addde's anchor, and the
      page intro names SKILL.md. Control: the same check with `probe-validity.md` withheld
      reported 50.
- [x] Each page opens with a title and an intro naming the SKILL.md section it serves. Every
      "above"/"below" left on a page points within that page (checked by grep).
- [x] Outside pointers to a moved heading repointed: repo `CLAUDE.md` and
      `meta-claude-hooks/references/authoring.md` ("Bundled scripts and hooks"). Pointers to
      "Step 0" and "Step 0b" (five skills, the repo CLAUDE.md, `skill_receipt.py`) still resolve:
      both stay in SKILL.md.
- [x] Tests that scan SKILL.md: `tests/test_release_history_finder.py` reads the finder from
      "Describe the latest release only", which stays in SKILL.md; the finder itself runs over the
      whole skill directory, pages included. `hooks/tests/test_skill_edit_guard.py` checks only that
      the file exists. No test needed extending.
- [x] Size: `claude -p --setting-sources "" --tools ""` request usage minus an empty-prompt
      baseline, calibrated on compuse-toolbox (20,901 against the recorded 20.9k): 41,048 tokens
      before, 29,521 after.
- [x] Width and fence check (the script as shipped in `references/fix-round-checks.md`) over the
      added lines printed nothing; it read 13 hunks and left the 62 pre-existing long lines alone.
- [x] Routing probe, SKILL.md alone, no tools, no setting sources, opus and haiku, ten situations
      (CRLF hook failure, withdrawing a ledger entry, a description dropped from the listing, a
      RED that passed on inherited memory, a table re-pad, a fix-round width check, a hub routing
      table, a README pointer, how a description starts, an orjson import failing the gate). Round
      1: both tiers routed all ten to the right file; gaps named `void` as unguessable from
      "withdraw", the CRLF symptom, and the stdlib fallback. Fix: those three keywords added to the
      bundled-scripts and decision-ledger rows. Round 2 on the final text: both tiers 10/10, no
      new undecided gap.
- [x] Tiers: opus and haiku, two rounds, four cells.
- [x] Deployment: frontmatter untouched; no address, host or path added.

## Gaps reported and declined

- Situation 4 (opus): `testing-skills-with-subagents.md` ("Watch for baseline contamination") and
  `probe-validity.md` both fit; both are correct first reads, and the probe-validity row names
  memory and `redcheck` explicitly.
- Situation 5 (both): SKILL.md names the carve-out and the page holds its conditions; the pointer
  sends the reader to the page, which both tiers said they would open before skipping RED.
- Situations 3 and 8 (haiku): two files seemed plausible, and the right one was picked from words
  the table already carries.
- "The detail is only in the page" (2 and 10): by design; the probe could not open pages.
