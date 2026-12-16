# Review: coding-use-modern-libraries (plan 43, library router and its Rust companion)

Change: new skill. A language-neutral router for library choice: the minimal purpose-specific
library, an optional heavy dependency made opt-in, forking at the edges, a route table to the
Python and the Rust companion, and a role paragraph for a language without a companion.

- Decisions: d-20261216-29faaeaf, d-20261216-18548827, d-20261216-0a9eecd8, d-20261216-0421720c, d-20261216-98ae2887
- [x] Step 0b: new skill, no ledger yet.
- [x] RED test: `test_use_modern_libraries_skill_family_text.py` fails before the skills exist
      (8 failed, 2 passed); 10 passed with them.
- [x] RED probe (`coding-rust`, the only text holding crate rules; opus and haiku): both named
      `std::io::IsTerminal`, `LazyLock` and an `atty` advisory from their own knowledge, each with
      quote NONE. Both reported the text as silent on std replacements and advisories; opus added
      that the minimal-crate wording, read literally, approves both crates.
- [x] GREEN probe (router plus Rust companion, opus and haiku): both decided both findings from
      the text, quoting "in std since Rust 1.70; `atty` is unmaintained (RUSTSEC-2024-0375) and
      unsound (RUSTSEC-2021-0145)" and "in std since Rust 1.80 (`LazyLock`) and 1.70 (`OnceLock`)".
- [x] Routing probe (five descriptions, opus and haiku): a Rust terminal-check question loaded
      this router and `coding-rust-use-modern-libraries`; a Go dependency question loaded this
      router alone. 4 of 4 cells.
- [x] On-invoke size: new skill, about 860 tokens.
- [x] ASCII only; no private names (`grep -nP '[^\x00-\x7F]' SKILL.md` printed nothing).

Gaps the probes reported, each declined:

- The description does not say what happens for a language with no companion. The body answers it
  ("**Any other language** ... has no companion"), and both models routed Go here alone.
- The Python library skill has no "Loads alongside" line, and `coding-resilience` sends library
  picks to the Python skill only. Out of scope: both skills are edited in the follow-up split.
- "std first" is stated for languages without a companion only. The Rust companion's table holds
  the std replacements, and both models decided the case from it.
