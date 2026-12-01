# skill-writer checklist - coding-python-gitignore (2026-12-01, pathspec figures)

igittigitt 2.7.3 matches each path with strings instead of pathlib objects, after 2.7.0 (`is_dir=`)
and 2.7.2 (regex pre-filter). The pathspec note quoted figures measured against igittigitt 2.6.0
("12-14x faster", pure-Python "about 5x slower"), which no longer hold. The note now gives the
re-measured figures, the run they come from, and the CPython versions each fast backend has wheels
for. The twin in `libs/igittigitt/skills/python-gitignore/` carries the same paragraph
(`repo-gate.py --mirrors`: in sync).

## PLAN
- [x] Receipt issued (`skill_receipt.py start meta-skill-writer`).
- [x] Ledger read (`show --kind rejected,removed --full` and `show`): live rule d-20261130-c9c24d00
      anchors the old figure line; its `reopen_if` ("igittigitt's per-path matching gets ...
      faster") is answered by the re-measurement, carried in the superseding entry. Rejected
      d-20261126-f395b15b respected: no release-history wording, the note states current figures.
- [x] Skill type: reference. Test: retrieval questions answered by quote or NONE, plus `Skill gaps`.
- [x] Scope: the pathspec paragraph only. Frontmatter unchanged.

## Ground truth
- [x] Same harness and settings as the 2026-11-30 measurement: 105k and 422k paths from
      `find -type f`, one 810-line root `.gitignore`, Python 3.13, one pinned core, 3 interleaved
      runs. igittigitt 2.6.0 reproduced its old figures (1.33 / 5.29 s), so the runs compare.
- [x] igittigitt 2.7.3: 0.53 / 2.08 s. pathspec pure-Python 6.36 / 25.23 s (12x slower), re2
      0.10 / 0.38 s and hyperscan 0.11 / 0.45 s (4.6-5.5x faster). Identical ignored sets.
- [x] PyPI wheel tags: google-re2 cp310-cp314, hyperscan cp310-cp315 (read from the files lists).

## RED
- [x] opus `baseline-probe` given the old paragraph, asked how pathspec's speed compares for a
      400k-path stream: answered 12-14x faster and pure-Python about 5x slower, which the
      measurement above contradicts.

## GREEN
- [x] opus and haiku given the new paragraph: both answered about 5x faster and about 12x slower,
      each quoting the governing line.
- [x] Gap closed in the text: no statement tied the figures to a run (added "Both figures come
      from streaming 105k and 422k paths through one 810-line `.gitignore` on Python 3.13").
- [x] Gap closed in the text: which Python versions each fast backend installs on (added the
      wheel ranges).

## REFACTOR
- [x] Re-probe on the final paragraph, haiku, five questions (choice, factor, fallback, wheels on
      3.13, source of the figures): all five answered with verbatim quotes.
- [x] Declined: "no install command" - install lines for this tool live in the skill's install
      section; pathspec's own install is pathspec's documentation, out of scope here.
- [x] Declined: "re2 and hyperscan are not ranked" - the paragraph states one factor for both
      because they measured within 18% of each other (0.38 vs 0.45 s), both far ahead of
      igittigitt; the reader's choice turns on which one has a wheel, which the text states.
- [x] Declined: "a 400k-path workload sits between the two measured sizes" - the factor held at
      both 105k and 422k, which is what the reader needs; no further sizes were measured.
- [x] Declined: "`re2` vs `google-re2` naming" - covered in the paragraph itself:
      "`re2` (`google-re2`) or `hyperscan` package".
- [x] Declined: "wheel availability on 3.13 is inferred from a range" - "3.10 to 3.14" includes
      3.13 by definition.
- [x] Declined: "the reader's .gitignore size may differ" and "nested .gitignore files" - the
      paragraph scopes the claim to one `.gitignore` and routes nested files to igittigitt.
- [x] Width and fence check over the added lines: no added line over 100 columns, no fence.

Decisions: d-20261201-4b8b5a9d
