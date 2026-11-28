# Review checklist: coding-python-textual, routing tables split (2026-11-28)

Change covered: the 437-line examples index moved verbatim to `references/examples.md` (links
re-based by `../`), and the Styles, Events and API Reference tables, each a row-for-row copy of a
vendored index page, replaced by a name list plus a pointer to that page
(`styles/index.md` with its `grid/`, `links/` and `scrollbar_colors/` subindexes,
`events/index.md`, `api/index.md`). The gotchas and the Getting Started, Guide, Widgets, CSS Types
and How-To tables stay in SKILL.md. No vendored file changed.

Decisions: d-20261128-e073738a, d-20261128-6510b1d4

## Evidence

- [x] Step 0b ran: `show coding-python-textual --kind rejected,removed --full` and `show
      coding-python-textual` printed nothing; the skill had no ledger before this change.
- [x] Duplication measured before removing anything: every row of the SKILL.md Guide, Widgets,
      Events, API Reference and How-To tables equals a row of the matching `*/index.md` (link
      re-based to the page's directory); the Styles rows differ from `styles/index.md` and its
      subindexes only by a trailing period. CSS Types rows carry a "used by" list the index page
      lacks, so that table stays.
- [x] Lossless: every non-blank line of the old body exists in the new SKILL.md, in
      `references/examples.md`, or, for a table row, as the same row in the index page of its
      directory (padding and a trailing period ignored; table separator rows skipped, since the
      formatter re-pads them). 11 expected misses, each listed: the two intro lines repointed
      ("Tables below map ...", "In the Examples section ..."), the Styles subsection table (header
      and three rows) and its `### Subsections` heading, and the four `###` property-group
      headings, all replaced by the index list. Controls: the same check with
      `references/examples.md` withheld reported 372 missing, with `api/index.md` withheld 59.
- [x] Every relative link in SKILL.md and the page resolves on disk (0 broken). The example paths
      the new prose names exist: `styles/text_overflow.md`, `styles/grid/column_span.md`,
      `events/mouse_scroll_down.md`, `api/worker_manager.md`.
- [x] The name lists were generated from the removed rows' link text and the counts asserted
      against the index pages' row counts (46 + 6 + 6 + 7 style properties, 29 events, 49 API
      modules), so no entry was dropped.
- [x] The page opens with a title and an intro naming the SKILL.md section it serves.
- [x] Tests: the skill has no `tests/`, and no `.py` file in the repo names it; the generated
      trigger map and `docs/skills.md` that do are built from the unchanged description.
- [x] Size: `claude -p --setting-sources "" --tools ""` on haiku, request usage minus an
      empty-prompt baseline: 30,797 tokens before (the recorded figure), 9,286 after.
- [x] Width and fence check (the script from `meta-skill-writer` `references/fix-round-checks.md`,
      treating the new page as wholly added) printed nothing; pre-existing long lines left alone.
      `reformat_tables.py --check` reports both files unchanged.
- [x] Routing probe, SKILL.md alone, no tools, no setting sources, opus and haiku, twelve
      situations: a Label ellipsis (text-overflow), mouse wheel down, a TextArea theme example,
      the scrollbar thumb colour while dragged, the worker-managing module, a two-column grid
      span, a greyed-out binding, an `@on` example, the `<scalar>` type, a screen refreshing on
      resume, centring a widget, the DataTable docs. Round 1: both tiers 12/12; both named the
      missing rule for where a grouped property's page lives (opus fell back to the subindex).
      Fix: the naming sentence now says the page sits in the directory of the index that lists
      it, with `styles/grid/column_span.md` as the second example. Round 2 on the final text:
      both tiers 12/12, both now naming the grouped-property page directly, no new undecided gap.
- [x] Tiers: opus and haiku, two rounds, four cells.
- [x] Deployment: frontmatter untouched; no address, host or path added.

## Gaps reported and declined

- `-active` meaning "while dragged" and `worker` versus `worker_manager` (both tiers): the
  description column that answered these now sits one Read away on the index pages; both tiers
  still chose correctly. Recorded as d-20261128-6510b1d4.
- Which example row holds a TextArea theme or an `@on` example (both): the examples index is the
  only first file by design; the probe could not open it.
- `events/screen_resume.md` versus `guide/screens.md`, and `how-to/center-things.md` versus
  `styles/align.md` (both): both files in each pair answer the question, and both pairs come from
  tables this change left as they were.
- Whether the DataTable `text-overflow` note applies to a Label (opus): the gotcha row names
  `DataTable.add_column` and cells rendered through Rich, which already scopes it; unchanged here.
