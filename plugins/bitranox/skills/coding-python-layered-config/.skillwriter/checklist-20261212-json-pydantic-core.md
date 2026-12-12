# skill-writer checklist - coding-python-layered-config (2026-12-12, JSON via pydantic-core)

Change: the install section drops the `orjson` extra. lib_layered_config reads and writes JSON with
pydantic-core (it comes with the pydantic dependency) on every build, free-threaded included, so
there is no JSON extra; `rtoml` stays the one parser extra, for TOML on a GIL 3.14+. The twin in
lib_layered_config (`skills/python-layered-config/SKILL.md`) carries the same text.

- [x] Receipt held; this agent loaded meta-skill-writer itself
- [x] Step 0b: the one rejection (conflict_resolver with force or batch) is unrelated; no live
      rule anchors the reworded paragraph
- [x] Claims executed against the lib_layered_config change: `PydanticCoreCodec` writes the shared
      test value byte for byte as orjson 3.13.0 did (compact and indented), reads 64-bit bounds,
      wide integers as floats, and refuses NaN, `1e400`, a 5000-digit integer, lone surrogates and
      nesting past 1024 at the measured positions; its pyproject lists `pydantic>=2.14.4` and a
      bare `pydantic-core`, and no orjson in dependencies or extras
- [x] RED (pre-edit text, headless `opus` and `haiku`): both answered
      `pip install "lib_layered_config[rtoml,orjson]"` for GIL 3.14 and stdlib `json` on 3.14t
- [x] GREEN (edited text, both tiers): both answered the plain install with pydantic-core on every
      build, `[rtoml]` as a TOML-only extra and `tomli` for a plain GIL 3.14 install, quoting the
      new lines. The GREEN sessions also loaded a note the RED session's remember plugin had saved
      in the shared probe directory (stating the old answer); both named it as contradicting the
      text and did not use it, so it worked against the pass, not for it. The note was deleted
- [x] Skill gaps from GREEN, each closed or declined:
  - no speed claim about JSON parsing - declined: there is one JSON parser, nothing to compare
  - no line that `rtoml` is faster than `tomli` - declined: the paragraph names it the Rust TOML
    parser, and speed is not what decides whether to install it
  - 3.15+ with the GIL is covered only by "3.14+" - declined: "3.14+" includes 3.15
  - no explicit free-threaded install line - declined: the plain line is the first line of the
    block and the extra is the only thing the text says to leave out
- [x] Twin compared with `diff`: only the front matter differs
- [x] Width check over the added lines prints nothing; ASCII only

Decisions: d-20261212-5e3d42da
