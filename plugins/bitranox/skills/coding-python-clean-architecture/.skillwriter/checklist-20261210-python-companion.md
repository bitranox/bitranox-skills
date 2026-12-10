# checklist - edit: coding-python-clean-architecture becomes the Python companion

User request (OPEN-WORK [86]): "das clean architecture skill überarbeiten - ein allgemeines skill das dann an python / rust / bash etc. weiterleitet, wie bereits bei anderen skills realisiert".

Decisions: d-20261210-f588dfdb

## RED

- [x] `skill_decisions.py show coding-python-clean-architecture` read first: the live rules
      (python floor, below-floor guidance, root_packages for a submodule ban) keep their
      anchors, checked by the add command.
- [x] Routing probe, skill listing only, opus and haiku: a Rust (T1), a Go (T2) and a
      TypeScript (T3) layering task each routed to NONE (haiku gave T3 to
      coding-data-architecture); the retry-ownership task (T6) reached coding-resilience, whose
      pointer named the Python-only skill.

## GREEN

- [x] Same routing probe with the new descriptions, opus and haiku: T1 Rust companion plus the
      router, T2 Go and T3 TypeScript the router, T4 Python companion plus router, T5 Bash
      companion plus router, T6 router plus coding-resilience.
- [x] Description ends "Loads alongside bitranox:coding-clean-architecture."; the overview
      opens by sending the reader to the router; the family test pins both.
- [x] Size: 19.4k tokens on invoke before, about 9.6k after.

## REFACTOR

- [x] Loss check: every non-blank line of the 12.4.0 body is in this companion or the router,
      except 53 deliberate generalisations; the Python rows of split tables stay here under the
      router's section names.
