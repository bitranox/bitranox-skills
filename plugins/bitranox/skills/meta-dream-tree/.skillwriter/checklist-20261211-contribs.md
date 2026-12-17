# checklist - up-move ref guard, --no-renames, subagent link rule, bodyshrink.py

The engine's `move` now refuses an UP-move that would leave an outbound `[[ref]]` of the moved fact
pointing at a fact left below it (hooks/memory_engine.py `_stranded_outbound_after_move`); the
placement step and dream-passes say how to answer it (lift the target in the same set, or a
backticked slug). dream-core's verification contract uses `--no-renames` and tells a subagent brief
to link only up its fact's own chain, with `--check-tree` after. New script `bodyshrink.py` (listed
under Script homes) finds bodies cut by more than half against the store's git history.

Entries: E057, E108, E169.

- [x] Decisions: none - the rejected entries (ref-map-after-dropped-move and others) are not
      contradicted; the guard is the engine's, the text only describes it.

## Verified

- [x] Engine tests: 4 new up-move tests, RED with the guard disabled (2 failed), green after;
      related engine and dream test files 1501 passed.
- [x] bodyshrink.py: 10 tests, incl. a window decision pinned by
      test_a_shrink_older_than_the_window_is_not_reported and a parent-commit version shown with
      `git show`; read-only run on a real store.
- [x] `skill_decisions.py show` before, `check` after: 0 findings. Width and ASCII clean.
      on-invoke 21.3k -> 21.4k (over 10k before this change).

## GREEN probe (haiku, text-only)

- [x] Answered: the move of P is refused, lift mid-rule in the same set or backtick the slug;
      ref_map --moves for the plan; the brief's link rule and `--check-tree` after.
- [x] Fixed: whether a cited fact at the target level counts; dream-passes now says one at the
      target level or above is fine.
- [x] Declined: "or stays" in the placement step (pre-existing wording, out of scope).
