# checklist - new: coding-rust-clean-architecture, the Rust companion

User request (OPEN-WORK [86]): "das clean architecture skill überarbeiten - ein allgemeines skill das dann an python / rust / bash etc. weiterleitet, wie bereits bei anderen skills realisiert".

Decisions: d-20261210-0dc525ba, d-20261210-bcad3543, d-20261210-1bb4bd82

## RED

- [x] Routing probe, skill listing only, opus and haiku: a Rust (T1), a Go (T2) and a
      TypeScript (T3) layering task each routed to NONE (haiku gave T3 to
      coding-data-architecture); the retry-ownership task (T6) reached coding-resilience, whose
      pointer named the Python-only skill.
- [x] Text-only probe without the skill: opus knew most of it; haiku claimed the dependency
      check must walk the transitive graph and hedged on `sqlite::memory:` pools.

## GREEN

- [x] Same routing probe with the new descriptions, opus and haiku: T1 Rust companion plus the
      router, T2 Go and T3 TypeScript the router, T4 Python companion plus router, T5 Bash
      companion plus router, T6 router plus coding-resilience.
- [x] Every example built in a scratch workspace (cargo 1.95.0, edition 2024; axum 0.8.9,
      sqlx 0.8.6, tokio 1.54.1): build, test, clippy -D warnings, fmt --check all rc 0; the
      compacted excerpts were swapped into the workspace and its tests passed.
- [x] Enforcement shown RED: sqlx in the domain and axum in the application failed the
      allow-list test; cargo-deny exited 2 with error[banned], also for an indirect path through
      a new domain crate; three contract-suite mutants failed.
- [x] Haiku with the skill answered five questions from the text.

## REFACTOR

- [x] Gap closed: which crate cargo-deny's `wrappers` covers (direct parent, any depth),
      measured, then quoted back.
- [x] Gap closed: the single-crate fence test forbids the domain's own `crate::` paths.
- [x] Gap closed: the testing crate is a plain dev-dependency, no feature flag.
- [x] Left open, nothing claimed: whether a shared `sqlite::memory:` pool survives all
      connections closing, and `#[async_trait]` behind an axum State.
- [x] Opening rewritten as an Overview that sends the reader to the router (family test).
