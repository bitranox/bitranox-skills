# bitranox-skills

Maintainer notes for this repo. This repo is both a Claude Code plugin marketplace
(`.claude-plugin/marketplace.json`) and the single plugin it ships (`plugins/bitranox/`).

## Do not rewrite history - `master` is force-push protected

Because this repo is a published marketplace, its history must stay **append-only**. Rewriting it
(squash, `git push --force`) breaks `/plugin marketplace update` for everyone who already added the
marketplace: Claude Code keeps a clone at `~/.claude/plugins/marketplaces/bitranox-skills` and the
update is a `git pull` there, which cannot fast-forward a rewritten history - so the update silently
does nothing and existing installs stay on the old version.

Ship changes with normal additive commits and a version bump. The version lives in two files,
`plugins/bitranox/.claude-plugin/plugin.json` and `pyproject.toml`, and each release needs its own
`CHANGELOG.md` heading; the commit gate (`check_version_sync`) refuses a bump that touches only
one of the two files. Bump all three at once with the jig, which starts from the version origin
holds:

```bash
uv run plugins/bitranox/hooks/bump_version.py --part patch --changelog notes.md
```

`notes.md` holds the new section's body (`### Fixed` and its bullets); `--to <version>` sets an
exact version, and `--help` lists the rest.

`master` enforces this with GitHub branch protection: `allow_force_pushes: false`,
`allow_deletions: false`, `enforce_admins: true` (normal additive pushes stay free, no PR or
status-check requirement). Re-apply if it is ever cleared:

```bash
echo '{"required_status_checks":null,"enforce_admins":true,"required_pull_request_reviews":null,"restrictions":null,"allow_force_pushes":false,"allow_deletions":false}' \
  | gh api -X PUT repos/bitranox/bitranox-skills/branches/master/protection --input -
```

If a clone ever diverges (e.g. after an old force-push), recover by re-cloning, not merging:
`git reset --hard origin/master` in the marketplace clone then re-extract the version dir, or have
the user run `/plugin marketplace remove bitranox-skills` then
`/plugin marketplace add bitranox/bitranox-skills`.

## Authoring hooks and bundled scripts: keep them cross-platform

Any script this plugin ships (a hook command, `run-python.sh`, a skill's `scripts/`, a `.py`/`.js`
helper) runs on user machines that may be Windows. Author every such script so a Windows install
does not silently break it. These rules are enforced/encoded by `.gitattributes` and
`hooks/run-python.sh`; keep them intact and apply the same pattern to any new script.

- **LF line endings, always.** `.gitattributes` pins `*.sh`/`*.py`/`*.json` to `eol=lf`. A CRLF
  `.sh` makes Git Bash on Windows fail (`cannot execute: required file not found` / `$'\r':
  command not found`), which silently disables a hook. Never remove those `.gitattributes` rules;
  `git add --renormalize .` after touching them.
- **Force UTF-8 in launched interpreters.** A non-UTF-8 Windows locale (e.g. German cp1252)
  corrupts IO. The shim exports `PYTHONUTF8=1` and `PYTHONIOENCODING=utf-8`; Python code opens
  files with explicit `encoding="utf-8"`.
- **No portable interpreter name.** On Windows `python3` is usually the Microsoft Store stub
  (exits non-zero), `python` may be Python 2, `py -3` is Windows-only. Launch Python through
  `run-python.sh`, which probes `python3 -> python -> python3.15 -> python3.14 -> py -3.15 ->
  py -3.14 -> py -3`, takes the first one that is Python 3.14 or newer (the plugin's floor; the
  versioned names find a 3.14 installed beside an older distro `python3`), and `cygpath`-converts
  the script path (only the script path: a later argument is the script's own business). Do not
  change that probe order, the version floor or the path conversion.
- **Git Bash is the supported Windows shell.** Cygwin is accepted best-effort (untested); WSL
  reports `Linux` to `uname` and cannot be told apart from it. The shim guards `uname -s` and skips
  loudly to stderr under any other shell. A hook must never wedge a turn: every hooks.json command
  launches the shim with `--hook`, under which every failure path exits 0 (a CLI call without
  `--hook` gets exit 2 instead - could not run, the plugin-wide code - so a mistyped path in a gate
  is loud; `BITRANOX_RUN_PYTHON_STRICT=1` makes a hook launch loud too, with exit 3, never the
  block code). Python is started on a small
  `-c` bootstrap rather than on the script, because python's own "can't open file" exit is 2, the
  block code: a script that vanishes or cannot be opened degrades instead. The one registration
  that is not a command, PreToolUse's `mcp_tool` handler, calls the resident hook server, which the
  plugin's `.mcp.json` starts through `hooks/hook-server` (`hook-server.cmd` on Windows, found
  through PATHEXT). That launcher runs the shim WITHOUT `--hook`: a server that cannot start gives
  each call a non-blocking hook error and the call runs, so the loud exit only names the cause.
- **A new hook is an entry in `hooks/dispatch.json` under its event**, with `when` naming the tools
  it runs on, never a new group in hooks.json: a new group starts its own interpreter again, and
  `test_an_event_with_two_or_more_scripts_has_exactly_one_registration` refuses it.

When a learning here applies beyond this repo (it usually does), it also belongs in the shared
`meta-skill-writer` skill's `references/bundled-scripts.md` ("Bundled scripts and hooks: keep
them cross-platform").

## A skill that also ships from its own tool repo has a twin to keep in sync

Some skills exist twice: here, and in the repo of the tool they document. The map is
`MIRRORED_SKILLS` in `hooks/mirrored_skills.py` (read by `repo-gate.py` and the SKILL.md edit
guard), and `repo-gate.py --mirrors` prints the live list with a verdict per
pair, so ask it rather than trusting a count written here (it also reports a twin the map does NOT
list, which is how one was found after going unchecked). Both copies are installed by real users, so drift is
not cosmetic - and it goes both ways. A marketplace edit that is never mirrored back leaves the
tool repo's own installs a release behind; a repo edit that is never mirrored forward leaves this
marketplace describing behaviour the tool no longer has. The second kind is the dangerous one: an
absence claim that has gone stale ("it refuses to do X") does not merely fail to help, it steers an
agent away from something that now works.

The comparison is the whole skill DIRECTORY, not just `SKILL.md`: several pairs ship `references/`
and `scripts/`, and comparing one file let three changed files sit unreported under an "in sync"
verdict. `.skillwriter/` and `__pycache__` are excluded - neither side ships them to the other.

Three differences are by convention and are never drift, and all three are scoped to `SKILL.md`:
the `name:` field, a trailing `(<name>)` on the H1, and the tool repo's self-install blockquote
(true there, nonsense here). The H1 text before that parenthetical must match the twin verbatim,
so an H1 renamed to the skill's own name reads as drift. Precisely, the check erases a trailing
parenthetical (no nested parentheses, whatever it holds) on EVERY line starting with `# `, which
includes a `# ` comment line inside a code block. Every other file must match byte for byte.

Which text of each side is compared depends on who asks. The audits (`--mirrors`, `--mirror-of`)
read each side at its NEWEST text, never at whatever a checkout holds: a file edited locally
(uncommitted, untracked, or committed since the fork point) comes from disk, every other file from
the published `origin` ref, so a checkout behind origin neither reports false drift nor hides real
drift. The commit and push gates read what the change SHIPS: the repo being committed at its index
on a commit and at HEAD on a push, the other repo at its published ref plus what it committed
since forking from it, so another session's half-done edit there never blocks a commit. One
exception keeps a change made to BOTH copies from deadlocking, where each side waits for the other
to commit first: a COMMIT whose text matches the other repo's uncommitted text exactly passes, with
a notice naming that repo as the one to commit next. A push never takes it, so the pair cannot be
published until both sides are committed. A marketplace commit or push also accepts the twin as
committed in any linked worktree of the tool repo (its main checkout is often another session's
tree), and a marketplace commit its uncommitted text there, each with a notice naming that
checkout. Nothing fetches; the audits, and every DRIFT message, name a repo whose `origin` was last fetched more than
7 days ago, because a stale ref is the likeliest source of a false drift.

- The commit and push gates check the twin of any mirrored skill the current change touches.
  Pre-existing drift elsewhere does not block an unrelated commit. In a tool repo, a push that
  sends only tags is not checked: a tag ships no SKILL.md to installers, and a release must push
  its tag (so PyPI serves the version) before the twin may name that version. The gate judges a
  command before it runs, so create the tag in an earlier command than the push.
- `python3 plugins/bitranox/hooks/repo-gate.py --mirrors` audits every pair, changed or not, and
  exits 1 when any pair has drifted or a twin is missing from `MIRRORED_SKILLS`, 2 when it could
  not run (outside the repo, or a crash). This is local only: the twins are sibling repos that a CI
  clone does not have, so CI cannot run it. A pair whose marketplace text matches the twin in
  another checkout of the tool repo (a linked worktree, at its newest text) reads in sync, with a
  line naming that checkout; a drifted pair names the checkout closest to the marketplace text.
- `repo-gate.py --mirror-of <tool-repo>` asks the same question from the other side, about that one
  repo's pair only. It is what a tool repo's release pipeline runs before pushing, where another
  repo's drift would be no reason to block. Safe to run anywhere: a repo with no mirrored skill, a
  machine with no marketplace checkout, and a path outside the tree all print why and pass.
  Run from a linked worktree of the tool repo, it and the commit gate judge that worktree's
  text: ownership is decided in the main checkout, which is where `MIRRORED_SKILLS` points.
  A linked worktree of the MARKETPLACE placed outside `public/` (a scratch directory) finds the
  twins through its main checkout the same way, so a commit there is still compared.
- To fix drift, regenerate the stale side from the other, re-apply the three divergences, and bump
  THAT repo's `plugin.json` - both copies ship, so both need a version the installer can see.
  A tool-repo push refused only because the matching marketplace text sits COMMITTED on a linked
  worktree's unpushed branch is not drift: the table says `UNPUSHED`, and the refusal names that
  worktree and branch and says to push it to the marketplace's master first.
  A tool-repo commit refused only because its fix sits on disk unstaged says `UNSTAGED`: `git add`
  the file in an earlier command (the gate judges a command before any of it runs), then commit.
- A twin in a bmk-managed tool repo is rewritten by that repo's own gate: `make test` runs
  `ruff format` over the fenced Python blocks of its `SKILL.md` (comment spacing, blank lines).
  So for a change to both copies, gate the twin first and mirror its FORMATTED text back into the
  marketplace before committing either side. A marketplace DRIFT message diffs against the
  checkout of the twin closest to the marketplace text - the tool repo's main checkout or a linked
  worktree, at its committed text and, on a commit, its uncommitted text too - and names that
  checkout and its differing files, so its "First lines" show what is left.

## Skill decisions are recorded per skill

Each skill keeps an append-only ledger at
`plugins/bitranox/skills/<skill>/.skillwriter/decisions.jsonl`: what was decided, why, the
evidence, and what would reopen it. It ships with the skill, since `.skillwriter/` does. Read it
with `python3 plugins/bitranox/hooks/skill_decisions.py show <skill>` and write it only with that
script's `add --from-file`; `bitranox:meta-skill-writer` (Step 0b) says when and how.

- The commit and push gates refuse a change whose shipped text no longer contains a live `rule`
  entry's anchor, printing the entry's decision, why and reopen_if. Answer with a superseding
  entry (`removed`, or a `rule` with a new anchor) that gives the reason, never by editing the
  ledger. A line deleted from a ledger is refused too: it is append-only, and a renamed skill
  answers to its old name's ledger at the fork point.
- A SKILL.md change's checklist carries `Decisions: <id>, <id>` or `Decisions: none - <reason>`,
  at the line start or in a list item (`- [x] Decisions: ...`), outside a code fence.
- The SKILL.md edit guard refuses an agent's first edit of a skill once, with that skill's
  rejected and removed decisions, unless the agent has run `show` for it. A tool-repo twin holds
  no ledger, so its edit is refused with the marketplace copy's (the checkout under `public/` when
  there is one, else the installed plugin's copy).
- `repo-gate.py --ci` checks every ledger against its skill text, and on a pull request also
  refuses a ledger line removed since the fork point.
- Hooks and jigs keep no ledger: a decision about one goes in a `Decisions` block of its module
  docstring (decision, why, evidence, reopen if), pinned by a test that fails when it is reverted.

## Every shipped Python script needs sibling tests

Any `.py` this plugin ships - a `skills/<skill>/` script OR a `hooks/` script - must have tests in a
sibling `tests/` dir: a `conftest.py` that puts the script dir on `sys.path`, and a `test_<script>.py`.
Write/extend them in the same change that adds or edits the script; a script with no test is
incomplete. For a hyphenated (non-importable) hook module, load it in `conftest.py` via
`importlib.util.spec_from_file_location` and alias it in `sys.modules` - for `hooks/`, that means
adding the stem to the `_HOOK_MODULES` map in `hooks/tests/conftest.py`, or the test cannot import
the module and collection fails.

**Run them with CI's dependency set, never a bare `pytest`.** The list lives in
`.github/workflows/ci.yml`: `pytest PyYAML lxml defusedxml ruamel.yaml httpx2 mdit_py_plugins`.
Anything less produces failures that read exactly like real defects but are artifacts of the
environment:

- without `lxml`, `validate_xml()` falls back to defusedxml, which skips an entity-declaring
  document instead of rejecting it, failing `test_validate_xml_entities_not_expanded`; without
  `defusedxml` as well it skips every XML file, failing 5 tests in `test_validate_structured_files.py`;
- without `httpx2`, `test_proxy_pool.py` fails at COLLECTION, which aborts the whole run;
- `repo-gate.py --ci`, `--pre-push` and the commit gate shell out to pytest themselves, on an
  interpreter that has the same set: the gate's own when it has the set, else the one
  `uv run --no-project --with <the CI set>` provides (with `VIRTUAL_ENV` removed), so a session
  started from another project's venv still runs the real suite. With neither, the gate exits 2
  (could not run) naming the missing packages and why uv could not help, never reporting the repo
  itself as failing;
- the commit gate runs only the tests the committed files reach (`hooks/commit_suite.py` picks
  them), a push from Claude Code runs all of `hooks/tests`, and `githooks/pre-push` runs the whole
  suite. A gate that has not finished after 540 s refuses the commit or push. For a push, run
  `bash githooks/pre-push < /dev/null` by hand: a push within the hour reuses its verdict. A commit
  reads no verdict: retry it when the machine is less busy.

```bash
env -u VIRTUAL_ENV uv run --with pytest --with PyYAML --with lxml --with defusedxml \
  --with ruamel.yaml --with httpx2 --with mdit_py_plugins python -m pytest plugins/bitranox/hooks/tests/ -q
```

Before believing any failure here, check the dependency set first, then confirm it is pre-existing
by stashing your change and re-running.

## Enable the pre-push hook once per clone

```bash
git config core.hooksPath githooks
```

`githooks/pre-push` runs `repo-gate.py --pre-push`: the maintainer check set plus the whole-repo
pytest CI runs, and, where `claude` is on PATH, `claude plugin validate` and `claude plugin test` for
the TypeScript mod (CI has no `claude`, so this is the only place `register.test.ts` runs; without
it the check is skipped with a printed reason). Enable it in every clone you push from, because the
check that catches a stale generated artifact is only as good as the moment it fires.

The PreToolUse `repo-gate` already gates `git commit` and `git push`, but it is a Claude Code hook,
so it cannot fire when git runs from a terminal, an IDE, or a script. That blind spot is exactly
one habit wide and a stale `docs/skills.md` shipped through it twice, in 5.166.0 and 5.166.1, each
time missing a skill the README count then contradicted. A git-level hook has the property the
PreToolUse one cannot: git runs it for every push whatever invoked it.

On Windows the hook first makes sure symbolic links are allowed, because the suite creates them: with
Developer Mode off it runs `skills/meta-self-improve/windows_symlinks.py ensure`, which turns it on
through one UAC prompt, and it stops the push when that is declined.

Two things make it silently do nothing, both of which have bitten:

- **A non-executable hook is skipped by git without a word.** `core.fileMode` is `false` in this
  repo, so a working-tree `chmod +x` is not recorded; the index mode is what a fresh clone gets.
  Verify with `git ls-files -s githooks/pre-push` showing `100755`, and note that a clone still
  needs its own `chmod +x` only if it turned `core.fileMode` off before checkout.
- **An inherited `VIRTUAL_ENV` picks the wrong interpreter**, which is how the gate once reported
  the CI dependencies missing while sitting in an unrelated project's venv. The hook unsets it and
  prefers `uv`, taking the dependency list from `repo-gate.py --print-test-deps` so it cannot drift
  from `ci.yml`.

A green run is not repeated for the same state. On a clean tree the hook records its verdict in the
worktree's git dir (`repo-gate-verdict.json`), keyed by HEAD, origin/master, the interpreter and its
installed packages, `claude --version`, the security denylist and each mirror twin's commits; a
push within an hour whose key matches prints `reusing the green verdict` and skips the suite. So
gate by hand with `bash githooks/pre-push < /dev/null` (the same mode and dependency set), then
push. `REPO_GATE_NO_REUSE=1` forces a re-run; a red run deletes the verdict.

`git push --no-verify` bypasses it for a genuine emergency. A push that only deletes remote refs
(`git push origin --delete <branch>`) ships no tree, so the hook skips the gate for it.
