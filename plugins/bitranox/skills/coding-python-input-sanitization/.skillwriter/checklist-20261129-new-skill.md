# checklist - new Python companion of coding-input-sanitization

Holds the Python mechanisms the router no longer states: Pydantic lax mode, `re` anchoring and
`\d`, `isdigit`, the per-character case rule, `csv` strictness, `html.escape`, the URL host check,
and one heading per sink naming the Python call.

Decisions: d-20261129-7c0f0c4a, d-20261129-87e290d1

## RED

- [x] Baseline (shared with the router split, see its checklist): opus and haiku reviewed a lax
      Pydantic int beside a regex parser without any skill text; both marked the Pydantic
      leniency as a guess.

## GREEN

- [x] Text moved verbatim from coding-input-sanitization 11.29.7 by an anchor-cut script; the two
      rules it carries keep their measured evidence (ledger entries imported, each naming the
      original id).
- [x] Retrieval probe (router + this skill), 8 questions, opus and haiku, two rounds (4 cells):
      round two 0 NONE answers; every answer quoted the governing sentence.
- [x] Description 480 characters, starts "Use when", names the triggers, ends with the load-along
      line the family test requires.

## REFACTOR

- [x] Closed: the URL section named no Python call for range checks; added
      `ipaddress.ip_address` with `is_loopback`, `is_private`, `is_link_local`,
      `is_unspecified`, measured on Python 3.10, 3.11, 3.12 and 3.14 (`::ffff:127.0.0.1`
      loopback on all four; `0.0.0.0` unspecified, not loopback).
- [x] Closed: the csv bullet did not name the field limit; added, measured on 3.12 ("field larger
      than field limit (131072)", `csv.Error`).
- [x] Declined: the Q1 two fixes without a preference (both valid, moved text with its own ledger
      entry); NFC order before the case rule (out of scope); a Go section (other language).
