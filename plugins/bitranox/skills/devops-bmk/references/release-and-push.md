# devops-bmk: release, push, bump and dependency floors

Part of the `devops-bmk` skill; start at its `SKILL.md`, which routes here.

- **`make ship` is `make push`, then `make test-all` when needed, then `make release`, with no
  GitHub run in between.** The push's gate (`make test`, the Windows stage included when
  `[tool.ci].os` lists Windows) and `test-all` (every declared Python) are the release gate; ship
  runs `test-all` only when the pushed content has no recorded pass (next point), and a failing
  `test-all` stops it before the tag, with the push already done: fix the defect, then run
  `make ship` again (its push gates and commits the fix). After the tag
  it waits for the `Release` workflow only when that workflow starts on the release tag (the public
  template's PyPI publish). A release workflow that runs only on `workflow_dispatch` (the private
  template's) is neither started nor waited for. ship then prints
  `No Release workflow starts on the release tag; nothing to wait for.` and ends; start that
  workflow yourself with `gh workflow run` when you want its build. `make ship ARGS=--ci`
  dispatches the `CI` workflow on the pushed branch after the push and before the tag, waits for
  that run on the pushed commit, and tags only when it passes; it needs `gh` and refuses before
  pushing anything without it. For a remote that is not on GitHub ship waits for no workflow and
  says so, and `ARGS=--ci` is refused before the push. `--ci-workflow` and `--release-workflow`
  name other workflows.
- `release` tags `v` + the version already in `pyproject.toml`, on HEAD, and refuses a dirty tree;
  it pushes the CHECKED-OUT branch (`[release] Pushing branch <branch> to <remote>`), then the
  tag, so a local release commit needs no separate push.
- **The release entry goes to the server the remote names.** github.com (or an ssh alias of it):
  through `gh`. A self-hosted Gitea: through its API, once bmk's user-layer config
  (`~/.config/bmk/config.toml` on Linux) has a table named after the host in the remote's URL
  without its port, or after the ssh alias when the URL uses one:

  ```toml
  [gitea."git.example.com"]          # ssh://git@git.example.com:2222/acme/tool.git
  api_url = "https://git.example.com/api/v1"
  token_file = "~/.credentials/gitea-token"   # one line; a token with the scope write:repository
  ```

  `api_url` is the address of the server's web page plus `/api/v1`; the ssh remote does not tell
  it.

  Never put the table into a project's `.env`: a value from there is refused. What `release` does
  for a remote that is not on GitHub (a refusal is exit 1; through `make` every failure reads 2):

  | Situation                                                                                                                                                        | Result                                                                                |
  |------------------------------------------------------------------------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------|
  | no table for the host, project without `[tool.bmk.nuitka]`                                                                                                       | branch and tag pushed, exit 0, stderr says `[release] no release entry was made: ...` |
  | no table for the host, project with `[tool.bmk.nuitka]`                                                                                                          | refused, nothing pushed                                                               |
  | the host's table cannot be used: a value from a `.env`, a `token_file` that is missing, empty or no absolute path (`~/` is fine), unusable proxy or CA variables | refused, nothing pushed                                                               |
  | no table for the host, and `[gitea]` holds something other than tables (`gitea = 5`, `api_url` directly below it)                                                | refused, nothing pushed                                                               |
  | bmk's configuration cannot be loaded (`bmk config` shows why)                                                                                                    | refused, nothing pushed                                                               |
  | the server refuses the entry or an upload (token rights, a renamed repository)                                                                                   | exit 1 with the tag already pushed: fix the cause, run `make release` again           |

  To get the entry for a tag pushed without one, add the table and run `make release` on that commit
  again: the tag stays, the missing entry is made.

  `ship` makes the same refusals before its own push. A table named after an ssh alias is used even
  when that alias leads to github.com. On GitHub, `ship` without `gh` refuses a project with a
  `[tool.bmk.nuitka]` table before its push.
- **`release` refuses content no `make test-all` run passed on**, before it pushes or tags:
  ``[release] no `make test-all` pass is recorded for this commit's content (tree <hash>)``.
  `make test` checks only the newest declared Python, so a call that exists only on newer Pythons
  passes it. A passing `test-all` on a clean work tree (`git status --porcelain` empty) records
  HEAD's TREE hash in the repository's common git dir, so the empty commit `make push` adds on a
  committed tree keeps the pass, and a pass from a linked worktree counts in the main checkout.
  A pass on a dirty tree is not recorded, and an untracked file counts as dirty unless
  `.gitignore` covers it (a new test that is not committed yet takes part in the run but is not in
  the commit). Neither is a run whose tree changed while it ran (`git status` no longer empty,
  or a commit with other content: a `uv.lock` rewritten while the version venvs were provisioned).
  `test-all` then says `passed, but not recorded for a release` on stderr with the reason, still
  exits 0, and `release` (and so `ship`, after its push) refuses that content. Commit or remove
  what made it dirty, run `make test-all` on the commit, then `make release`. The record is
  `<git common dir>/bmk/test-all-passes`, one tree hash per line (the newest 64); deleting it only
  forces `test-all` to run again.
- **When that branch push is rejected, nothing was tagged.** If someone pushed to the branch after
  your last push, `release` prints `[release] Pushing branch <branch> to <remote>`, git's
  `! [rejected] ... (fetch first)` (or `(non-fast-forward)` once you have fetched), then a
  `CalledProcessError` traceback, and exits 1 (`make` reports 2). The tag is created only after
  that push, so no tag exists locally or on the remote. Do not pull and re-run straight away:
  that tags the new tip, a commit no gate ever ran on. Decide which commit ships:
  - **The commit you tested** (it is on the remote, now behind the new tip): tag it by hand the
    way `release` does. The failed run already passed `release`'s own checks on it (version
    shape, the skill-version refusal, the clean tree and the recorded `test-all` pass all run
    before the push):
    `git tag -a v<version> -m "Release v<version>" <sha>`, `git push origin v<version>` (the tag
    push is what starts the release workflow), then
    `gh release create v<version> -t v<version> -n "Release v<version>" --verify-tag`.
  - **The new tip, with the other session's work in it:** `git merge --ff-only origin/<branch>`,
    run `make test` and `make test-all` on that commit, then `make release` again.

  If your release commit was never pushed (your branch and the remote have diverged), no gate has
  run on the merged result: integrate, run `make push` (its gate covers the merge), then release.
- **A step that must follow the release (copying an executable to an install share, a deploy)
  goes into an overlay on the pipeline `rel`, the one `make release` runs:** `build_exe` (order 5)
  then `release` (order 10, the tag and the release entry). A table named
  `[tool.bmk.pipelines.release]` is a separate pipeline that only `make custom release` runs.

  ```toml
  [tool.bmk.pipelines.rel]
  add = [{ name = "publish-exe", order = 20, argv = ["uv", "run", "scripts/publish_exe.py"] }]
  ```

  A failed `release` stops before that stage. A second `make release` of the same version finds the
  tag (`Tag v<version> already exists locally`), pushes it again and runs the stage again, so write
  the stage to be safe to repeat.
  Whatever that stage can refuse (an unreachable target, an untracked file, a wrong tool version)
  is refused only after the tag and the release entry exist. Put those checks into a stage of
  their own at an order below 10 as well.
- **To release once without the project's own `rel` stages** in `pyproject.toml`, put an empty
  `[pipelines.rel]` table into `bmk_makescripts/stages.toml`: that file wins whenever it names the
  pipeline, and bmk's own `rel` stages still run. List the file in `.git/info/exclude` while it
  exists (an executable build refuses untracked files), and remove both after the release. This
  is for a project that tracks no `stages.toml`: the exclude file does not hide an edit to one.
- **Release from a checkout on the default branch.** Run on a topic branch (a worktree is the usual
  case), `release` creates or updates THAT branch on the remote, a public one included, where it
  reads as real work; nothing in the output flags it. Fast-forwarding the default branch first does
  not prevent it. Afterwards run `git ls-remote --heads origin <branch>`; if the branch is there at
  the same commit as `origin/<default>`, delete it with `git push origin --delete <branch>`.
- **When someone else's uncommitted edit blocks `release`, release from a clean worktree ON the
  branch**: `git worktree add -f <path> <default-branch>` (`-f` allows a branch checked out in
  another worktree), `make release` there, then remove the worktree. `release` pushes the branch
  by name, so a DETACHED worktree is refused before anything is tagged
  (`[release] HEAD is detached`). `release` never rewrites the Makefile (every other target updates
  it to the running bmk), so a bmk version published since the last `make` does not dirty the tree
  in the middle of a release. `release` itself commits nothing; a commit you make in that worktree
  (the bump, bmk's churn) moves the branch the main checkout has checked out too: its HEAD follows,
  its index and files stay at the old commit, so `git status` there shows the new commits REVERSED
  as staged changes, and a commit there would revert the release. So commit before creating the
  worktree where you can. Otherwise, after removing it, repair the main checkout from the commit
  it had (`<old>`, the branch tip before the worktree's first commit, listed by
  `git reflog show <branch>`): `git diff --cached --quiet <old>` must exit 0 (nobody staged
  anything), then for each path in `git diff --name-only <old> HEAD` whose file is unedited
  (`git diff --quiet <old> -- <path>` exits 0) run `git checkout HEAD -- <path>`; a path the other
  session edited needs its edit re-applied on the new content, so leave it to that session.
- **Before a bump, check whether the current version was ever released**: `git ls-remote --tags
  origin v<version>` (the remote, since `git tag --list` misses a tag pushed from another clone)
  and `https://pypi.org/pypi/<pkg>/<version>/json` (a 404 means PyPI does not have it). A version
  with neither is unreleased, even when the CHANGELOG already carries a dated heading for it from
  the bump that set it. If nothing committed since needs a larger step than that version took,
  release it directly: `bump` first moves past it and that version is never published. If it
  does (a feature on top of a version that was a patch step), bump past it anyway. `bump` checks
  no tag and leaves that older heading as it is (it only renames `[Unreleased]`), so add a line
  under the old heading yourself saying the version was never tagged or published and that its
  changes first ship in the new one; otherwise a reader looks for it on PyPI.
- **Choose the bump step from everything unreleased, not from the change you just made.** Read
  the CHANGELOG `[Unreleased]` section and `git log --oneline <last-tag>..HEAD` first (the last
  tag: `git describe --tags --abbrev=0`):
  earlier commits ride along in the release, and a renamed or removed command, option or API
  among them needs a minor or major step even when your own change is a docs-only patch. In a
  multi-repo batch, read each repo's log; one premise for the whole batch ("every repo only
  carries skill text") is a guess about each repo until its log says so.
- `release` counts only TRACKED changes as dirty (`git diff`, `git diff --cached`); an untracked
  file does not stop it, except in a project with a `[tool.bmk.nuitka]` table, whose release
  refuses untracked files too because the executable build copies them
  (`references/windows-and-executables.md`); move such a file aside for the release. On
  `[release] Working tree not clean. Commit or stash changes first.`, do not commit an edit that
  is not part of this release to get past it: the tag lands on HEAD, so it would land on a commit
  no gate ever ran on. Copy the edit aside (or
  `git stash push -m <name>`, then pop the `stash@{N}` that `git stash list` shows under that
  name, never a bare `pop`: the stash list is shared by every worktree), run `release`, then
  restore it. An edit that belongs in the
  release, bmk's own Makefile or floor churn from a `make test` included, is committed (with git
  and those paths, since `push` would sweep in untracked files too), gated with `make test` and
  pushed first: `release` runs no tests itself and never checks CI; it only requires a recorded
  `make test-all` pass for HEAD's content.
- **`make test` mutates the tree, and bmk's own churn ships with your change.** Its first stages
  raise dependency floors in `pyproject.toml` and re-lock (`update_deps`, order 10; an exact pin
  excepted, below) and rewrite sources with `ruff format` and `ruff --fix` (orders 20 and 30), and
  a `make` may rewrite an outdated Makefile and `.bmk-cooldown.mk` (`references/output-format.md`).
  `make push` does
  all of this through its nested `test`; `make bump-*` raises no floor and reformats nothing. A
  modified Makefile, raised floors, a changed `uv.lock` and ruff's rewrites are the gate's own
  output, not someone else's edit: commit them with your change, a docs-only change included, and
  name a floor bump in the commit message. Never carve them out as "not part of this change" or
  `git checkout` them away: the next `make` writes them again and leaves them for the next commit.
  `ruff format` runs over the whole tree and also reformats the fenced Python code blocks in
  Markdown files, so docs and plans change too. A gate run AFTER the commit it gates
  (`make test && git push`, or a gate jig with a `--then "git push"` action) pushes that commit
  WITHOUT the rewrites the gate just made: read `git status --porcelain` after every gate run and
  commit what bmk changed, before the push or after it. With your change already committed, a
  separate chore commit for the churn is as good as amending it in; after the push it is the
  only form, since amending a pushed commit needs a force-push.
  Files your TEST SUITE rewrites are different: restore those (the `push` point below).
- **When your push is rejected because someone else pushed bmk's churn first, regenerate yours;
  do not merge it.** Both sides wrote the Makefile, the `pyproject.toml` floors and `uv.lock`
  from a gate run, so a rebase conflicts in exactly those files and a hand merge of two lock
  files is guesswork. Put those three files (and `.bmk-cooldown.mk`, when your commit changed it)
  back to the state your commit started from
  (`git checkout <base> -- Makefile pyproject.toml uv.lock`, where `<base>` is
  `git merge-base HEAD origin/<branch>`, then `git commit --amend`), fetch and rebase onto
  `origin/<branch>`, run `make test`, and amend what it regenerates into your commit. A
  `pyproject.toml` edit of your own (a new dependency, a config key) is not churn: re-apply it
  before the `make test`.
- `push` commits AFTER its gate: `update_deps` (order 10), `build` and `test` (20), `clean` (30),
  then `commit` (40), which stages with `git add -A`. So the commit takes the tree as the gate LEFT
  it: every untracked, non-ignored file, a tracked fixture or snapshot a test rewrote, and another
  session's edits made while the gate ran. Staging beforehand cannot scope it, and a clean
  `git status` covers only the moment it was read, so check in the SAME command
  (`test -z "$(git status --porcelain)" && make push ...`) and read `git show --name-only HEAD`
  afterwards. In a repo whose tests rewrite tracked files, or a checkout another session edits,
  skip `push`: run `make test`, read the diff of each file the tests rewrote and
  `git checkout -- <file>` it (or make the test write to `tmp_path`), then commit the intended
  paths and bmk's own churn with git and `git push`. Restore after EVERY gate there, not only
  around a push, and write that restore step into every brief and ship script that gates such a
  repo before a commit. A test-time secrets or privacy scan must walk
  `git ls-files -co --exclude-standard`, not only the tracked files, because `git add -A` commits
  the untracked ones too.
- With nothing staged, `push` makes an empty commit, so a `push` after the release commit is
  already pushed leaves `release` tagging that empty commit. That is expected, not a broken
  release.
- **For a quick signal mid-task, skip the gate and its churn:** run the project venv's own tools
  (`.venv/bin/python -m ruff check`, `-m ruff format --check`, `-m pyright`, `-m pytest -q`, as far
  as the `dev` extra installs them). `make test` stays the gate before a push: it runs bmk's own
  toolchain, raises the floors and checks the coverage floor. In a fresh worktree, build that venv
  with `uv sync --frozen --extra dev` (or one `make test`): a plain `uv sync` leaves the `dev` extra
  out, and with it the tools; say so in every brief that has a subagent set up a worktree.
- **On an already-committed tree, the `push` commit's subject is the only record of what the push
  carried.** That empty commit is titled `<timestamp> - <message>`, where the message is the
  trailing words (`make push fix login bug`), else `MSG="..."` (the safe channel for punctuation,
  exported as `BMK_COMMIT_MESSAGE`), else a prompt on a terminal, else the literal `chores`. Pass a
  message that names what the push carries, or skip `push`: run `make test`, commit what bmk
  changed (Makefile, dependency floors, formatting), then a plain `git push` only if it passed, so
  the history keeps only the commits that carry work.
- **A message with punctuation goes in `MSG="..."`, never `ARGS=` or trailing words.** `ARGS=`
  and trailing words are pasted into the recipe text and parsed by bash; `MSG=` is exported to bmk
  through the environment and never touches a command line. How far `ARGS` breaks depends on the
  recipe, and the remedy is the same either way:
  - Quoted recipe (`$(BMK) push "$(ARGS)"`, the current `push` and `commit`): `(` and `;`
    survive, but make eats a `$` (`$HOME` becomes `OME`), a backtick executes, a nested `"`
    vanishes, quotes nested as `ARGS="'...'"` land literally in the subject, and a newline is
    refused.
  - Unquoted recipe (`$(BMK) ship $(ARGS)`, and any older Makefile; check with
    `grep -A1 '^push:' Makefile`): bash re-parses the words bare, so `(` is a syntax error with
    nothing committed, and `;` runs the rest as a command while `push` still commits and pushes
    the truncated subject.

  Pass anything beyond plain words, hyphens and commas (a conventional-commit subject included)
  as `MSG="..."`, with no `ARGS=` and no trailing words beside it (those win over `MSG`), and read
  `git log -1 --format=%s` back. A Makefile that lacks the `MSG` block
  (`grep -n BMK_COMMIT_MESSAGE Makefile` finds nothing) ignores `MSG` and commits a default
  subject: refresh it first with `uvx bmk install` (`SKILL.md`, section 2).
- **Gate the bumped tree, not the tree before the bump.** A bump is a code change, and a test that
  pins the version (a skill's `uvx --from 'pkg>=X'` floors equal to `[project].version`, an
  `__init__conf__` constant, a CHANGELOG heading for the current version) passes before it and
  fails in every CI cell after it. `make push` runs its tests after the bump, so `make bump-*`
  then `make push` is gated; a `git push` after the bump is not. In a script or by hand, run
  `make test` again on the bump commit and refuse to push when it fails or leaves the tree dirty
  (commit what it changed, then gate again). `make bump-*` renames the CHANGELOG's `[Unreleased]`
  heading to `## [X.Y.Z] - YYYY-MM-DD` (Keep a Changelog, no time of day) and syncs
  `__init__conf__.py` and `plugin.json`, so of these pins only the SKILL.md floors can fail (the
  other pins fail after a hand or script bump): nothing in bmk edits a SKILL.md, so raise its `uvx`
  floors yourself, in the same release commit. The `__init__conf__.py` sync rewrites only its
  `version = "..."` line: `title`, `name`, `homepage` and `shell_command` are kept by hand and go
  stale after a rename or a new description, so pin them to `pyproject.toml` with a test (`title`
  equals `[project].description`, `shell_command` is a `[project.scripts]` name, `homepage`
  equals `[project.urls].Homepage`).
  In a release, and in a sweep over several repos, also gate BEFORE the bump: run `make test`,
  commit only bmk's churn (`uv.lock`, the `pyproject.toml` floors and cooldown pins, the
  Makefile), and gate again until the tree stays clean. A third-party release can cross the
  cooldown between two runs minutes apart, so one pass is not enough; stop on any other changed
  file. Then bump, gate the bump commit as above, and release. Bumping first and gating after
  leaves that churn behind the release commit, where `release` refuses the dirty tree.
- **A raised runtime floor needs a CHANGELOG line, and bmk writes none.** The floor update raises
  the requirements in `[project].dependencies` like any others, and those are what every install
  of the package must satisfy; the only thing bmk writes to `CHANGELOG.md` is the bump's heading
  rename. After the last gate before the bump, compare them with the last tag (any `python3` 3.11
  or later, for `tomllib`; a repo with no tag yet has no released requirements to compare, and
  the command fails there):

  ```bash
  git show "$(git describe --tags --abbrev=0)":pyproject.toml | python3 -c 'import sys, tomllib; old = set(tomllib.loads(sys.stdin.read())["project"].get("dependencies", [])); new = set(tomllib.load(open("pyproject.toml", "rb"))["project"].get("dependencies", [])); sys.stdout.writelines(("- " if r in old else "+ ") + r + "\n" for r in sorted(old ^ new))'
  ```

  It prints nothing when no runtime requirement changed, else a `-` line for each requirement as
  the tag has it and a `+` line as the tree has it. When it prints, add one line under
  `## [Unreleased]` before `make bump-*`, such as
  `runtime dependency floors raised: pydantic >=2.14.1 -> >=2.14.3`. A floor that a gate raises
  after the bump gets its line under the new version's heading, before the release.
- `push` starts as `make test` does: its first stage, `update_deps`, runs the `deps_update`
  pipeline, which raises every dependency floor in `pyproject.toml` that is behind the latest
  PyPI release the project's `[tool.uv]` cooldown admits (any release when it sets none, and for
  your own packages, which are exempt from it; an exact pin is never moved, see "An exact pin is
  never moved" below), upgrades `uv.lock` and re-syncs the venv. A release still inside the
  cooldown counts as up to date and is not raised to. So a new upstream release does not stop a
  push: the raised floors and the new lock go into the push's own commit (`git add -A`), so read
  `git show --stat` after it to see them.
  The stage runs alone, before `build` and `test`, so the build never reads a `pyproject.toml`
  that is being rewritten. If you just released one of your own libraries that this project
  depends on, the floor update can raise it to a version the index does not serve yet (next
  point).
- **In a release cascade, wait until PyPI serves a library before pushing anything that depends
  on it.** The floor update raises a requirement on one of your OWN packages (exempt from the
  `[tool.uv]` cooldown, like every package when the project sets no cooldown) to its newest
  release as PyPI's JSON API lists it. A dependent pushed minutes after the library's publish can
  raise its floor to that version before the index serves it to uv, and the failure reads as a
  stale floor when the floor is in fact too fresh. `make push`, `make test` and `bmk deps --update`
  all fail in the `[deps_update]` block (nested in `[update_deps]` under `make push` and
  `make test`): `<project>: uv lock --upgrade failed after the floor update`, or a failed
  re-sync. A GitHub CI run on that commit, if one runs, fails with uv's reason,
  `Because only <pkg><=<old> is available ... your requirements are unsatisfiable`. Before moving
  to the dependent, confirm both endpoints list the new version, since either can lag the other
  by minutes: `info.version` in `https://pypi.org/pypi/<pkg>/json`, and the files in
  `https://pypi.org/simple/<pkg>/`. If a run already failed this way, leave the raised floor
  alone, because it is correct: re-run the gate once the version resolves, and release the
  dependent only after that local gate is green on that commit (the release gate of the first
  point: `make test`, its Windows stage included when configured, and `test-all` when needed).
  Do not start or wait for a GitHub CI run for this. The lag runs the other way too: a floor you
  raised by hand to a release the JSON does not list yet is reported as `floor >=X matches no
  listed release on PyPI, floor kept` and left as written. It is an `[XX]` row of the dependency
  report (shown with `--human`; JSON mode runs the check silently) and fails nothing: an error about
  reading PyPI never fails the check, so an index outage cannot block a push, and it does not
  block the lock, since uv reads the Simple index, which may already serve the release. If the
  lock still fails, wait until both endpoints list the release and run the gate again.
- **Right after a green publish, a version missing from PyPI is index lag, not a failed upload.**
  Either `info.version` in `https://pypi.org/pypi/<pkg>/json` or the Simple index
  `https://pypi.org/simple/<pkg>/` (what resolvers read; ask for JSON with
  `Accept: application/vnd.pypi.simple.v1+json`) can trail the other by minutes, and neither
  reliably catches up first. `uv --no-cache` cannot help while PyPI itself lags. Poll both rather
  than reading once, treat the release as served only once both list it, and treat it as an upload
  problem only when both still lack it after several minutes. Never delete or re-cut the version on
  this evidence: a deleted filename is burned for good (next point).
- **On a repository using the public CI template, `make release` succeeding does not mean PyPI
  has the version.** The tag starts its release workflow, which publishes only through a PyPI
  Trusted Publisher (OIDC). Its publish job stops before any upload when the repository or its
  `pypi` environment still has a `PYPI_API_TOKEN` secret (`PyPI API token present`), and when PyPI
  accepts no Trusted Publisher for the run (`No PyPI Trusted Publisher`, naming the values to
  enter). Nothing was uploaded, so the version is not burned: the repository owner deletes the
  secret in both places and adds the Trusted Publisher on PyPI (owner, repository, workflow
  `default_release_public.yml`, environment `pypi`); then `gh run rerun <run-id> --failed`, and
  poll both PyPI endpoints (previous point).
- **A publish that fails with this `400` has burned that version for good:**
  `400 This filename was previously used by a file that has since been deleted.` (followed by
  `Use a different version.`). PyPI never frees a filename once any upload of it existed, even
  after the release is deleted, so that a different artifact can never take a name someone
  already pinned; no re-run or re-tag of that version can succeed. It is not an auth problem:
  leave the token and Trusted Publisher configuration alone. Bump to the next patch, release
  again, and record the burned version in the CHANGELOG as not published.
  Leave its tag and GitHub release in place: `make release` created them before the publish ran,
  and deleting a published release is destructive. The JSON API cannot list burned versions (a
  deleted one is absent from `releases` exactly like one never used), so "not listed" does not
  mean free, and the next bump can hit the same wall. If the release workflow's publish step uses
  `skip-existing`, a green run does not prove an upload: look in that step for `Uploading <file>`
  then `200 OK`, then check `https://pypi.org/pypi/<pkg>/<version>/json`.
- **Tests that break right after a floor was raised are a dependency change, not your edit.**
  `make test`'s first stage can move a floor to a release the project never opted into. Before
  changing code, run `git diff pyproject.toml` to see which floor moved and from where, read that
  dependency's CHANGELOG entries between the old and the new floor, and adapt the caller to the
  documented change rather than patching the symptom. Example: a library that starts wrapping a
  `PermissionError` in its own error type breaks an `except PermissionError`; catch the new type
  and walk `__cause__` where the original error matters.
  The same dependency release usually breaks your LAST PUBLISHED version too: a `>=` floor has no
  upper bound, so every fresh install of it resolves that release (a `~=`, `==1.*` or exact pin
  would have kept it out). After adapting, run the published version as a new user gets it,
  `uvx --isolated --refresh <pkg>@latest <a command that reaches the changed code>`, with no
  `exclude-newer` in your own uv config (it would hide a release younger than its window). If
  that fails, release the fix on its own as a patch at once, rather than letting it wait on the
  local default branch behind unrelated work.
- **Before rolling one change out over many bmk repos, dry-run one `make test` per repo** and read
  `git diff pyproject.toml` in each: every gate tests your change PLUS the floors it just raised,
  and one new major release of a shared dependency can block most of the fleet on its own. Land
  the fix for a breaking major first (ported from the template the repos share, where they share
  one) and commit that churn, then roll out, so a blocked repo means your change failed, not the
  bump.
- **An exact pin is never moved.** The floor update reads every requirement list in
  `pyproject.toml` (`[project]` dependencies and optional extras, `[dependency-groups]`,
  `[build-system].requires`, `[tool.pdm.dev-dependencies]`) and raises `>=`, `>`, `~=` and
  wildcard (`==1.*`) requirements, a third-party one only to a release older than the project's
  `[tool.uv]` cooldown. An exact pin (`pkg==1.5.0`, `pkg===1.5.0`) is left as written and reported
  pinned (`[==]` in the `bmk deps` report), so it never fails the `deps` stage either. Use one for
  a release you hold on purpose, such as a test that compares the bytes one release produces. To
  hold a dependency BELOW a release, write the ceiling in `pyproject.toml` (`pkg>=X,<Y`, or an exact
  `==`) with a comment naming the check that lifts it: bmk honours a `<` bound, while a hold kept
  only in a backlog or a note is undone by the next `make test`.
- **The floor update also writes the project's `[tool.uv]` cooldown block.** Before it locks, it
  adds `exclude-newer` when the project has none, and an `exclude-newer-package` entry set to
  `false` for every package named in `[bmk.supply_chain] own_packages` that the project reaches,
  directly or only through another own package: an own library whose newest release needs a newer
  release of another own library resolves to an OLDER release unless both are exempt. The project
  itself gets an entry too when its own name is in that list: `uv pip install <project>` run inside
  the repository (the CI Quickstart notebook installs the published release that way) obeys the
  project's `[tool.uv]`, and with only its libraries exempt it installs a release older than the
  cooldown against the newest libraries. That list defaults to the bitranox libraries, so if you
  publish packages of your own, set it (it REPLACES the default, so list the bitranox libraries the
  project uses as well) or they get no exemption. A third-party floor younger than the cooldown gets
  a per-package pin, a timestamp one second after that release's upload, so the lock can take it; in
  a bmk project declare the floor and let bmk write the pin. A release whose files straddle the
  cooldown cutoff (first wheels older than it, last ones younger, so the lock would see a
  half-uploaded release) gets a pin BACK to one second after the newest file of the latest release
  wholly before the cutoff: older than the cooldown and narrowing on purpose, and gone once the cut
  release clears the cooldown. A pin of bmk's that no declared floor needs any more is removed once
  the cooldown admits the release it served. bmk recognises its pins by VALUE, so a hand pin at
  upload time plus one second counts as bmk's; any other entry is left alone, and so is the whole
  block when PyPI does not answer (bmk says so on stderr). Never lower a floor to get under the
  cooldown: the release the floor names is the one the project needs, and the pin is what admits it.
- **A dependency installed from a git URL (`pkg @ git+https://...`) is invisible to those pins.**
  bmk reads a package's requirements from its PyPI releases, never from a git source, so a floor
  the git source declares is never walked. When that floor needs a release younger than the
  cooldown, `uv lock` fails with `Because only <pkg><=<old> is available` and bmk writes no pin.
  Declare that floor in the consumer's own `pyproject.toml` too: bmk then writes the per-package
  pin that admits that release now, as for any declared floor younger than the cooldown (above).
  Or depend on a PyPI release of the package instead.
- **A host that enforces a longer uv window than the project's cannot install a release whose
  floors bmk raised.** bmk raises a third-party floor as far as the PROJECT's `[tool.uv]` window
  admits, and its per-package pins live in that same block, so neither reaches a `uv tool install`
  on another machine. A host whose own `/etc/uv/uv.toml` (or `~/.config/uv/uv.toml`) sets a longer
  `exclude-newer` filters that floor's release out, and the install fails rc 1 with
  `only <pkg><=<old> is available ... filtered by exclude-newer`; a reinstall of the version
  already running fails the same way when it carries the same floor. Keep a deployment host's
  window no longer than the project's. Before installing a release on such a host, resolve the
  project's requirements under the host's window and its exemptions, written as the host file has
  them (one `--exclude-newer-package <pkg>=<value>` per entry of its `exclude-newer-package` table,
  `false` for an exempt package; `"14 days"` below stands for the host's window):
  `uv pip compile --no-config --exclude-newer "14 days" --exclude-newer-package
  <exempt-pkg>=false pyproject.toml` exits 0 when the host can install the release's requirements.
  On exit 1 its `hint:` line names only the FIRST floor the host blocks, so to list them all,
  compile each `[project]` dependency on its own, one per input file, with the same flags.
- **Which bmk you are running:** `bmk --version` (run `$(uv tool dir --bin)/bmk --version` when
  `bmk` is not on your PATH). The Makefile's first line, `# BMK MAKEFILE X.Y.Z`, names the bmk
  that wrote the Makefile, not necessarily the one the next `make` runs, since every `make`
  upgrades bmk first.

### What version `bump` and `release` accept, and what they produce

`[project].version` may be any **canonical** PEP 440 version - `1.2.3`, `1.2.3a1`, `1.3.0b2`,
`1.2.3rc1`, `1.2.3.dev4`, `1.2.3.post1`, `1.0`, `1.2.3.4`, `1!2.0.0`. That is what hatchling builds
and PyPI accepts, so bmk does not narrow it to `X.Y.Z`.

`release` accepts every one of those - a pre-release is NOT refused for being one - and tags `v` +
the version string verbatim: `1.3.0b2` tags `v1.3.0b2`. Its only version check is the two shapes
below.

Two shapes are refused, each printing the fix:

| Written as                         | Refused because                                                                                                                                                                                |
|------------------------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `v1.0.0`, `1.0.0-beta`, `1.2.3RC1` | Not canonical. `packaging` parses these but normalises them (`1.0.0`, `1.0.0b0`, `1.2.3rc1`), so the tag and the artifact hatchling uploads would disagree - and `v1.0.0` would tag `vv1.0.0`. |
| `1.2.3+local`                      | A local version. It would tag fine and then fail in CI: PyPI rejects a local version on upload.                                                                                                |

**A bump always lands on a plain three-part release, and FINALIZES a non-final version rather than
stepping past it** - so the release an rc was rehearsing stays reachable:

| current       | `bump-patch` | `bump-minor` | `bump-major` |
|---------------|--------------|--------------|--------------|
| `1.2.3`       | `1.2.4`      | `1.3.0`      | `2.0.0`      |
| `1.2.3rc1`    | `1.2.3`      | `1.3.0`      | `2.0.0`      |
| `1.3.0b2`     | `1.3.0`      | `1.3.0`      | `2.0.0`      |
| `1.2.3.dev4`  | `1.2.3`      | `1.3.0`      | `2.0.0`      |
| `1.2.3.post1` | `1.2.4`      | `1.3.0`      | `2.0.0`      |

A post release is FINAL, which is why `1.2.3.post1` increments. The epoch survives a bump; pre,
dev, post and local segments are dropped. bmk has no command that CREATES a pre-release - write one
into `pyproject.toml` yourself, then bump to finalize it.

**If the project ships a Claude Code skill**, two version rules apply and neither is optional.
An install re-fetches a skill only when `.claude-plugin/plugin.json` changes version, so a release
that edits `skills/` without moving that version ships the code and leaves every install on the old
skill - no error, nothing to notice, and the skill then documents behaviour the tool no longer has.

- `bump` and `push` (and `commit`, which `push` runs) raise `plugin.json` to the package version
  whenever it lags, and never lower it; `release` writes nothing and only checks (the refusal at
  the end of this list). The plugin version can legitimately be AHEAD, because a skill ships more
  often than the package it documents; writing the package version there unconditionally would move an
  install backward to a version it already had.
- So after `make bump-*`, do not hand-edit `plugin.json`: the bump already wrote it whenever it
  lagged. The one hand edit is the `release` refusal at the end of this list. The bump writes
  several files at once: `pyproject.toml`, `CHANGELOG.md`, `__init__conf__.py`, `plugin.json`
  when it lags, and a committed `uv.lock`, which it re-locks because the lock records the project's
  own version (left stale it fails `uv sync --locked`). Read `git status --porcelain`, check that
  the versions agree, and commit every one of those files with the bump. Where a repo's own test
  pins `plugin.json` to the `pyproject.toml` version, a plugin-only bump cannot pass it: a
  skill-only change ships there as a package patch bump.
- **Every push that changes `skills/` needs a `plugin.json` version the remote does not have yet,
  release or not.** An install follows the marketplace's default branch, so it is the PUSH that
  uses up a plugin version, not the release. A commit after `make release` that changes only
  `skills/<name>/SKILL.md` and is pushed with `plugin.json` still at the released version reaches
  no install until something moves that version again; "it rides the next release" leaves every
  install on the old text until then. Raise `plugin.json` in that same commit, a patch step above
  the version on the remote. Ahead of `pyproject.toml` is fine: the sync never lowers it, and a
  later `release` passes because the version moved since the last tag. `push` cannot do this for
  you (it only raises a LAGGING version) and the `release` refusal below never sees a plain push.
- A **non-final** package version (`1.2.0rc1`) is NOT written into `plugin.json`. Ordering it is
  not the problem; that manifest is read by Claude Code's marketplace machinery and is only ever
  seen carrying a plain `X.Y.Z`. The final release that follows carries the skill.
- `release` refuses outright when `skills/` changed since the last tag and the plugin version did
  not move. That is the one case the sync cannot fix: no bump ran, or `plugin.json` was already
  ahead of the new package version, so there was nothing to raise. Bump `plugin.json` yourself,
  above its current version, and release again.
