# Review checklist - executables: make build-exe and make release attaching them (2026-12-03)

Change: the text follows a bmk feature. A `[tool.bmk.nuitka]` table makes `make release` build
onefile executables with Nuitka and attach them to the GitHub release; `make build-exe` builds
them, or any named target, without a release. Edited: one row in the section 3 target table and a
new `### Executables` section after "Windows tests". Frontmatter unchanged.

## PLAN
- [x] Skill type: reference. Test: retrieval probes (`bitranox:baseline-probe`, text only) on an
      excerpt, RED on the pre-edit text, GREEN on the new section, re-probes after each fix round.
- [x] Ledger read (`skill_decisions.py show devops-bmk --kind rejected,removed --full` and the
      live list): no entry about executables; no rejected or removed entry touched by this change.

## RED
- [x] opus, six questions (test build of one Debian codename, the dirty-tree file name and
      caching, the table for release, the build Python, exit 2, a failed upload after the tag):
      6 of 6 NOT STATED; the probe said the excerpt "never mentions standalone executables,
      compiling, Debian or glibc targets, a Windows .exe, or uploading release assets".

## GREEN
- [x] Commands executed before probing: `bmk build-exe --list-targets` (every form, which build
      here); `make -n build-exe TARGET="linux-x86_64-debian-bookworm windows-x86_64" ARGS="--out
      DIR --human"` (expands to two `--target` flags plus the args); a real dirty-tree build of
      `linux-x86_64-debian-bookworm` on a pilot project: `<entry>-0.1.0+dirty-linux-x86_64-glibc2.36`,
      exit 0, the binary answers `--version`; `--set nuitka.python=3.14` (refused as a number),
      `--set 'nuitka.python="3.14"'` (accepted); `BMK___NUITKA__PYTHON=3.14` and quoted forms
      (refused: the environment layer makes 3.14 a number and keeps quotes literally).
- [x] The skill's `+dirty` example uses glibc 2.41 while the probe asks about 2.36, so a correct
      answer is derived, not echoed.
- [x] Round 1, opus and haiku, same six questions: 6 of 6 correct on both, each with a quote.
      Gaps closed: a test build without the table; the glibc in the name is the build
      container's; where `[windows]` is configured (now points at the Windows tests' keys); where
      `nuitka.python` is set; that one failed target stops the release.
- [x] Round 2, haiku, the six questions plus "build on Python 3.10 for one run" and "no table, a
      second console script": 8 of 8 correct. Gaps closed: the classifier rule holds for test
      builds without the table; the one-run override (config or quoted `--set`; the environment
      variable cannot carry a version, stated).

## REFACTOR
- [x] Declined: the target base in the file name (the examples show the form, and both tiers
      derived it); whether to delete the tag before re-running release (it is left alone:
      `_release.py` prints "Tag ... already exists locally" and continues, and
      `test_a_failed_upload_fails_the_release_and_running_it_again_uploads_from_the_cache` covers
      the rerun); how release finds the test-all pass (covered by the skill's release section,
      outside the excerpt); a clean tree for a test build (the text says "from the working tree
      as it is" and how a dirty one is named); a `[windows]` host configured while no Windows
      target is listed (nothing happens, no reader action).
- [x] Width check over the added prose lines: none over 100 columns outside table rows; fences
      balanced; ASCII only; no private host, path or history wording added.
- [x] Size: the skill costs ~36.7k tokens on invoke before this change (well past the split
      threshold); this section adds under 1k. The split is its own backlog item, not this change.
- [x] Decisions: d-20261203-7ff273b8
