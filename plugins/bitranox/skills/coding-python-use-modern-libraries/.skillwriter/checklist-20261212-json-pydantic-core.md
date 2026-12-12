# skill-writer checklist - coding-python-use-modern-libraries (2026-12-12, JSON through pydantic-core)

Change: the JSON row picks `pydantic_core.from_json` / `to_json` through a dependency on
`pydantic` and moves `orjson` to Avoid (no free-threaded build, no marker can tell 3.14t from
3.14, four unpatched advisories). A new Notes entry gives the dependency line, a strict parse
adapter (NaN, Infinity and overflow to infinity refused), a sorted, indented UTF-8 writer, the
exception types and the measured differences from orjson. The large-array row and recipe parse
each element with that adapter; the depth paragraph names pydantic-core's 200-level limit.

- [x] Receipt held; this agent loaded meta-skill-writer itself
- [x] Step 0b: the two live rejections (httpx2 status codes, Windows bare argv0) are unrelated
- [x] Claims executed against pydantic 2.14.4 / pydantic-core 2.50.5 on CPython 3.10 and
      free-threaded 3.14t (GIL off): the Notes code block extracted verbatim and run; `NaN`,
      `Infinity`, `1e400`, `[1, -1e400]`, a truncated object and `"\ud800"` all raise
      `ValueError`; `write_json` wrote sorted keys, indent 2, `u` as raw UTF-8 and NaN as `null`;
      `PydanticSerializationError` is a `ValueError` subclass and is raised for a lone surrogate
      in a `str`; `sorted()` over mixed key types raises `TypeError`; nesting limit 201 arrays and
      200 objects on both interpreters; orjson 3.13 writes NaN and infinity as `null`
- [x] RED (pre-edit text, headless `opus` and `haiku`, 4 questions): both picked orjson; neither
      could answer the free-threaded question, the `1e400` refusal or the dependency line, and
      haiku found no sort/indent write recipe
- [x] GREEN (edited text, same questions, both tiers): both picked pydantic-core through
      `pydantic`, used the adapter for NaN, Infinity and `1e400`, wrote the sorted indent-2
      writer, and quoted the free-threaded reason
- [x] Skill gaps from GREEN, each closed or declined:
  - no pydantic version floor - closed: `"pydantic>=2.14.4"` and the measured pin
  - `_sorted` raises `TypeError` on mixed keys, outside "every error is a ValueError" - closed
  - writer silently turns NaN into `null` - closed: stated, with "check the data first"
  - lone surrogate on write - closed after measuring (`PydanticSerializationError`)
  - free-threaded wheel claim unverified - closed: the PyPI wheel list (cp314t, cp315t) is named
  - Python 3.10 vs the skill's ">=3.11 for new projects" - declined: a project floor the
    question imposed, not a JSON matter; the adapter was run on 3.10
  - `OSError` from `write_bytes`, `RecursionError` in `_sorted` - declined: ordinary file I/O,
    and `_sorted` only sees data pydantic-core can write (200 levels)
  - stdlib `json` vs "reach for stdlib" in Notes - declined: unchanged text the edit does not
    touch; the table rules stdlib out only for hot paths
- [x] Quote-back re-probe (both tiers) on the four touched points quoted the governing lines
- [x] Width check over the added lines (table rows aside) prints nothing; fences balanced
- [x] History-phrase finder over the added lines: no hit beyond the table row's version-free text
- [x] ASCII only

Decisions: d-20261212-ece79e5b
