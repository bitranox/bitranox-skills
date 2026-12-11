# skill-writer checklist - coding-python-consistency (2026-12-11, contribs)

- [x] Change: "Inputs for the generic review" gains a grep for sibling paths that do the same
      job (error wrapping, cleanup, path identity) and says the pair is often a hit in one
      sibling and none in the other, so the reader opens the siblings.
- [x] Entries: E151 (Python part).
- [x] Decisions: none - still no bundled script (d-20261125-f3dcd01c holds: the searches stay
      grep lines in the text; there are now four such lines).
- [x] Verified: the grep run on a planted package (writer with `except OSError` + `raise ... from`
      + `finally` + `unlink`, a tuple-form `except (ValueError, OSError)` + `os.remove`, a
      sibling writer with none, `resolve()` vs path-text comparison) lists every planted line of
      the handling side; a clean module gives 0 hits.
- [x] GREEN probe (haiku, text only): "write_csv either lacks the error mapping or uses a spelling
      the grep cannot see ... open write_csv in full"; same_target_b "most likely compares path
      text". It found that `except (OSError, ...)` tuples and `os.remove` were missed; the grep
      was widened (`except\b.*\b(OSError|...)\b`, `os\.remove\(`) and re-run on the planted
      sample.
