# skill-writer checklist - docs-write-readme (2026-12-24, new skill)

## PLAN
- [x] Receipt issued. No earlier ledger for this skill (`skill_decisions.py show` prints nothing).
- [x] Type: technique with a bundled checker. Test: one application scenario (repair a 480-line
      README of an invented package with a command line, an API, a shipped skill, two program files
      and a coverage badge) plus a quote-back over the text.
- [x] Scope: SKILL.md as the procedure, installation page and badge repair as reference pages, one
      script. `docs-write-architecture` covers architecture pages and does not disagree with it.
- [x] Prior art: a code search over public SKILL.md files gave 15 hits and no README-writing skill.
      The plugin catalogues were not searched one by one.

## RED (no skill text, opus and haiku, 2 cells)
- [x] Both offer `pip install` on the installation page (opus pipx as well), neither uses a
      cooldown, neither tells the reader to update uv first, and neither names the branch in the
      Codecov badge. Both keep installation variants, command table and API in the README.
- [x] `redcheck --corpus-cascade`: the probe directory holds no document, the marketplace repo
      matches on general words only. Neither arm quotes text that was not in its prompt.

## GREEN (opus and haiku, 2 cells per round, final text)
- [x] Both open with the reader's problem, keep the badges, install with uv only (cooldown,
      uv's own Python), move options, API and variants to subpages, describe both
      program files with a checksum check, name the branch in the Codecov badge, and report the
      wrong command, option and exit code in the shipped skill.
- [x] Discovery: 12 fresh sessions. Prompts about a README and about installation or topics load
      the skill on both models. A prompt about a Codecov badge loads it when the prompt router
      names it, and `process-debug-systematic` when the router is off.
- [x] Router replay over 8585 real prompts: 7 matches, 1 of them unrelated.

## Commands executed
- [x] Linux download block, run plainly and inside a context that ignores errors: a good checksum
      installs, with the `*` mark as well; a wrong checksum, an empty list and a file the list does
      not hold, beside another listed file or a longer name, give exit 1 and nothing is installed.
      `sha256sum --check --ignore-missing` gave exit 0 on the unlisted file.
- [x] PowerShell block, the same cases on PowerShell 7 and Windows PowerShell 5.1: same results.
- [x] Install line, `uvx` line, project block, throwaway install, `uv build` with `twine check`,
      and every `curl` and `gh` line of the badge page.
- [x] Cooldown exemption: with only the package exempt an older release was installed without an
      error; with its owner's libraries exempt as well, the latest.
- [x] Not executed: `brew upgrade` and `winget upgrade` for uv, and `apt install ./FILE.deb`.
- [x] The whole procedure ran on a real package: README 440 to 88 lines; it found a wrong exit
      code, a `sudo` line that does not find the command, undocumented public names and a missing
      option in the existing pages.

## REFACTOR
- [x] Gaps closed: working badge keeps its URL against the Codecov form; section links checked by
      the script but listed as unchecked; new page names; input file for the quick start; oldest
      glibc; same-named program file and uv tool; `sudo`; owner's libraries in the cooldown.
- [x] Declined, a limit of the scenario (no program, no old text given): workflow names, input
      formats, option meanings, old sections, signing state, plugin files, licence name. Must-hold
      rule 7 covers them: leave the claim out and report it.
- [x] Declined: CodeQL default setup badge and private vulnerability reporting (ledger).
- [x] Declined, no conflict: "never write the version" against file names that hold one; the
      download block reads the tag at run time.
- [x] Declined, no conflict: work ends with good links against links to new pages; the badge and
      link section says which ones stay broken until the merge.
- [x] GREEN against RED in both directions: the only baseline item missing is private
      vulnerability reporting, declined above.
- [x] Quote-back on the final text, 32 questions, opus and haiku: every answer is a direct quote of
      the governing text; the control question whose answer is not in the text gave NONE on both.
- [x] Checker section (how to call it, each `unchecked` reason, which lines may remain on exit 1,
      a dead ordinary link) and the checksum lines: 26 questions in five rounds on opus and haiku,
      each round on the text as it stood after the one before. Every fixed question answered with
      the governing sentence on both.
- [x] Declined, judgement the skill leaves open: the tool that opens a link, what to do behind a
      login wall, whether an address in the pages is an example, who runs the checker after a merge.
- [x] Declined, no conflict: exit 1 means a line to handle, and the list says which lines may stay.
- [x] What the checker reads and skips, the launch command, and a link only one's own network can
      reach: 7 questions in two rounds on opus and haiku, all answered with the governing sentence.
      Two gaps of the first round are closed: "every link" against the skipped links in code, and
      whether an internal page counts as good.
- [x] Declined, judgement the skill leaves open: who the readers of a private repository are, and
      how to look at a page from outside one's own network.

## Script
- [x] `scripts/check_links.py`: decisions in its docstring. Its tests and the text tests pass.
      Mutation battery over reading Markdown and the link rules: 31 changes, all caught by a
      failing test. Battery over connecting to the checked address: 7 changes, all caught.
      Battery over fetching and judging: 50 changes, 48 caught by a failing test and
      one by the time limit (an unbounded link target); it is not repeated on the script that reads
      with markdown-it-py. One is not caught: unpacking an IPv4 address in IPv6 form, which only
      older patch releases of Python need. Unchanged code green before and after.
- [x] The tests against a script without the hardening: 57 fail; against one with a hand-written
      Markdown reader: 41 fail.
- [x] The tests pass on Python 3.14 with the oldest markdown-it-py the script accepts (4.3.0) and on
      the newest. On 4.2.0 `<a href=` repeated 32 times as often takes about 280 times as long, on
      4.3.0 and 4.4.0 about 32 times.
- [x] Section names equal the anchors GitHub renders on nine real pages, none missing, none extra.
- [x] Security: https and http only, redirects included; at most a fixed number of redirects, their
      bodies unread; private addresses are not contacted, and the connection goes to the very
      addresses that were checked; the GitHub token goes to the API host over https, never along a
      redirect and never into an error text; the body read is capped in size and time; output is
      escaped; reading time grows linearly with the page; no shell.

## Python versions from `pyproject.toml` (opus and haiku, 2 cells per round)
- [x] RED, text with a fixed 3.15: both write `--python 3.15` for a project that declares 3.9 to 3.12
      and state no supported range.
- [x] GREEN: both write 3.12 (not the last classifier in the list), state "3.9 to 3.12", replace
      "3.8 or newer", stop and ask when a dependency has no build, when only `Python :: 3` is
      declared, and when `requires-python` excludes a declared version.
- [x] Install line executed with a published package that declares 3.10 to 3.15: installed on 3.15.
- [x] Gaps closed: when to ask is named in rule 3, a build that fails counts, the list form for
      versions with a gap. Declined: whether to correct `pyproject.toml` and what to offer when
      asking (the user's answer decides), a build hidden by the cooldown (part of that question).

## Quality
- [x] Description measured under 1024 characters, starts with "Use when", triggers only. The front
      matter parses with a YAML loader. About 5.5k tokens on invoke; the body is under 20,000
      characters.
- [x] Present tense, no history; the finder's one hit is a sentence about documentation that no
      longer matches its program. Example values are placeholders.
- [x] User decisions of 2026-12-24 cover the Python versions, a version that does not resolve, the
      exemption of the owner's libraries and the page names. The number of topics is a default.
Decisions: d-20261224-79e7a89f, d-20261224-0cf71b67, d-20261224-e21f1fbe, d-20261224-e7dff99b, d-20261224-d505e955, d-20261224-115eb19c, d-20261224-e624d774, d-20261224-f187b419, d-20261224-3eb7a1de, d-20261224-5cb32dc7, d-20261224-3d7eded9, d-20261224-7ba28d5c, d-20261224-9cadd820, d-20261224-a3dd036e, d-20261224-a401b834, d-20261224-01bcc135, d-20261224-60d91198
