# skill-writer checklist - coding-python-uv (2026-12-22, field reports)

- [x] Change: three pages: `UV_PYTHON_INSTALL_DIR` does not isolate, an offline tool install from
      a folder, learning of a newer uv, `TEMP` with a space.
- [x] Decisions: d-20261222-4ac898b2, d-20261222-794fa6c3, d-20261222-b894db92, d-20261222-f275a78a
- [x] Ledger read before the edit (`skill_decisions.py show`): no rejected or removed decision is
      reversed.
- [x] RED (headless, text only, opus and haiku, the passages before the edit): opus answered NOT
      STATED to every question; haiku too, except two questions on other passages that it
      answered from text beside the point.
- [x] GREEN (the same questions, the edited passages): both tiers answered every question with a
      direct quote; the wording changed after round 1 was probed again on both tiers.
- [x] Run on uv 0.14.0 (Linux): `uv python install` with and without `--no-bin --no-registry`
      under a fresh `HOME`; the URL-dependency refusal and `--overrides`; the marker skip of `pip
      download --platform win_amd64`; a `file://` Python mirror; `--compile-bytecode`; the three
      exit codes of `uv self update --dry-run` (an older 0.13.0 included).
- [x] Not run on Windows: the registry overwrite (read in uv's source) and the `TEMP` failure
      (the unquoted path is read in the updater's source).
- [x] Declined gaps: exact commands for ending a process tree, restoring a file or measuring a
      usual task time (general knowledge or owned by another page).
- [x] ASCII only; no added prose line over 100 columns; fences closed; no host names or private
      paths.
