# skill-writer checklist - process-agents-dispatching-parallel (queued contributions 2026-12-11)

- [x] Change: E023 - landing item 2 now covers two agents exporting different things under the
      same name in one facade or `__all__` (cannot keep both, one is renamed), with prevention in
      the briefs (assign the names, or grep the facade before choosing one).
- [x] Decisions: none - one additive rule beside the keep-both-names case; no live rule changed
- [x] Step 0b: `skill_decisions.py show process-agents-dispatching-parallel` read before the edit;
      nothing contradicts a live rule or re-proposes a rejected or removed entry.
- [x] GREEN (haiku, text-only, edited item 2): brief for two facade-adding agents -> "assign the
      geometry class name to agent 1 and the placement helper name to agent 2"; same-name conflict
      -> "I do not keep both lines ... one must be renamed, through its callers, tests and docs";
      different-name conflict -> "keep both names, then re-run the linter". Gap declined: which
      branch gets renamed is a judgement the text leaves to the integrator.
- [x] `skill_decisions.py check process-agents-dispatching-parallel` reports 0 findings.
- [x] ASCII only; added lines at most 100 columns; no history lines, no private hosts or paths.
