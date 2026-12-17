# skill-writer checklist - compuse-toolbox (2026-12-11, queued contributions)

Entries: E001, E064, E065, E112, E113 (ci_wait), E009, E116, E192, E210, E211, E214, E223
(mutation_arm), E034 (anchor_edit), E052, E059 (gate), E058, E207 (conflict_resolve), E205, E206
(mdwrap). E229 deferred (a new PreToolUse hook, outside this skill).

- [x] Step 0b `skill_decisions.py show compuse-toolbox` run before the first edit; the
      Tools-table rule (one line per tool, full entry in references/tools.md) is kept: rows were
      extended, no tool added. d-20261106-8ccd6ce2 (rejected, gate --name help) was reopened on its
      own reopen_if (the same line misread again) and is superseded by a new rule entry.
- [x] Premises checked against the scripts: ci_wait does NOT give up on the first poll (it has a
      120 s `--appear-grace`); the reported no-runs came from the sha-filtered listing lagging.
      mutation_arm's battery baseline ran only the top-level tests; a cargo run of zero tests with
      rc 0 read as SURVIVED; pytest rc 5 was already INCONCLUSIVE. mdwrap's paragraph ran through a
      fence and its table check fired on a shell pipe inside it. conflict_resolve `--list` holds a
      3-line preview per side. anchor_edit replace-span keeps the end marker. gate.py printed
      ALL GATES PASSED with no word about files the gate rewrote.
- [x] Code: ci_wait falls back to the recent-runs listing matched on the full sha when the
      sha-filtered one is empty (and says so on stderr); mutation_arm names tests that failed before
      a timeout, names leftover state, runs every arm's tests in the battery baseline, treats a
      zero-test --cmd arm as INCONCLUSIVE, prints the battery spec layout in --help, and extends the
      KILLED BY ERROR note (fix the test; KeyError assert order); anchor_edit gains --include-end
      and says whether the end marker was kept; gate.py reads git status of each work tree before
      and after and prints `[CHANGED BY GATE]` above the verdict, and its --name help says to write
      --name after its --gate; conflict_resolve gains `--show N` and a duplicate-heading warning
      for both/both-theirs-first in Markdown; mdwrap ends a paragraph at a code fence and checks
      fences before table rows.
- [x] RED for the code: mutation_arm batteries (in the scratch dir) KILLED every arm: ci_wait 3/3,
      mutation_arm 6/6, gate 4/4, conflict_resolve 4/4, mdwrap 2/2; two arms first read KILLED BY
      ERROR and the tests were fixed to assert the outcome before indexing, then re-run KILLED;
      anchor_edit 2/2.
- [x] Tests: test_ci_wait, test_mutation_arm, test_anchor_edit, test_gate, test_conflict_resolve,
      test_mdwrap, test_skill_tools_index and the doc-reading tests: 983 passed; hook tests naming
      the jigs (fence walker parity, ci_watch, masked gate exit, git walkup): 519 passed.
- [x] GREEN (haiku, text-only probe over the edited SKILL.md bullet, tools.md and mutation-arms.md
      sentences, six scenarios): wrote `--gate "make test" --gate-cwd /repo --name "unit tests"`;
      "commit src/a.py first, then push"; "wait on that run with gh run watch <id>
      --exit-status"; TIMEOUT with a failed test "is then likely KILLED ... rerun with a --timeout
      above the longest wait"; "no ... get the full text with --show 2 ... write a file:
      replacement"; "no. The span stops before its end marker". Every rule applied.
- [x] Gaps declined from GREEN: the --log value and file: syntax are in --help and the existing
      rows; re-running the gate after committing the rewritten files is not needed (same tree).
- [x] Description unchanged; ASCII only; no host, repo or user name added; SKILL.md grew 443
      bytes (one bullet and one row example).
- [x] Decisions: d-20261211-7a450167
