# skill-writer checklist - coding-python-use-modern-libraries (2026-12-14, Windows write depth)

Change: the "JSON through pydantic-core" note gains a paragraph on the OS-dependent write depth of
`pydantic_core.to_json` (98 levels on Windows, 254 on Linux, read limit 200 on both), and
`write_json` gains a stdlib `json` fallback on `Maximum serialization depth exceeded` (NaN and
infinity mapped to `null`, other types through `to_jsonable_python`), pinned by a 300-level test.

- [x] Receipt held; this agent loaded meta-skill-writer itself
- [x] Step 0b: `show --kind rejected,removed --full` and `show` read; the two live rejections
      (httpx2 status codes, Windows bare argv0) are unrelated, and the live rule
      d-20261212-c7a67529 keeps its anchors (both still found once)
- [x] Coverage: no shipped skill and no line of the open PR's diff mentions the write depth or
      the message; the edit stays outside the regions that PR changes (description, tail)
- [x] Claims measured (Linux, pydantic-core 2.50.5, the newest release on PyPI; CPython 3.10,
      3.12, 3.14t, 3.15): `to_json` writes 254 nested lists or dicts, with and without `indent`,
      and raises `PydanticSerializationError` ("Error serializing to JSON: ValueError: Maximum
      serialization depth exceeded", a `ValueError` subclass) at 255; `from_json` reads 200 and
      raises `ValueError` "recursion limit exceeded at line 1 column 202" at 201
- [x] Windows 98: inherited (a run on a Windows host with pydantic-core 2.50.5, CPython 3.10,
      3.12, 3.14, 3.15); the Windows host refused key auth here, so not re-measured. The source
      constant agrees: `RECURSION_GUARD_LIMIT` is 99 on Windows and 255 elsewhere
      (pydantic-core `src/recursion_guard.rs`), one more than the measured maximum on Linux
- [x] Adapter code extracted verbatim from SKILL.md and executed on CPython 3.10, 3.14t and 3.15:
      to_json path at 98, 150 and 254 levels; fallback path at 255 and 300 levels (fired: to_json
      raises at 255), NaN and infinity written as `null`, also inside a tuple; datetime, Decimal
      and set at 300 levels written as to_json writes them; a non-depth serialization error
      still raises; a 300-level file reads back with `json.loads` and `loads_strict` refuses it
- [x] Fallback output: byte-identical to `to_json` at 150 levels; differs only in float exponents
      (`1e-07` for `1e-7`) and non-string keys (`None` key, tuple key), hence "string-keyed"
- [x] Fallback ceiling measured on Linux by bisection: 497 and 498 levels on 3.10 and 3.11, 994 to
      996 on 3.12 to 3.15, then `RecursionError`
- [x] RED (pre-edit excerpt, headless `opus` and `haiku`, 2 cells): both said a 150-level value
      writes on Windows; opus recalled a ~255 limit with the message "Circular reference detected
      (depth exceeded)"; both listed the missing write limit and OS difference as skill gaps
- [x] GREEN (edited excerpt, `opus` and `haiku`, 4 rounds, 8 cells): both tiers give 98 on
      Windows and 254 on Linux, the exact exception and message, and say 150 levels write on
      Windows only through the fallback
- [x] Quote-back (`opus` and `haiku`, 2 rounds, 4 cells): all 9 questions answered with quotes
      found verbatim in the edited text and absent from the pre-edit text
- [x] Skill gaps from GREEN, each closed or declined:
  - write limit and OS difference, exact message, level counting, read error message, fallback
    ceiling, write-but-not-readable range, "fails only on Windows" read as the shipped code,
    "stops at" vs "writes", NaN inside a tuple, same text for non-string keys, measured
    versions - closed in the text or the code
  - a depth pre-check instead of catching the message - declined, rejected entry in the ledger
  - refusing writes deeper than 200 in `write_json` - declined: a project policy the skill does
    not decide; the text states both limits
  - Windows fallback ceiling, macOS, CPython 3.11 and 3.13 for the write limit - declined: not
    measured here; the text names where each figure was measured, and the limit is a compiled
    constant (`src/recursion_guard.rs`)
  - CI stage names, "newest pydantic-core" in CI - declined: outside the library choice; 2.50.5
    is the newest release on PyPI
- [x] Final re-run on the final text found no new undecided gap
- [x] Fix-round check over the added lines prints nothing; widest added line 100 columns; fences
      balanced; ASCII only; history finder: no hits in the added lines; no private host or path
- [x] `skill_decisions.py check coding-python-use-modern-libraries` reports 0 findings

Decisions: d-20261214-afaf93a5, d-20261214-dc8b6da8
