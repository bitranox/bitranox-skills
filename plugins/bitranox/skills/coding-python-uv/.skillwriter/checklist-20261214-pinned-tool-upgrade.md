# checklist - an exact pin holds an installed tool; move it with install @latest

One queued contribution: a paragraph with two bullets at the end of "Upgrading Tools" in
`07-tools-and-scripts.md`. `uv tool upgrade` on a tool installed with `pkg==X` exits 0 without
moving it; `uv tool install pkg@latest` moves it and records an unpinned requirement; a bare
install unpins but keeps the version; a failed install changes nothing and its exit code varies;
read the version after every run. The cooldown bullet's reinstall example drops a `--force` it
does not need.

Decisions: d-20261214-1f74c699, d-20261214-5e2786ec, d-20261214-c88e71d7, d-20261214-1139b5a0

## Measurement (uv 0.13.15, throwaway UV_TOOL_DIR and UV_TOOL_BIN_DIR, cowsay 6.0 and 6.1)

- [x] `uv tool install cowsay==6.0`, then `uv tool upgrade cowsay` and `uv tool upgrade --all`:
      `Nothing to upgrade` plus "hint: `cowsay` is pinned to `6.0` (installed with an exact
      version pin); reinstall with `uv tool install cowsay@latest` to upgrade to a new version.",
      rc 0, receipt `specifier = "==6.0"` kept.
- [x] `uv tool install cowsay@latest` without `--force`: `- cowsay==6.0` / `+ cowsay==6.1`, rc 0,
      receipt `requirements = [{ name = "cowsay" }]`; a later `uv tool upgrade cowsay` printed
      `Nothing to upgrade` with no hint. `uv tool install cowsay==6.0` moved it back, rc 0.
- [x] `uv tool install cowsay==99.0`: "No solution found when resolving dependencies", rc 1;
      `--no-cache --default-index` at a closed port: "Request failed after 3 retries", rc 2.
      Both left `cowsay v6.0` and the `==6.0` receipt in place. The queued claim of exit 1 holds
      only for the missing-version case.
- [x] Bare `uv tool install cowsay` over `==6.0`: "Checked 1 package", rc 0, still `cowsay v6.0`,
      receipt unpinned.
- [x] `uv tool install cowsay@latest` without `--exclude-newer` over a tool installed with
      `--exclude-newer "14 days"` dropped `exclude-newer` and `exclude-newer-span` from the
      receipt, `--force` or not, so the existing cooldown claim holds and `--force` is not needed.

## RED (pre-edit "Upgrading Tools" section, headless, text only, opus and haiku, 1 cell each)

- [x] Coverage: no shipped skill and no hunk of the open PR #7 states the pin behaviour.
- [x] Both tiers inferred from the range-constraint paragraph that `upgrade` keeps `==2.3.1`.
      Skill gaps both reported: what `@latest` records, whether a failed install keeps the old
      version, exit codes, how to read the installed version. Haiku chose a one-time `@latest`
      then a daily `upgrade` while guessing that `@latest` removes the pin.

## GREEN (edited section, same question, opus and haiku, 2 rounds, 4 cells)

- [x] Both tiers: daily `uv tool install mytool@latest`, quoting the pin sentence; version read
      with `uv tool list` before and after; any non-zero exit is a failed update; bare install
      rejected, quoting the new sentence.
- [x] Round 1 gaps closed: exit 0 on an unchanged version and the `uv tool list` line shape
      added; round 2 gap closed: `pkg vX.Y` became `pkg v<version>` (three-part versions).
- [x] RED vs GREEN diffed both ways: every RED result present in GREEN; the redeploy re-pin
      risk RED haiku raised appears in GREEN opus.
- [x] Quote-back (opus at effort medium, haiku), 5 questions each: 10 of 10 quotes verbatim in
      the new file after whitespace normalisation, 0 of 10 in the pre-edit file (control).

## REFACTOR

- [x] Declined, excerpt only: receipt path is in the cooldown section
      (`<uv tool dir>/<tool>/uv-receipt.toml`, same file); the cutoff value to repeat is in
      "A Supply-Chain Cooldown for `uvx` and `uv tool`", which the new bullet points at.
- [x] Declined, out of scope for a uv skill: systemd wiring, smoke-testing a release that installs
      but is broken, a hold mechanism after a rollback, looking up the newest release.
- [x] Declined, not measured and outside the lesson: whether `install @latest` keeps other stored
      settings such as `--prerelease allow`.
- [x] Declined (ledger d-20261214-1139b5a0): quoting the vendored `black>=24` range examples.
- [x] Fix-round check (width, fences, split code spans) over the added lines printed nothing;
      added lines ASCII only; version-history finder over the added lines found nothing.
- [x] Paragraph after the insertion is the `### Tool Environments` heading; no back-reference
      re-bound. No routing change: SKILL.md already routes `uv tool upgrade` to this file.
- [x] `skill_decisions.py check coding-python-uv`: 0 findings.
