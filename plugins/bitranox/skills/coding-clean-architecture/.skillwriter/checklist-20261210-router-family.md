# checklist - new: coding-clean-architecture, the language-neutral router

User request (OPEN-WORK [86]): "das clean architecture skill überarbeiten - ein allgemeines skill das dann an python / rust / bash etc. weiterleitet, wie bereits bei anderen skills realisiert".

Decisions: d-20261210-3cd4440d, d-20261210-e0332233

## RED

- [x] Routing probe, skill listing only, opus and haiku: a Rust (T1), a Go (T2) and a
      TypeScript (T3) layering task each routed to NONE (haiku gave T3 to
      coding-data-architecture); the retry-ownership task (T6) reached coding-resilience, whose
      pointer named the Python-only skill.
- [x] The method lived only in coding-python-clean-architecture (19.4k tokens on invoke), mixed
      with Python mechanics.

## GREEN

- [x] Same routing probe with the new descriptions, opus and haiku: T1 Rust companion plus the
      router, T2 Go and T3 TypeScript the router, T4 Python companion plus router, T5 Bash
      companion plus router, T6 router plus coding-resilience.
- [x] Content probe, haiku, router text only: a Go hexagonal question, a retry-ownership
      question and a which-companion question, answered from the text with quotes.
- [x] Family text test (test_clean_architecture_skill_family_text.py): 21 pass; against origin's
      skill tree 12 of the then 17 fail.

## REFACTOR

- [x] Gap closed: the first content probe showed the Go example ("Go's `internal/`
      directories") misleads, since that rule limits importers from outside the tree only; the
      text now names one build module per layer or an import-graph check and says a visibility
      rule of that kind does not stop the domain importing an adapter beside it. Re-probe quoted
      the new sentence.
- [x] Size: 12.8k tokens on invoke after the first draft; boundaries, packaging, cross-context,
      decoupling, deployment, details and the glossary moved to
      references/boundaries-and-decoupling.md behind a pointer section; now about 9k. The
      non-negotiables moved up to body character 12.5k, inside the 20,000 a compaction keeps,
      pinned by the test.
- [x] Loss check against the old Python skill: every non-blank line is in the router or the
      Python companion except 53 deliberate generalisations (Python names taken out of neutral
      sentences, tables split into a neutral and a Python half).
