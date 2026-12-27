# Contributing to bitranox-skills

Thanks for improving the collection. Skills here ship as a Claude Code plugin, so the
**installed copy is not where you edit** - read this first.

## Two kinds of self-improvement output

The `self-improve` skill produces two different things. Only one belongs in this repo.

1. **Personal learnings - stay local.** Memory entries and project `CLAUDE.md` guardrails
   are specific to your machine, your infrastructure, and your projects. They live in your
   own `~/.claude/.../memory/` and project files and must NOT be sent here. They often contain
   private hostnames, paths, or corrections.
2. **Skill improvements - come here.** Changes to a skill's `SKILL.md`, its helper scripts, or
   the `self-improve` gate are improvements to the shared artifact and belong in this repo.

## Why you cannot just edit the installed skill

Once installed, the plugin is a managed git clone. `/plugin marketplace update` re-fetches from
this repo and **overwrites** the installed files. Any edit to the installed copy is lost on the
next update. This repo is the single source of truth.

## Versioning (always bump, per semver)

Installed copies only re-fetch when the version changes, so **every change that affects the
distributed plugin (anything under `plugins/bitranox/`) MUST bump
`plugins/bitranox/.claude-plugin/plugin.json`** following semver:

- **MAJOR** - a breaking change to the published surface: removing or renaming a skill, or
  changing a skill's invocation or behaviour in an incompatible way.
- **MINOR** - backward-compatible additions: a new skill, or a new capability in an existing one.
- **PATCH** - backward-compatible fixes: bug fixes, wording/doc fixes inside a skill, test additions.

**Bump `pyproject.toml`'s `version` to the SAME value in the same commit.** The two are one
artifact - the wheel takes `pyproject.toml`, the CLI reports the manifest - so a mismatch makes the
installed tool misreport its own version. `repo-gate` refuses the pair (`version drift:
pyproject.toml says X, plugin.json says Y`) on commit, on push and in CI, so a change that bumps
only the manifest cannot be pushed.

`plugins/bitranox/hooks/bump_version.py` does all three at once - plugin.json, pyproject.toml and
a new `## [X.Y.Z]` CHANGELOG section whose body it reads from a file - starting from the version
`origin/master` holds after a fetch, and refuses when the working copy is not at that version
(another session bumped first):

```bash
uv run plugins/bitranox/hooks/bump_version.py --part patch --changelog notes.md
```

Note the bump in the commit subject (`...; bump to X.Y.Z`), matching the existing history.

When a peer pushes first and takes the number your one unpushed commit bumped to, `--rebase`
renumbers that commit onto origin instead of a hand-rolled reset, re-bump and CHANGELOG move: it
keeps the old commit at `refs/bump-version/pre-rebase`, re-applies its change on top of origin,
bumps all three files to the next free version with your changelog section above origin's newest
one, and commits with your message, the taken version in it replaced:

```bash
uv run plugins/bitranox/hooks/bump_version.py --rebase
```
Repo-meta changes outside the plugin tree (this file, the root `README`, CI) do not ship to
installed copies and do not need a plugin bump.

## When you add, rename, or remove a skill

Keep the registry in sync, or the local pre-commit gate and CI (`hooks/repo-gate.py`) will block you:

- **Regenerate the derived docs.** A new or renamed skill changes generated artifacts that CI's
  `test_build_skill_docs.py` verifies. Run both generators, then fix the count by hand:
  - `python3 plugins/bitranox/hooks/build_skill_docs.py` - regenerates `docs/skills.md` (the catalog).
  - `python3 plugins/bitranox/hooks/build_skill_triggers.py` - regenerates `hooks/skill_triggers.json`
    (the router trigger map).
  - bump the skill count in the root `README.md` (two spots: `N skills` and `All N skills`).

  Skip one and a locally-green change goes red on CI. `docs/skills.md` and `README.md` are repo-meta
  (outside `plugins/bitranox/`), so they do not need a plugin version bump.
- **Update `meta-using-bitranox-skills` only on a rename or removal.** Its domains list groups skills
  by category with exemplars (`coding-*`, `files-edit-*`, ...), so a new skill under an existing
  category needs no edit. The gate enforces one direction only: a name LISTED there must still exist
  (fix a stale entry after a rename/removal); an unlisted skill is fine.
- **Update cross-links.** A rename changes the invocation name (`bitranox:<name>`); fix every
  reference in other skills, hooks, and the README (`grep -rn '<old-name>'`).
- **Leave a receipt at the old path on a rename or removal.** The gate counts the deleted
  `SKILL.md` as a change, so the commit needs a new `.skillwriter/checklist-*.md` in the OLD skill
  directory (`Decisions: none - <reason>` is enough); checklists moved with the directory do not
  count there.
- **Bump the version** per semver above (a rename is MAJOR; a new skill is MINOR).
- **Ship tests** for any script the skill bundles (a `tests/` dir with passing pytest) - also gated.
  Run them with CI's dependency set (`pytest PyYAML lxml defusedxml ruamel.yaml httpx2 mdit_py_plugins`,
  per `.github/workflows/ci.yml`); a bare `pytest` reports failures that come from missing
  dependencies, not from real defects. Detail: "Every shipped Python script needs sibling tests"
  in `CLAUDE.md`.
- **Verify before pushing.** Let the pre-push hook gate the push (see "Enable the pre-push hook" in
  `CLAUDE.md`): it runs the maintainer checks plus the whole-repo pytest CI runs. To gate before
  pushing, run that same mode by hand with `bash githooks/pre-push < /dev/null`; its green verdict
  is reused by the push that follows, so the suite does not run twice for one state. A
  `repo-gate.py --ci` run is no substitute: it skips the version-bump, skill-review and mirror
  checks, so the push gates again. A bare no-arg `repo-gate.py` checks nothing (it expects a commit
  event on stdin); the pre-commit hook fires on `git commit` and `git push`. The gate reads the
  INDEX as it stands BEFORE the command runs: `git commit -a`, `git commit <pathspec>`, and
  `git add X && git commit` are all judged on the PRE-command index, not on what the command would
  stage. Stage everything you intend to commit in its own earlier command, then commit.

## Skill naming: category-prefix scheme

Skill names follow `<category>-[<sub>-]<name>` (two segments max before the name; lowercase +
hyphen): `coding-python-clean-architecture`, `compuse-ssh`, `marketing-rory`, `files-edit-json`.
The category vocabulary is `plugins/bitranox/skill-taxonomy.json` (26 top-level categories with
seed sub-prefixes); it is the single source of truth.

- **Enforced:** `repo-gate.py` `check_skill_naming` requires every skill's **top-level** prefix to
  be a key in the registry's `categories`. Sub-prefixes are free-form (add a sub when a domain
  grows). `adopt_skill.py` validates the same on adoption.
- **Pick the most specific category** using the tie-break rules in `skill-taxonomy.json` (meta wins
  for skill/harness authoring; language-bound craft -> `coding-<lang>`; specific tech domain beats
  generic buckets; discipline -> `process`, concrete framework -> `test`/`devops`; `compuse` =
  running-commands mechanics; data formats -> `files`, docs/markdown -> `docs`, business docs ->
  `office`; craft -> `write`, persuasion -> `marketing`, org messaging -> `comms`).
- **Open a new top-level category only when nothing fits** (tie-break rule 10). It is a deliberate
  act: add the prefix (short, lowercase, non-overlapping) with a `desc` + seed `subs` to
  `skill-taxonomy.json`, and add a matching grouping to the `meta-using-bitranox-skills` domains list.
  The gate then accepts skills under it.
- **Legacy names are grandfathered.** The current flat names are listed in the registry's `legacy`
  array and are exempt until a future retrofit MAJOR renames them to their `retrofit` targets
  (also in the registry). Do not add new skills to `legacy`; new skills must carry a category prefix.

## Authoring craft lives in the `skill-writer` skill

The general craft of writing a skill - description/CSO, structure, flowcharts, token efficiency,
cross-platform scripts, and testing - lives in the shipped `skill-writer` skill. Follow it for any
skill, here or independent. This file is only the **extra** rules specific to contributing to this
marketplace repo (versioning, the registry sync above, the contribution gate, history policy). When
you learn a new authoring rule, put general ones in `skill-writer` and repo-only ones here.

## Security review (required, every commit and PR)

This repo is a PUBLIC marketplace, so anything committed is published. A security scan is part
of the gate (`hooks/repo-gate.py`) and runs on every commit and in CI:

- **Auto-enforced (the gate blocks the commit/PR):** credential formats (GitHub / AWS / Google /
  Slack / GitLab tokens, OpenAI / Anthropic keys), embedded private keys, and sensitive filenames
  (`.env`, `id_rsa`, `*.pem`, `credentials.*`). These never belong in a shipped skill.
- **Maintainer infra denylist (local, optional):** put your own private hostnames, domains, and
  IPs (one per line) in a gitignored `.security-denylist.local` at the repo root (or
  `~/.config/bitranox/security-denylist.txt`). The commit and push gate then refuses a change
  that ADDS one, and on a push also a pushed commit message holding one; a name already on origin
  does not block an unrelated commit, but its line is refused once rewritten. `pushcheck` reads
  the same two files. Write plain terms: pushcheck also reads `term==>replacement`, the gate
  takes it as a literal. The file is gitignored, so the terms are never published.
- **Judgment review (you or an agent, before pushing):** the gate cannot tell a generic example
  IP/domain from a real one. Review the diff for leaked infrastructure, internal IPs/hostnames,
  and personal data. Use documentation-safe placeholders in examples: `example.com` /
  `example.test` for domains and the RFC5737 ranges (`192.0.2.0/24`, `198.51.100.0/24`,
  `203.0.113.0/24`) for IPs.

Catch it BEFORE you push: history here is append-only, so a value that is pushed stays in public
history even after you remove it from the current files (scrubbing needs a force-push, which
breaks every existing install).

## Docs describe the current state only (no legacy noise)

Everything shipped (CHANGELOG, `SKILL.md`, README) is public and read by people who do not know this
repo's internals. Document what a skill does and when to use it, never its provenance or history:

- No "integrated from `<X>` command", no "ported/migrated from `<old>`", no references to private
  commands, files, or internal sources.
- No back-compat or legacy framing for the marketplace itself ("formerly", "old name was", "kept for
  compatibility"). A breaking-rename CHANGELOG note that tells users the NEW invocation name is fine
  (current-state info users need); internal provenance is not.

When you port or integrate a skill, describe the skill, not where it came from.

**Exception: license attribution is required, and is not legacy noise.** When a skill adapts a
third-party skill under a permissive license, copyright law requires crediting the source - that
credit is current-state legal metadata, not provenance narrative. Record it in exactly two places:
(1) a single structured credit line at the top of the skill body, `> Adapted from <source>
(<LICENSE>).`, naming only the source and its license; and (2) a full entry in
`plugins/bitranox/THIRD_PARTY_NOTICES.md` (the upstream copyright line verbatim, the license text,
and - for Apache-2.0 - its `NOTICE` and a "modified" note). Everything else in this section still
holds: no "ported/migrated from", no internal command or file names, no "formerly known as". The
distinction is mechanical - a credit line that names source + license is allowed; prose that
narrates the porting history is not. The `bitranox:meta-adopting-external-skills` skill walks the whole
adoption flow, and `repo-gate.py` keeps the credit lines and notices in sync.

## Contributor workflow (PR)

If your `self-improve` improved a shared skill and you want to share it:

**Preferred: let `self-improve` open the PR.** When self-improve makes a shared-skill change, it
forks this repo (or uses your existing fork), applies the change on a branch, scans it for secrets
and private data, and opens a structured PR for you - gated by a short permission prompt - in the
format below. This is the recommended path: the PR comes out correctly shaped for automated review.

**Manual alternative**, if you would rather do it by hand:

1. Fork this repo.
2. Edit `plugins/bitranox/skills/<skill>/SKILL.md` (or the gate or scripts).
3. Open a PR in the format below.

**Out of scope:** project-specific skills (skills that live in a project's own `.claude/skills/`).
Do not open PRs for them - their improvements stay in that project.

## PR format (for automated review)

Write the PR so an agent can merge or reject it without guessing. Keep the diff minimal and
focused on one skill.

- **Title:** `skill(<skill-name>): <one-line change>` (or `gate:` / `docs:`).
- **Body sections:**
  - **Motivation** - the learning or failure that prompted the change, in one or two sentences.
  - **What changed** - the concrete edit, file by file.
  - **Scope** - confirm this is a shared skill, not project-specific, and that it applies beyond
    your own setup.
  - **Safety** - confirm the diff was scanned and contains no secrets, personal data, or
    infrastructure references.

## Authoring hooks and scripts (cross-platform)

Hooks and helper scripts must run on Windows, macOS, and Linux.

- **Write hook logic in Python, not bash.** Bash tools (`jq`, `cksum`) are not portable. The
  self-improve gate is `hooks/self-improve-gate.py`, pure standard library.
- **Load patterns and slow modules at first use.** A hook starts on every event, and most events need
  only a few of its patterns. In a hook, write `lazy_re(...)` instead of `re.compile(...)` at module
  level and bind a slow standard-library module with `lazy_module(...)`; both come from
  `hooks/lazy_load.py`, whose docstring shows the form. Import modules of the hooks directory itself
  the normal way. `hooks/tests/test_lazy_load_sweep.py` checks every hook. In a skill script, import
  a slow module inside the function that uses it, with `# noqa: PLC0415 - <reason>`.
- **Bash is NOT guaranteed on Windows.** Claude Code uses Git Bash only when Git for Windows is
  installed, and falls back to PowerShell otherwise ([setup.md](https://code.claude.com/docs/en/setup.md)).
  An auto-fired hook still needs a shell command in `hooks.json`; we launch the Python gate with
  `bash run-python.sh --hook <gate>.py` (matching Claude Code's own official plugin hooks), where
  `run-python.sh` resolves a Python 3.14 or newer (the Windows Store `python3` stub, `py -3`, UTF-8,
  Git Bash `/c/...` paths). That hook fires on macOS/Linux and on Windows-with-Git-Bash; without
  bash it is simply skipped (the gate fail-opens and never errors a turn).
- **Agent-run helpers must be pure Python, never `.sh`.** A script the agent invokes itself (not an
  auto-hook) must be Python, called as `python script.py`, so it runs under PowerShell on Windows
  too. Do not ship `.sh` helpers for cross-platform skills - on native Windows without Git Bash
  they cannot run at all.
- **Mark directly-invoked scripts executable in git.** This repo has `core.fileMode = false`, so
  a working-tree `chmod +x` is NOT recorded and the installed plugin copy ends up non-executable.
  Use `git update-index --chmod=+x <file>`. A script run through an interpreter (`python3 x.py`)
  does not need the bit.
- **Build paths with `pathlib`, never backslashes.** In cross-platform Python, construct paths with
  `pathlib.Path` (or forward slashes) - e.g. `Path(tempfile.gettempdir()) / name` - not a `\` literal.
  pathlib renders the correct separator per OS, and Python reads `/` on every OS including Windows.
- **Where the Stop hook fires:** the Claude Code CLI and the Claude Desktop app's Code tab (same
  engine) - on macOS/Linux always, on Windows only when Git for Windows provides bash. It does NOT
  run in the consumer Claude Desktop Chat or Cowork tabs (no plugins there); on the web app it runs
  in Anthropic's cloud sandbox. Every failure path in the gate exits 0, so a missing shell,
  interpreter, or unsupported surface never wedges a turn.

## Skill changes need their review artifact (enforced by the repo-gate)

Any commit that changes a `skills/<name>/SKILL.md` must co-change a review artifact
`skills/<name>/.skillwriter/checklist-<date>.md` with ALL boxes checked - the committed receipt of
the `bitranox:meta-skill-writer` procedure (RED baseline, pressure scenarios, CSO check, security
scan). The local pre-commit gate blocks the commit otherwise. The gate waives the checklist itself
for one change only, and only when it can PROVE it against `origin/master`: whitespace-only table
re-padding (the same line count, every changed line a table row on both sides with the same
indentation and blockquote prefix, every cell equal after stripping, every separator keeping its
alignment, and the tables canonical per `reformat_tables`), which is what the reformat-md-tables
hook writes when a file with unaligned tables is edited anywhere. The checklist also carries one
`Decisions:` line, naming the ids of the ledger entries the change recorded in
`skills/<name>/.skillwriter/decisions.jsonl` or saying `Decisions: none - <reason>`. The line
may be indented and may stand in a list item, ticked or not (`- [x] Decisions: ...`); one inside
a code fence does not count. Read a skill's earlier decisions with
`python3 plugins/bitranox/hooks/skill_decisions.py show <name> --kind rejected,removed --full`
before editing it, and write new ones only with its `add` command. Additionally, a skill's
frontmatter description must be trigger-first ("Use when <situations>...") and yield at least 3
distinctive keywords - the skill router derives its trigger map from descriptions
(`hooks/build_skill_triggers.py`). When a description changes, rerun both
`python3 plugins/bitranox/hooks/build_skill_triggers.py` and
`python3 plugins/bitranox/hooks/build_skill_docs.py` (the catalog quotes each description) and
commit their output with the change: the test suite checks both are in sync, and the commit gate
reports a stale one only after its full test run.
