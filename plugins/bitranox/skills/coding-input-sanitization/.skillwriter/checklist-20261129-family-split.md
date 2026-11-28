# checklist - split into a language-neutral router with Python and Rust companions

The skill was Python throughout, so a Rust reader got Python calls for every sink. It becomes a
router: language-neutral rules, a "Route by language" table, a sink table whose rule and never
columns name no Python call. The Python mechanisms move verbatim to
`coding-python-input-sanitization`; the Rust mechanisms are new in
`coding-rust-input-sanitization`, every behaviour measured.

Decisions: d-20261129-409984fe, d-20261129-9cd70dc4, d-20261129-9e076cef, d-20261129-6a0fb047

## RED

- [x] Skill decisions read first (`show --kind rejected,removed --full`): none. Three live rules;
      two anchor text that moves to the Python companion and are superseded here by `removed`
      entries and re-recorded there as `imported`; the third (stored copy read back) stays.
- [x] Text-only baseline probes WITHOUT any skill text, opus and haiku (4 cells): a Python review
      (a lax Pydantic int beside a `[0-9]` regex parser) and a Rust review (`\d` regex, `f64`
      parse, `serde_json::Value` behind a first-key proxy). Opus found the gaps but marked the
      Pydantic leniency "probably" and "unverified"; haiku listed `1_0` and whitespace as
      "may accept" guesses and wrote every Rust claim as "from memory, unverified".
- [x] Family test `test_input_sanitization_skill_family_text.py` run against the pre-split skill:
      9 failed, 3 passed (the sink-count control passes, so the test can tell the shapes apart).

## GREEN

- [x] Router built by a script that cuts the 11.29.7 text by anchors (each asserted unique) and
      moves passages verbatim; lossless check: every non-blank body line of the old skill is in
      the router or the Python companion, except the expected misses (the Python-only sink table
      rows, the "Language notes" section, the "Pydantic in Python" phrase, all now in the
      companion or the route table).
- [x] Routing probe, 10 tasks, list of 10 skill descriptions, opus and haiku (20 cells): every
      Python and Rust sanitization task loaded router plus the right companion; Go and bash tasks
      the router alone; resilience and internal-model tasks loaded neither.
- [x] Retrieval probe with router plus companion, two rounds, opus and haiku (8 cells): every
      question answered with a direct quote, 0 NONE answers in round two.
- [x] Family test: 12 passed.

## REFACTOR

- [x] Gaps from round one closed: the router said a case test "accepts" strings, the Python text
      said it refuses valid ones (router reworded); "each sink is a heading in the language
      skill" was false for Go (reworded to name Python and Rust and send other languages to
      their own library); the checklist line "`..` / absolute rejected" disagreed with the table's
      resolve-then-check rule (reworded to the table's rule).
- [x] Gap from round two closed: the router says always check the raw text, the Rust text said
      only when the string goes on (Rust text now always).
- [x] Declined: Go calls (the route table's "anything else" row is the answer, out of scope);
      numeric range and leading zeros (a domain decision; the router already says to bound
      range); DNS rebinding and redirect policy calls (client-specific; the router already says
      to block redirects to internal ranges); the 11 skills citing this one keep their pointer
      (the route table loads the companion; their lines cite generic rules the router keeps).
- [x] Width: new and reflowed lines fit 100 columns; the 6 wider lines are verbatim moved text
      (the pre-split file had 7).
- [x] `skill_decisions.py check`: 0 findings.
