# Review: coding-rust-use-modern-libraries (plan 43, library router and its Rust companion)

Change: new skill. The Rust companion of `coding-use-modern-libraries`: the crate rules of
`coding-rust` (minimal crate, feature gates, forking at the edges) and a table of std items that
replace old crates, each row naming its std version or RustSec advisory.

- Decisions: d-20261216-11a80572, d-20261216-ff29a45a, d-20261216-bf4ff5c6, d-20261216-a282c4c4
- [x] Step 0b: new skill, no ledger yet.
- [x] RED test: `test_use_modern_libraries_skill_family_text.py` fails before the skills exist
      (8 failed, 2 passed); 10 passed with them.
- [x] Facts: a program using `LazyLock`, `OnceLock` and `IsTerminal` compiled and ran on rustc
      1.95.0 (printed `3 x false` into a pipe). The std documentation states "Stable since Rust
      version" 1.80.0, 1.70.0 and 1.70.0. RustSec lists `atty` as "INFO Unsound"
      (RUSTSEC-2021-0145, an unaligned read on Windows) and "INFO Unmaintained"
      (RUSTSEC-2024-0375).
- [x] RED probe (`coding-rust` text, opus and haiku): both named the std replacements and an
      `atty` advisory from their own knowledge, with quote NONE for each.
- [x] GREEN probe (router plus this text, opus and haiku): both decided both findings from the
      table, quoting "in std since Rust 1.70; `atty` is unmaintained (RUSTSEC-2024-0375) and
      unsound (RUSTSEC-2021-0145)" and "in std since Rust 1.80 (`LazyLock`) and 1.70 (`OnceLock`)".
- [x] Routing probe (five descriptions, opus and haiku): a Rust terminal-check question loaded
      this skill and the router; a Go dependency question did not load it. 4 of 4 cells.
- [x] On-invoke size: new skill, about 860 tokens.
- [x] ASCII only; no private names (`grep -nP '[^\x00-\x7F]' SKILL.md` printed nothing).

Gaps the probes reported, each declined:

- No line says to check the project's minimum Rust version. Both models derived that check from
  the versions in the `Why` cells; a rule of its own is outside this split, which moves rules and
  adds the sourced table.
- `LazyLock` or `OnceLock`: choosing between two std types is std documentation.
- haiku read a std version in a `Why` cell as no source. The row rule accepts it: the version is
  the checkable fact, and the family test accepts exactly "since Rust 1.N" or a RUSTSEC id.
