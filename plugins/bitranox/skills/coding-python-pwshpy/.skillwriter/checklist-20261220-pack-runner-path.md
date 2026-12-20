# Review checklist - pack runner: PWSHPY_PACK_RUNNER names the runner file (2026-12-20)

Change: the pack section says the packed script finds its runner's own path in the environment
variable `PWSHPY_PACK_RUNNER` (absolute, as the runner was started; the elevated relaunch sets it
to the same file), not in `sys.argv[0]` (its cache copy), how to read it
(`os.environ.get("PWSHPY_PACK_RUNNER")`), and that it is absent when the runner cannot name its
file (a script piped in or read from stdin). Frontmatter unchanged. Twin: pwshpy
`skills/using-pwsh/SKILL.md` (pwshpy 1.22.0), same text (checked with a diff of the paragraph).

- [x] Decisions: none - the text documents the runner's shipped behaviour (pwshpy 1.22.0).
- [x] Ledger read (`skill_decisions.py show coding-python-pwshpy`): no entries.
- [x] Every claim checked in the pwshpy source: `pack_runner.ps1` header 91-94 and
      `GetUnresolvedProviderPathFromPSPath($PSCommandPath)` at 2943-2944 (absolute; unset when
      `$PSCommandPath` is empty, i.e. piped to Invoke-Expression); `pack_runner.sh` header 70-74
      (unset when `$0` names no file: read from stdin, or a bare name found on PATH; or when its
      folder cannot be resolved), export at 1716-1717; the elevated relaunch runs the same file
      (both headers). Behaviour proven by the branch's e2e tests (`tests/test_pack_sh_e2e.py`,
      the `.ps1` tests on vm-pydev-win; gate m1d green on Linux and Windows).
- [x] RED, old text, opus, text-only probe (bitranox:baseline-probe): Q1 where the path comes
      from, Q2 whether `sys.argv[0]` is the runner, Q3 the path after the elevated relaunch, Q4 a
      runner read from stdin: all NOT STATED.
- [x] GREEN, new text, opus: Q1-Q4 answered with verbatim quotes. Gap from GREEN: the text said
      only "the variable", not that it is an environment variable or how to read it; closed by
      naming it an environment variable and showing `os.environ.get(...)`. Re-probe of the final
      text (haiku, five questions incl. absolute/relative): all five answered correctly with
      verbatim quotes; remaining NOT STATED items (the value's Python type, normalisation beyond
      "absolute") declined as obvious or out of scope.
- [x] Gaps declined: what a script should do when the variable is absent (its own choice; the
      skill states the absence, a fallback is application policy).
- [x] Width and fence check over the added lines: no added line over 100 columns (max 97), ASCII
      only, no fence opened.
- [x] Present tense only, no version history in the skill text; no host addresses or private
      paths added.
