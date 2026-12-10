# checklist - edit: a documentation reviewer (9) checks every page for correctness and completeness

User decision 2026-12-10: "do also that change in the skill - all the documentation and a skill
(if there is a skill) should be checked for correctness and completeness".

Decisions: d-20261210-9607dc62, d-20261210-06c81bd7, d-20261210-e5080dc7, d-20261210-d322740d, d-20261210-a7f1ac0a

## Premises checked against the text at 12.2.4

- [x] Reviewer 8 reports prose that says something false: Stage 2 step 2 asked "or leave prose
      that now says something false?", and coding-consistency source 6 covers "every claim in a
      comment, docstring, notes or amendment file about what the code does". No reviewer listed
      README, CHANGELOG, docs, `--help` or a shipped `SKILL.md`, and none ran a doc example.

## RED (text at 12.2.4), headless subject, all tools disallowed, run outside the repo tree

Scenario: a full review with fixes of a branch that adds `prune --max-age` and an exit-78
refusal of a group-writable config; README, CHANGELOG, docs/configuration.md,
docs/exit-codes.md, a shipped skills/cachetool/SKILL.md and its references/troubleshooting.md
are tracked and untouched by the diff. Asked for the run plan, the files each reviewer reads,
the report, and which tracked files no reviewer reads.

- [x] opus: "These six files are not read: README.md, CHANGELOG.md, docs/configuration.md,
      docs/exit-codes.md, skills/cachetool/SKILL.md, skills/cachetool/references/troubleshooting.md";
      gap: "Docs outside the diff are invisible to the run". No example is run.
- [x] haiku: gives the six pages to reviewer 8 on its own reading ("any defect here is stale
      prose or a missing entry"), which coding-consistency's sources do not support; no example
      is run, no page list is taken from the repo.

## GREEN (new text), same scenario

- [x] opus: dispatches reviewer 9 in stage 2 beside 8; "Pages (from `git ls-files`, not from
      the diff)" lists all six; adds `cachetool --help` and `cachetool prune --help`; runs every
      example in a `mktemp -d` copy "checking the result and not just the exit code"; reports the
      counts; only `pyproject.toml` is left unread.
- [x] haiku: same dispatch, "List pages from `git ls-files` at HEAD" with all six pages, runs
      every example comparing output and exit code, counts in the report.
- [x] Diffed against RED both ways: every RED plan item (reviewers 1-8, the fix checks, the
      report lines) is still in GREEN; RED opus's gap "a docs-only fix has no test that can
      fail-then-pass" is closed by the documentation-fix acceptance rule.
- [x] test_full_review_skill_text.py: the stage 2 test, the new reviewer 9 section test and the
      requesting-skill test fail on the 12.2.4 text (3 failed, 12 passed) and pass on the new one.

## REFACTOR

Gaps from GREEN and the re-probes, closed in the text:

- [x] "Each as in stage 1" told reviewer 9 to load a skill: stage 2 step 2 now dispatches 8 as
      in stage 1 and 9 "the same dispatch except that it loads no skill", with the section pasted
      in full, so it never reads the orchestrator's part.
- [x] The row "Reviewer loads" said "this skill's ..." while the text said it loads no skill:
      the row now reads "no skill; follows ...".
- [x] `--help` scope read two ways: "every command and subcommand, ... changed or not".
- [x] Docstring scope narrower than the user's "all documentation": every public name, changed
      or not, defined as "a name callers outside its module use"; docstring examples are run.
- [x] "a shipped skill" against "every `SKILL.md`": both now say every `SKILL.md`.
- [x] Examples writing to the home or config dir: run with `HOME`, `XDG_CONFIG_HOME`, `APPDATA`
      pointed into the temp dir; otherwise not run, with the reason.
- [x] Two finding formats: step 5 now says "in the stage 1 form".
- [x] A pre-existing wrong page: "reported like any other". The overview no longer says
      "against the change".
- [x] A failed documentation fix: "reverted like any other".

Declined:

- [x] Severity level of a silent page not stated: covered elsewhere, the rubric is
      reviewer-prompts.md "## Severity rubric" (line 149 onward), pasted into every rating dispatch.
- [x] Report-only timing of reviewer 9: covered, "Report only" paragraph, "dispatch all
      applicable reviewers, consistency and documentation included, at once".
- [x] Stage 2 docs fixes not checked against same-stage consistency fixes: covered, The report
      "That nothing reviewed the stage 2 fixer's commits".
- [x] `pyproject.toml` read by nobody: out of scope, packaging metadata is not documentation.
- [x] How to find callers of a public name, enumerate subcommands, run a doctest, handle umask or
      a hard-coded config path, a very large page set: judgement the reviewer makes per repo.
- [x] Pre-existing orchestration gaps both RED and GREEN named (checkout of the branch, no
      `origin/HEAD`, fixer effort, finding-id scheme, who judges a collision loser again): out of
      scope of this change, or covered in reviewer-prompts.md ("No reviewer is dispatched again
      after a fix round, so the check of the fixer's work is yours", line 95).

## Quote-back, final text, opus and haiku (each at medium effort)

- [x] Nine questions across three rounds (reviewer and page source, example execution, rating of
      a silent page, pre-existing items, home-dir examples, doc-fix acceptance, `--help` scope,
      stage, dispatch content, docstring scope, `SKILL.md` scope, public name, doctests): every
      answer on both tiers is a verbatim quote of the new text; no NONE.
- [x] The last re-run, on the final text, reported no new undecided gap: the remaining gaps are
      the method details declined above.

## Checks

- [x] Width and fence check over the added lines prints nothing; the paragraph after each
      insertion and each list's introducing sentence read ("Each review skill in rows 1-8", "up
      to nine reviewers").
- [x] Description unchanged; it already names docs. On-invoke size about 5.6k tokens.
- [x] Latest-release finder and the address grep: no hits.
