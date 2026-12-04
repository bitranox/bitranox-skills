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
