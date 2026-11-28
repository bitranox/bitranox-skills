# Referencing external docs

Reference page of `bitranox:meta-skill-writer`, read from its SKILL.md ("Cross-Referencing Other Skills").
SKILL.md holds the procedure; this page holds the detail it points at.

**Referencing external DOCS must be INSTALL-REACHABLE (the same rule, applied to docs).** A skill
teaching a tool or library usually points at that project's fuller docs (its `README`, a `docs/`
folder). But the skill ships ALONE - only its own directory - and a package's `README`/`docs/` are
usually STRIPPED from the installed wheel (the wheel ships `src/` + `py.typed`, not docs). So a bare
`see docs/api.md` or "the package's README" is a DANGLING pointer on any machine that installed the
skill: it resolves to nothing. This shipped for real in more than one skill. Every reference you send
a reader to must resolve FROM AN INSTALL, by one of:

- **Install-local discovery FIRST - the installed code's own truth (zero rot, no network, always the
  reader's version).** For CLI options, the skill must direct the reader/LLM to RUN `<tool> --help`
  (and `<tool> <subcommand> --help`) instead of freezing a flag list that goes stale; for the API,
  `python -c "import mod; help(mod)"` / docstrings. When a command's flags or an API signature are in
  question, running `--help`/`help()` beats reading any doc - it is the authoritative, always-current
  source. Author every tool/library skill this way: do NOT enumerate every flag in the SKILL.md when
  `--help` covers it - point the reader at `--help` and keep the body to the judgment `--help` cannot
  give.
- **For narrative docs not in `--help`, link the LATEST docs (the default branch).** Tools here are
  installed/updated via `uv`/`uvx`, so the reader is normally on the latest release and latest docs
  match: `https://github.com/<owner>/<repo>/blob/<default-branch>/docs/x.md` (use the repo's real
  default branch - `master` or `main`; `blob/HEAD/...` is branch-name-agnostic and survives a
  default-branch rename). The one fragility: a deep file link 404s if that file is later renamed or
  moved - mitigate by linking the `docs/` dir or repo root when the file set is unstable. Do NOT
  hard-code a version tag as the default - it silently goes STALE as the tool moves past it. Use a
  tag-anchored URL plus a "swap `<tag>` for your installed version" hint ONLY when the skill is pinned
  to one library version or version drift would actively mislead.
- **A DISTILLED copy bundled in the skill dir** (it then ships with the skill) - use when offline use
  matters or the skill is pinned to one library version; stamp it with the source URL + version so it
  can be refreshed, and keep it distilled so drift stays bounded.
- **NEVER a bare package-local path** (`docs/api.md`, "its `docs/`") that is neither shipped in the
  skill dir nor a URL.

First make the SKILL.md SELF-SUFFICIENT for the common path, so any external reference is for the
deep minority of cases only: then a rotted link or a stale bundle degrades gracefully instead of
breaking the skill. Neither a URL (network + link-rot) nor a bundle (drift) is free - the
self-sufficient body is what makes either safe.

Verify before shipping: `grep -nE '(docs/|README|see [^ ]*\.md|its .docs.)' SKILL.md | grep -v http`
should surface only references that (a) ship as files in the skill dir (`ls` them) or (b) are
install-local `--help`/`help()`. Any remaining bare package-local path is the bug.
