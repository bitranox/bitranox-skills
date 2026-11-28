# checklist - new Rust companion of coding-input-sanitization

Rust mechanisms for every rule and sink of the router: serde unknown fields, field bounds,
duplicate keys and depth, `str::parse` and `f64`, the `regex` crate's `\d`, `is_match` and `(?m)`,
UTF-8 and control characters, sqlx binding, askama escaping, `std::process::Command`, `Path` joins
and `canonicalize`, the `url` crate's host normalisation.

Decisions: d-20261129-e4a4fc38, d-20261129-4acbca58, d-20261129-c70e4576, d-20261129-1207148a, d-20261129-5011c58d, d-20261129-b91e3f36

## RED

- [x] Baseline without skill text, opus and haiku (2 cells): both found the `\d`, `inf`/`NaN` and
      duplicate-key defects but wrote each as "from memory, unverified"; neither named the
      `0.0.0.0`, `(?m)`, IPv4-mapped IPv6, dangling-symlink or `create_new` cases.

## GREEN

- [x] Every behaviour the text states was run as a test in a scratch crate before it was written:
      cargo 1.95.0, regex 1.13.2, serde 1.0.229, serde_json 1.0.154, url 2.5.9, sqlx 0.8.6,
      askama 0.14.0, on Linux (104 result lines over four runs; versions read from Cargo.lock). Path and `Command`
      results are marked Linux-only in the text.
- [x] Retrieval probe (router + this skill), 7 questions, opus and haiku, two rounds (4 cells):
      round two 0 NONE answers.

## REFACTOR

- [x] Closed after round one (each re-measured): the full list of `f64` spellings that parse;
      `--` only where the program documents it; the dangling-symlink case for a file to be
      created and `create_new`; `[::1]` and `0.0.0.0`; NUL in a path name.
- [x] Closed after round two: always check the raw float text (matching the router); "exactly
      one `Component::Normal`" with the measured failing inputs.
- [x] Declined: ImageMagick coder prefixes (program-specific); `#[serde(flatten)]` (stated as
      unmeasured in the text); DNS rebinding and the HTTP client's redirect policy (client
      choice; the text says to re-run the checks on redirects); a missing key in `Value`
      (covered by the typed-struct rule).
- [x] `skill_decisions.py check`: 0 findings. ASCII only; new lines fit 100 columns.
