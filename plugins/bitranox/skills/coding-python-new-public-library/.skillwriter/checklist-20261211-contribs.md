# Review checklist - queued contributions, batch b02 (2026-12-11)

Change: entry E078 plus adjacent rot. Section 1 gains a paragraph: the copy inherits the
template's own skill (`skills/new-public-python-library/`, `.claude-plugin/`), which a library
without a skill deletes before the first commit, and the README body and CHANGELOG `[Unreleased]`
entries still describe the template. Section 4 no longer offers a `PYPI_API_TOKEN` secret: the
publish job refuses one, and a Trusted Publisher is the only path. Frontmatter unchanged.

- [x] Decisions: none - documents the template as it ships; no recorded decision touched
- [x] Ledger read (one rejected entry, rename-title-case-variants, not touched); `check` reports 0.
- [x] Verified on the template's origin/master: `skills/new-public-python-library/SKILL.md`,
      `.claude-plugin/plugin.json` and `marketplace.json` are tracked, plugin name
      `bitranox-template-py-lib`; `default_release_public.yml` errors with
      `PyPI API token present` when the secret exists.
- [x] False premise found (adjacent rot): section 4 said "or set the `PYPI_API_TOKEN` secret".
- [x] Width check over the added lines: no line over 100 columns, ASCII only.
- [x] GREEN, haiku text-only probe, 3 scenarios: deleted the skill directory and `.claude-plugin/`
      for a plain library, quoting "A library that ships no skill deletes the skill directory and
      `.claude-plugin/` before the first commit"; said a release will not publish while the token
      exists; named README and CHANGELOG as files to rewrite.
- [x] Probe gaps declined: sections 2 and 3 and the licence list were elided from the probe's
      excerpt and stand in the skill.
- [x] Twin `skills/new-public-python-library` updated in an uncommitted bitranox_template_py_lib
      worktree; `repo-gate.py --mirror-of` reports in sync.
