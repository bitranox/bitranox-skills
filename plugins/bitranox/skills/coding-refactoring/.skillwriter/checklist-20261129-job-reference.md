# checklist - coding-refactoring: refactoring-job reference page

`references/refactoring-job.md` for a refactor that is the task itself: targets with their sources
(project lint config first, a research-based fallback), complexity and duplicate detectors, churn
ranking, duplicates, extract or inline, a simplification catalogue, module splits, judging the
result. SKILL.md gains a pointer sentence after the in-task rule, a reference table and
refactoring-job keywords in the description; the in-task rule itself is unchanged.

Decisions: d-20261129-79e484a0, d-20261129-789af87f, d-20261129-13eb5540, d-20261129-d93a01c1

## RED

- [x] Baseline probes, opus and haiku, given the router and the Python companion SKILL.md only,
      answering an 8-question refactoring-job scenario (2 cells; probe outputs kept outside the
      repo). Neither named a duplicate detector or a churn ranking; neither gave targets with a
      cited source, an extraction criterion or a module-split criterion. Both Skill gaps sections
      opened with "No numeric targets."; haiku: "Refactor-as-whole-task is silent."

## Commands

- [x] Every command in the reference page executed against a scratch sample (a git repo with a
      planted Python and Rust function over every target, a cross-file clone pair and a control
      file): ruff 0.17.6 (`--show-settings`, the C901/PLR selection, preview PLR1702 and the
      no-preview control that reports "no effect"), lizard 1.26.1 on Python and Rust, complexipy
      9.0.0, clippy 0.1.95 with the four `clippy.toml` keys (exit 0 with warnings), jscpd 5.4.3
      (exit 0 with three clones), pylint 4.1.4 R0801 (exit 8, message filed under the run's last
      file; an in-file clone missed), git 2.53.0 churn ranking. Each plant flagged, each control
      silent. PMD CPD is UNRUN and its row says so.

## Size

- [x] SKILL.md 1,740 to 1,828 words (limit 1,860, `len(text.split())`); description 489 to 544
      characters (limit +80, cap 1024); front matter parses with a YAML loader.
- [x] ASCII only; prose lines fit 100 columns; `skill_decisions.py check` 0 findings.

## Review fix round

- [x] The description phrase moved after "splitting a long function or module": placed early it
      pushed renaming, moving, name and splitting out of the 14 head tokens the keyword router
      keeps (`build_skill_triggers.py` MAX_HEAD). The rebuilt `skill_triggers.json` entry equals
      the pre-change entry; the new words reach the model through the listed description only.
- [x] The pointer opens with "These rules govern a refactor inside another task." so a reader
      does not take the refactoring job as a fourth case of the in-task list. SKILL.md now
      1,837 words, description 544 characters.

## Final review fix round

- [x] "Judge the result": no function over a target got worse, and the clone count did not rise
      and fell where clones were in scope (an Extract Function raises total complexity).
- [x] "Find the work": the Python and Rust command blocks are labelled, and the Rust block runs
      `uvx lizard -T nloc=25 -C 10 -a 7 <path>` (executed on a scratch `.rs` file: an 8-parameter
      function flagged, exit 1).
- [x] Targets: a limit is the project's only when its config file sets it; `--show-settings`
      prints tool defaults too.
- [x] Ranking: per-function history `git log -L :<function>:<file> -s --format=%h | grep -c .`,
      executed on functions in `plugins/bitranox/hooks/`; an indented Python method and a Rust
      method inside `impl` exit 128 "no match" until `.gitattributes` names `diff=python` or
      `diff=rust`, which the page says. No git history: rank by size and say so.
- [x] Size in "churn times size" is NLOC from lizard for a function, lines for a file; before
      numbers go in the job's report and the commit message body.
- [x] No Node and an in-file clone: read the file, report that no detector ran, no clone count.
- [x] SKILL.md "Duplicates that differ" and its mistakes row cover any difference ("even in one
      line"); the superseding rule d-20261129-d93a01c1 carries the new anchor.
- [x] Parameters: other languages have no fallback; the project or the reviewer decides.
- [x] PLR0912 and PLR0915 run at ruff's defaults (12 branches, 50 statements); every ruff
      command reads `uvx ruff check`, and each added Python command executed.
- [x] The test-edit line in "Judge the result" matches SKILL.md: a test file changes only where a
      moved or renamed name is imported.
- [x] [PMD-CPD] links the CPD page (HTTP 200); the pylint example reads
      `==<module>:[<start>:<end>]`.
- [x] `test_the_in_task_refactor_rule_is_unchanged` pins three bullets and each first line:
      with mutation_arm, a fourth bullet and a rewritten bullet both SURVIVED the old test and
      are KILLED by the new one, baseline green first and last.
- [x] Both ledger anchors in the page stay verbatim; `skill_decisions.py check` 0 findings.
- [x] Reference page 1,999 words (limit 2,000), SKILL.md 1,837 (limit 1,860); description
      unchanged; ASCII only; prose lines fit 100 columns.

## GREEN

- [x] The same 8-question scenario as RED, opus and haiku, given the router, the Python companion
      and the reference page (2 cells, probe outputs kept outside the repo), run once before and
      once after the final review fixes. Both tiers now name a duplicate detector, rank by churn
      times size, read the project's lint config before the fallback targets, measure with
      lizard or complexipy, diff the copies and read their history before merging, record
      before and after numbers, and split a module by change coupling.
- [x] Gaps the first GREEN run named and the fixes closed: `--show-settings` printing tool
      defaults, no per-function ranking for a one-file job, no detector for a clone inside one
      file without Node, "differ in one line" read as one-line only. The final run no longer
      names them. Gaps left to the reader's judgement and named in neither text on purpose: an
      "80% alike" threshold, "shorter" against "readable", ordering items with no history.
- [x] Routing arm, opus and haiku, given the router and the Python companion only, asked what to
      read before a refactor that is the whole task: both name `references/refactoring-job.md`
      from the router's pointer.

## Failure-modes fix round

Reference page only; SKILL.md and the description are unchanged. Each command was run on a
scratch repo against a control that must answer differently.

- [x] F1a: `git rev-parse --is-shallow-repository` added; true on a `--depth 1` clone, false on
      its source; a shallow clone ranks by size alone.
- [x] F1b: `git log --follow` counts one file across a rename (7 commits against 2 without);
      `-L` already follows renames, which the page now says.
- [x] F1c: `-L :parse:` counted `parse_header` (2) instead of `parse` (5); the page anchors on
      `':def <function>(:<file>'` (5) and Rust `':fn <function>[(<]:<file>'` (4 against 2).
      The suggested `':^\s*def parse\b:'` form exited 128 "no match" and is not used.
- [x] F2: `--ignore-noqa` and `--config 'lint.per-file-ignores = {}'` each reveal a waived
      PLR0913 the plain run hides; `extend-per-file-ignores` survives both and needs
      `--isolated`. The two ruff runs merged into one `--preview` run (same findings as the
      stable run). Rust: `#[allow]` and `#[expect]` hide a lint from `-W`; the grep finds both.
- [x] F3: one line before the commands: the numbers are fallbacks, the project's value wins.
- [x] F4: POSIX shell (Git Bash) and `pipx run` / `python -m pip install` named; both ran lizard.
- [x] F5: flake8 `max-complexity` files and the older `[tool.ruff]` sections listed; ruff 0.17.6
      still reads `[tool.ruff.mccabe]` (C901 fires at 1, a control without it passes).
- [x] F7: the test bullet names imports, calls of a changed signature and moved patch targets
      as the only test edits, the inlined helper's tests deleted in the dead-code commit, and
      the report lists every test edit or deletion; it matches SKILL.md "Move in steps" and the
      Python companion's patch-target rule.
- [x] Word budget paid by trimming prose and turning the catalogue table into a list: reference
      page 1,999 words (limit 2,000); both ledger anchors verbatim.
