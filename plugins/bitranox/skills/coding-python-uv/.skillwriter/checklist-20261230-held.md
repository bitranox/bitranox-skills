# coding-python-uv: version files, patch upgrades, shared installs, running tools, open files, which

Executed on uv 0.14.0:
- `uv run --script` with a path in `.python-version`: warning, ran 3.14; with a version number:
  passed over, ran the version `requires-python` asks for.
- Soft open-files limit 1024 in the shell, 524288 under `uv run`, 1024 with `prlimit` inside it.
- `uv python install 3.14` on a read-only install directory that holds it: `Permission denied`, rc
  2.
- `uv python find --quiet --system --no-project --managed-python`: rc 0 present, rc 2 missing.

Taken from recorded measurements, not repeated: an old uv that stays on an old patch, an old uv
that installs a pre-release, files replaced under a running tool, `shutil.which` on Windows.

Gaps declined:
- Which uv version counts as old: it depends on the Python release; the text says to update uv
  first.
- The service's own limit: the reader takes it from the service; 1024 is the example's value.
- How to read `PATHEXT`: an ordinary environment variable.

- [x] Step 0b: `skill_decisions.py show` ran in a worktree at the origin default branch before the
      first edit; no rejected or removed decision concerns this change, and `check` reports no
      finding.
- [x] RED: 7 questions on `opus` and `haiku` against the text at HEAD (2 cells). Neither tier
      found text on the path in `.python-version`, the failing install, a running service, the
      open-files limit or an elevated process; `opus` quoted NONE for four.
- [x] GREEN: the same questions on both tiers with the new text (2 cells): both tiers answer all
      seven from the new text.
- [x] Every dispatch asked for a `Skill gaps` section; each gap is closed or declined above.
- [x] Width, split code span, non-ASCII and version-history checks over the added lines: no
      finding.
- [x] The rules are the approved ones (user decision 2026-12-30); a closed gap only makes one of
      them executable.
- [x] Decisions: d-20261230-bd4b64c4, d-20261230-b2fccf8c, d-20261230-68ff6158, d-20261230-24d7c5a9, d-20261230-8a80ce01, d-20261230-c5878103, d-20261230-84ea5363
