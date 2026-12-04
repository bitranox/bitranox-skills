# Review checklist - split into a router SKILL.md plus reference pages (2026-12-04)

Change: SKILL.md becomes a router (19,985 characters, ~7.1k on-invoke tokens, from 101,982
characters and ~37k tokens) holding the intro, "When to use", install, bootstrap, the section 3
command table with the must-hold release/push/bump rules in short form, the JSON-output short
form, `bmk ensure`, layered config and custom pipelines, and a routing table. The detail moved
verbatim by line range into eight pages under `references/`: `venv.md`, `release-and-push.md`,
`windows-and-executables.md`, `output-format.md`, `shell-lint.md`, `pytest-and-markers.md`,
`gate-enforcement.md`, `troubleshooting.md`. Added content: the `include-package-data` key of
`[tool.bmk.nuitka]` and its bullet; a pipeline-overlay TOML example in section 6; a `No module
named pip` paragraph and a pyright-exclude paragraph in `venv.md`; two troubleshooting rows.
Frontmatter unchanged.

## PLAN
- [x] Skill type: reference. Test: compaction quote-back (haiku) on what survives a compaction,
      routing probes (SKILL.md alone: which page for task X) on opus and haiku, re-probed on the
      final text.
- [x] Ledger read (`skill_decisions.py show devops-bmk --kind rejected,removed --full` and the
      live list): the rejected entries (co-resolved env, lowered-floor churn, half-uploaded
      release, young-floor pins) stay rejected; no rule removed. Every live rule anchor still
      resolves after the move (`skill_decisions.py check devops-bmk`: 0 findings).
- [x] Router family vs reference pages: reference pages, since the bulk does not divide by
      language or domain (ledger `rejected` entry).

## RED
- [x] Size: `claude --plugin-dir <bmk checkout> plugin details bmk` printed `devops-bmk ~170
      ~37k`. Character offsets in the old body: section 3 at 26,219, "`release` does not bump"
      at 29,820, `MSG=` at 42,568, "Gate the bumped tree" at 43,918, all past the 20,000
      characters a compaction keeps.
- [x] haiku given the first 20,000 characters of the old skill (as re-attached after a
      compaction), six must-hold questions (release bumps?, what push commits, punctuation in a
      message, gate after bump, commit bmk's churn, release branch): 5 of 6 NONE, the sixth only
      partly answered.
- [x] Routing probe on the first router draft, opus and haiku, 14 tasks: both had no page for
      "pyright hangs for hours" (each guessed `output-format.md` from "a gate that hangs") and
      only inferred `venv.md` for "pip_audit fails: No module named pip". The skill had no text
      for either.

## GREEN
- [x] Commands executed before probing: the pipeline-overlay example resolved through bmk's own
      `resolve_python_pipeline` in a scratch project (`test` gains `licence-check` at order 45
      and loses `bandit`; `deploy` resolves to one `upload` stage); an invalid overlay through
      `bmk custom bad` exits 78 with `invalid [tool.bmk.pipelines.bad] overlay:`. The
      `include-package-data` claims were read against `nuitka/plan.py` (`_package_data_args`
      doctests, `with_data` defaulting to true without a table) and `nuitka/settings.py`.
      The pyright-exclude and pip claims were read against `venv.py`
      (`ensure_venv_typecheck_excluded`, `_pyright_excludes_to_extend`) and `tools.py` /
      `actions.py` (`ensure_audit_pip_argv`, `PipAuditAction`).
- [x] haiku quote-back on the router, the same six questions: 6 of 6 answered with a quote,
      on the first router and again on the final text.
- [x] Routing probe round 2, opus and haiku, 14 tasks: every task routed to its page or answered
      from SKILL.md. Gaps closed in REFACTOR round 1: push vs "files your tests rewrote"
      contradiction (router now says skip `push` in such a repo, restore, commit with git);
      dirty-tree refusal for an edit that belongs in the release; `ARGS=` stays for flags;
      `update_deps` runs first so its failure means pytest never ran; custom-pipeline format (TOML
      example); `make test` skips `integration` by default; `uv.lock` named in the churn bullet;
      the `ModuleNotFoundError` bullet narrowed to a traceback through bmk's entry point.
- [x] Round 2 haiku sent every symptom to `troubleshooting.md` by a new "start at
      troubleshooting" line whose rows lacked pyright and pip; the line now applies only to an
      error the routing table does not name, and the page gained both rows.
- [x] Final routing probe on the final text, opus and haiku, 14 tasks: 14 of 14 routed on both
      tiers, no NO MATCH; every remaining gap is answered in the page the task routes to (below).

## REFACTOR
- [x] Loss check: every non-blank old body line (1,114) found verbatim in SKILL.md or a page,
      except 32 expected misses: 27 lines whose "section N" or "above/below" reference now
      points at a page or at `SKILL.md`, two section 3 table cells repointed at
      `references/windows-and-executables.md`, the extended "`release` does not bump" lead, the
      "Further reading" intro and the old line 60 repoint.
- [x] Each page opens with a line pointing back to SKILL.md; every cross-file "section N" was
      repointed (grep for `section [0-9]` now hits only `SKILL.md, section 2/5` pointers).
- [x] Declined, covered in a page the router routes to: how to set an edit aside before a
      release (`release-and-push.md`, "Copy the edit aside (or `git stash push -m <name>`"); how
      far to bump past a burned version ("Bump to the next patch"); `bmk` not on PATH
      (`troubleshooting.md` row "`bmk: command not found`"); which page owns fixed-port
      collisions (`troubleshooting.md` row points at `venv.md`); `[MESSAGE...]` trailing words
      vs `MSG=` (`release-and-push.md`: "Pass anything beyond plain words, hyphens and commas
      ... as `MSG=\"...\"`"); `BMK_TEST_WORKERS` vs `BMK_TEST_ALL_WORKERS` (`venv.md`, the
      `[tool.scripts.test] workers` split between cells).
- [x] Declined, pre-existing text: the section 3 table's `[MESSAGE...]` and the `make push fix
      login bug` example beside the `MSG=` rule (plain words are allowed; the rule covers
      punctuation); "release from a checkout ON the default branch" reads as advice because a
      topic-branch release is not refused (`release-and-push.md` has the detail).
- [x] Declined, not verified: a double quote or `$` inside `MSG="..."`; the router keeps the
      read-back check (`git log -1 --format=%s`) instead of an unverified quoting rule.
- [x] Width and fence check: no added prose line over 100 columns outside tables in SKILL.md;
      the wide or split-span lines left in pages are verbatim old lines. ASCII only. Frontmatter
      parses with a YAML loader (`['description', 'name']`).
- [x] Latest-release finder over the skill directory: 8 hits, none skill history (error message
      text "previously used", "no longer empty", a third-party pytest behaviour, "the tool no
      longer has" about the tool).
- [x] Router stays inside a compaction: body 19,506 characters, the whole router survives.
- [x] Security: no secret, private host or path added; example host is `host.example`.
- [x] Decisions: d-20261204-2cf77302, d-20261204-6d6574ac, d-20261204-4b1f68a5, d-20261204-8e577734, d-20261204-e2d8baac

## Round 2 - the `envcheck` stage and the floor-kept line (2026-12-04)

Change: `references/gate-enforcement.md` gains an `envcheck` section; `envcheck` joins the
order-40 stage lists there and in `references/output-format.md`; `references/troubleshooting.md`
gains a row for an `[envcheck]` failure or `WinError 10106`; the router's gate-enforcement routing
row names `envcheck` (router now 19,998 characters, ~7.1k tokens; four routing cells shortened to
stay under 20,000). In `references/release-and-push.md` the line on a bmk release that lowered a
hand-raised floor is replaced by the current behaviour.

- [x] RED: the pre-split skill and the round-1 text contain `envcheck` zero times
      (`grep -c envcheck`), and the floor line described one bmk release, not the tool now.
- [x] Verified against the code before writing: `helpers/_envcheck.py` (exit 0/1/2, JSON keys
      `findings`/`files`, `error` on exit 2, unparsable files skipped with a stderr note),
      `helpers/_envscan.py` (the checked calls, the safe forms, fixtures from the same file then
      each `conftest.py` up to the project root, the transparent decorators),
      `tools.envcheck_argv` (`--output-format json` in JSON mode) and the registry
      (`Stage("envcheck", 40, ...)`). Ran the helper on a scratch project: `env={'PATH': '/bin'}`
      gave rc 1, kind `risky`, the documented keys. The floor line was checked against
      `_dependencies._floor_beyond_listed` (note `floor kept`, `blocks_lock` False).
- [x] Corrected from the proposed text: it checks the five `subprocess` calls and the two
      `asyncio.create_subprocess_*` calls (not every child-process call); fixtures are followed
      through each `conftest.py` up to the project root (not only the parent); the Windows
      symptom also includes `failed to get random numbers`; exit 2 adds an `error` key.
- [x] GREEN: opus and haiku, seven questions (what it checks, a `{"PATH": ...}` literal, opt-out,
      a conftest fixture two levels up, exit codes and JSON, `WinError 10106`, the floor kept):
      7 of 7 on both, each with a quote. Gap closed: the decorator rule read as excluding
      `@pytest.fixture`; the text now says a test's or fixture's parameter is looked up as a
      fixture and the decorator rule covers a helper's callers. Re-probe on the final text,
      opus, four questions (fixture two levels up, a `@click.command()` helper, exit 2, the
      order-40 stages): 4 of 4.
- [x] Declined: how to restructure a click helper (the finding's `remedy` names the merge at the
      call site); whether the `floor kept` ERROR changes the stage's exit status (not verified,
      so not claimed); fixtures from plugins or above the project root (the text says "up to the
      project root").
- [x] Loss check: 40 of 1,114 old lines missing, the 32 of round 1 plus 8 expected: the five
      lines of the replaced floor history and the three order-40 list lines now naming
      `envcheck`. Width check on added lines clean; ASCII only.
- [x] Decisions: d-20261204-573532e5, d-20261204-5f4c77dc

## Round 3 - the v5 probe's remaining gaps (2026-12-04)

- [x] Closed, verified in the code: "project root" is the directory bmk runs in, passed as
      `--project-dir` (`tools.envcheck_argv`); the `--human` output shape and summary line
      (`_envcheck._print_text`); the exit-2 `error` key is a one-line explanation
      (`_envcheck.main`); `@pytest.fixture` does not put a fixture's parameter out of view
      (`_envscan._is_test_or_fixture` looks it up as a fixture). The floor-kept note is an `[XX]`
      row of the dependency report, printed with `--human` and silent in JSON mode, and fails
      nothing (`_dependencies._check_fails` counts only OUTDATED and `blocks_lock`).
- [x] Declined: a remedy for a non-Python child hitting `WinError 10106` (envcheck checks only
      Python's `subprocess` and `asyncio` calls; the troubleshooting row's cause, an `env=`
      without `SystemRoot`, holds for any child); running from a subdirectory or a nested
      worktree (bmk runs at the project root through its Makefile); fixtures from plugins.
- [x] Re-probe on the final text, opus and haiku, five questions (project root, `--human`
      output, a fixture-filled parameter, the exit-2 JSON, the floor kept): opus 5 of 5; haiku 4
      of 5, answering the fixture question NONE while quoting the governing sentence, so the
      text now says outright that `@pytest.fixture` does not put the parameter out of view.
- [x] Loss check: 41 of 1,114, one more than round 2: the order-40 paragraph's next line in
      `output-format.md`, reflowed. Width check on added lines clean.
- [x] Decisions: d-20261204-a09b638f (supersedes d-20261204-5f4c77dc, whose anchor the
      rewording removed)
