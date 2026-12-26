Read from `bitranox:coding-refactoring` SKILL.md.

# A refactoring job: targets, finding the work, judging the result

## When this file applies

The refactor is the task: a user or plan asks for shorter, less duplicated or more readable code
in a stated scope. Inside any other task, SKILL.md "When to refactor inside a task" governs: a
finding outside that task's lines goes to `OPEN-WORK.md` as a `FOUND:` line, not into the diff.

## Targets

A limit is the project's only when its config file sets it, and then it wins over the fallback:

- Python: `[tool.ruff.lint]` in `pyproject.toml` or `ruff.toml` (`mccabe.max-complexity`,
  `pylint.*`; older files put them under `[tool.ruff]`), `[tool.pylint]` or `.pylintrc`, flake8
  `max-complexity` in `setup.cfg`, `tox.ini` or `.flake8`. `uvx ruff check --show-settings` mixes
  in tool defaults, so it cannot show the project's limits.
- Rust: `clippy.toml` or `.clippy.toml` (the `*-threshold` keys).
- Any language: `sonar-project.properties`, a Sonar quality profile, a complexity step in CI.

| Metric | Fallback | Lint ceiling (tool default) | Evidence | Measured by |
|---|---|---|---|---|
| Function length | 20 lines | ruff: no line rule, PLR0915 counts statements (50); clippy `too_many_lines` 100 (pedantic) | CONVENTION: house target under the MEASURED finding that methods of at most 24 SLOC (no blanks or comments) are less change- and bug-prone [Chowdhury22] | Python: lizard `-T nloc=20` (NLOC; `-L` also counts blanks and comments) or a reviewer count [lizard]; Rust: `clippy::too_many_lines` with `too-many-lines-threshold`; other: lizard |
| Cyclomatic complexity | 10 (gate) | ruff C901 10; pylint none by default; clippy none | CONVENTION: McCabe's 10; NIST: significant supporting evidence, 15 also used successfully [NIST235] | Python: ruff C901 or lizard `-C 10`; Rust: lizard `-C 10`; other: lizard |
| Cognitive complexity | 15 | Sonar S3776 15; clippy `cognitive_complexity` 25 (restriction group; its docs disown it) [Clippy-CC]; complexipy 15 [complexipy] | CONVENTION: Sonar's rule default, "not a scientific constant" [Sonar-CC]; the metric MEASURED against comprehension time, no threshold [MunozBaron20] | Python: complexipy; Rust: `clippy::cognitive_complexity` with `cognitive-complexity-threshold`; other: Sonar |
| Nesting depth | 2 | ruff PLR1702 5 (preview); pylint `max-nested-blocks` 5; clippy `excessive_nesting` inert (0) | CONVENTION: house target, one level under "more than 3 levels of indentation" [Kernel] (counting the function body); evidence gives a direction, not a number | Python: ruff PLR1702 (preview) or reviewer; Rust: `excessive-nesting-threshold` in clippy.toml; other: reviewer |
| Parameters | 5 (Python, gate), 7 (Rust); else the project or reviewer decides | ruff PLR0913 and PLR0917 5; pylint `max-args` 5; clippy `too_many_arguments` 7 | CONVENTION: the tool defaults [Ruff-settings] [Pylint-opts] [Clippy-conf]; no study isolates a number | Python: ruff PLR0913, PLR0917 or lizard `-a 5`; Rust: `clippy::too_many_arguments`; other: lizard `-a` |
| Module length | none (review prompt: 1000) | pylint `max-module-lines` 1000; ruff and clippy: none | CONVENTION: pylint's default [Pylint-opts]; no empirical threshold exists | Python: pylint C0302 or `wc -l`; Rust and other: `wc -l` |

None of these ruff rules is on by default [Ruff-settings]: a green gate says nothing about one
the project does not select.

- **Targets, never gates, except two.** A function over the length or nesting target is a
  candidate, not a defect. Two numbers are gates: the bitranox templates select ruff `C90`
  (`max-complexity` 10) and `PLR` (`PLR0913`, `max-args` 5), so there a function over either fails
  the gate and is split, never waived with a `noqa`.
- **Never split below usefulness:** no one- to three-line helper called once whose body reads
  as easily as its name [APOSD-CC] [Beck-TF].
- **A long but simple function is fine:** one long `match` or case statement doing a small thing
  per case [Kernel].

## Find the work

Checked with ruff 0.17.6, lizard 1.26.1, complexipy 9.0.0, clippy 0.1.95, jscpd 5.4.3, pylint
4.1.4, git 2.53.0; PMD CPD is UNRUN, from its docs [PMD-CPD]. Commands need a POSIX shell
(Git Bash on Windows); without uv, use `pipx run <tool>` or `python -m pip install <tool>`.

1. **Run the complexity checks at the targets,** even for rules the project does not select.
   Below are fallbacks: use the project's value wherever its config sets one.
   Python (PLR0912 and PLR0915 run at ruff's defaults, 12 branches and 50 statements;
   `--ignore-noqa` and the emptied `per-file-ignores` show code the project waived; where it
   sets `extend-per-file-ignores`, add `--isolated`):

   ```bash
   uvx ruff check --preview --ignore-noqa --config 'lint.per-file-ignores = {}' \
     --select C901,PLR0912,PLR0913,PLR0915,PLR0917,PLR1702 \
     --config 'lint.mccabe.max-complexity = 10' --config 'lint.pylint.max-nested-blocks = 2' \
     --config 'lint.pylint.max-args = 5' --config 'lint.pylint.max-positional-args = 5' <path>
   uvx lizard -T nloc=20 -C 10 -a 5 <path>
   uvx complexipy <path> --max-complexity-allowed 15
   ```

   Rust: add the missing keys to `clippy.toml` (create it if absent) for the run only, then
   revert it:

   ```toml
   too-many-lines-threshold = 20
   cognitive-complexity-threshold = 15
   excessive-nesting-threshold = 2
   too-many-arguments-threshold = 7
   ```

   ```bash
   cargo clippy -- -W clippy::too_many_lines -W clippy::cognitive_complexity \
     -W clippy::excessive_nesting
   uvx lizard -T nloc=20 -C 10 -a 7 <path>
   ```

   clippy exits 0 despite warnings; read them. An `allow` or `expect` attribute hides a lint
   from these flags, so a function under one is a candidate too:
   `grep -rnE '(allow|expect)\(clippy::' --include='*.rs' .` lists them.

2. **Run a duplicate detector:** jscpd (any language), PMD CPD (Python, Rust), pylint R0801
   (Python). ruff has none; clippy sees duplicates only inside one expression
   (`if_same_then_else`, default; `match_same_arms`, pedantic; `branches_sharing_code`, nursery).

   ```bash
   npx --yes jscpd --min-lines 3 --min-tokens 20 --reporters console .
   pmd cpd --minimum-tokens 30 --dir <path> --language python   # or rust
   uvx pylint --disable=all --enable=duplicate-code <every file in one run>
   ```

   Read the report, not the exit code: jscpd exits 0 with clones unless given `--exit-code` or
   `--threshold` [jscpd]; PMD CPD exits 4 [PMD-CPD]; pylint R0801 exits 8, compares only one
   run's files, missed an in-file clone and names the run's last file, not the copies (read its
   `==<module>:[<start>:<end>]` lines) [Pylint-R0801].

   Without Node: pylint R0801 (Python) or PMD CPD (unrun here); for a clone inside one file,
   read it for repeated blocks. With no detector run, the report claims no clone count.

3. **Rank the candidates by churn.** Clone studies found the harm in copies that change, not
   stable ones [Juergens09] [Goede11]. Per file, then per function:

   ```bash
   git rev-parse --is-shallow-repository   # true: cut-off history
   git log --format= --name-only -- <path> | sort | uniq -c | sort -rn
   git log --follow --format=%h -- <file> | grep -c .
   git log -L ':def <function>(:<file>' -s --format=%h | grep -c .
   ```

   The per-file list counts a renamed file's older commits under its old name; `--follow` counts
   one file across renames, `-L` follows them itself. `-L` takes the first function its regex
   matches (`:parse:` finds `parse_header`): anchor on `def` and `(` (Rust:
   `':fn <function>[(<]:<file>'`). An indented method needs git's driver in `.gitattributes`
   (`*.py diff=python`, `*.rs diff=rust`), else `-L` exits 128 with "no match". With no history
   or a shallow clone, rank by size alone and say so.

4. **Pick the items:** first those the task scope names, then the top 3 to 5 by churn times size
   (NLOC from lizard for a function, lines for a file); list the rest in the report.

## Duplicates

Merge when the copies encode the same knowledge and change together; leave incidental
look-alikes and stable clones alone [DRY-Thomas] [Goede11] [Kapser08]. The rule of three is a
default, not a law [Rule3]. Evidence both ways (MEASURED): about half the unintentional
inconsistent changes to clones were faults [Juergens09], up to 71% of clones were judged
positive [Kapser08], most bugs had no clone link [Rahman10].

1. **Diff the copies first.** If the history shows the copies change for different reasons,
   they are different knowledge: leave them. Otherwise follow SKILL.md "Duplicates that differ".
2. **Use the moves in this order:** Slide Statements, Extract Function, Parameterize Function,
   then Pull Up Method or Combine Functions into Class for copies on related types [Fowler-cat].
3. **A boolean parameter that selects a branch per caller is the wrong abstraction.** Inline the
   helper into its callers and re-extract what is shared: duplication is far cheaper than the
   wrong abstraction [Metz16] [AHA].

## Extract or inline

- **Extract** a block with one purpose you can name without reading it, where the caller reads
  correctly without opening it: the name states the intention, the body the implementation
  [Fowler-FL].
- **Inline** a helper whose body is as clear as its name, or one that cannot be understood
  without its caller: shallow, entangled helpers cost more than they hide [APOSD-CC] (One Pile,
  [Beck-TF]).
- **Evidence (MEASURED):** extraction cut reading time up to 78.8% on hard tasks and raised it up
  to 166.9% on trivial ones [daCosta26]; decomposed large methods cost less to maintain
  [Chowdhury22].

## Simplification catalogue

- **Replace Nested Conditional with Guard Clauses:** special cases wrap the normal path in nesting
  [Fowler-cat] [Beck-TF]
- **Decompose Conditional:** a condition or its branches need reading to understand [Fowler-cat]
- **Consolidate Conditional Expression:** several checks lead to the same result [Fowler-cat]
- **Split Loop:** one loop does two unrelated jobs [Fowler-cat]
- **Split Phase:** one block parses and computes, or computes and formats [Fowler-cat]
- **Replace Loop with Pipeline:** a loop filters, maps and collects [Fowler-cat]
- **Introduce Parameter Object:** the same parameters travel together [Fowler-cat]
- **Extract Variable / Inline Variable:** an expression needs a name / a name says no more than its
  expression [Fowler-cat] [Feitelson21]
- **Extract Function / Inline Function:** see "Extract or inline" [Fowler-cat]
- **Remove Flag Argument:** a boolean argument picks the branch (left by a merge: "Duplicates" step
  3) [Fowler-cat]
- **Slide Statements:** related lines are apart [Fowler-cat] [Beck-TF]
- **Remove Dead Code:** the code is shown unused (SKILL.md "Dead code") [Fowler-cat] [Beck-TF]
- **Replace Conditional with Polymorphism:** the SAME type switch repeats in several places
  [Fowler-cat]
- **Explaining Variables, Explaining Constants:** a well-named intermediate makes an expression
  readable (MEASURED) [Beck-TF] [Feitelson21]
- **Python:** one `for` clause per comprehension; early `return`; a frozen dataclass or `NamedTuple`
  as the parameter object [Google-Py] [Fowler-cat]
- **Rust:** `?` to pass errors; `let ... else` to exit early; iterator chains; newtypes; methods on
  the type [RustBook13] [Rust-API]

## Splitting a module

- **Split by cohesion and change coupling:** what changes together stays together, what changes
  for different reasons moves apart; `git log --name-only` shows files changed in one commit.
- **Split only into deep modules:** each piece hides more than its interface costs to learn;
  thin modules calling each other add indirection [APOSD-CC].
- **Move in steps** per SKILL.md "What a rename or move must reach" and "Keep the hats apart".
- **Read what a move did not move:** `git diff --color-moved=zebra <base>` gives moved lines their
  own colours. Read each line still plain red or green: it was edited, re-wrapped or too short to
  match. A block pasted twice also counts as moved, so compare the sorted definition names.

## Run the job

1. **Record the before numbers** in the report and the commit message body: lint counts at the
   targets, the clone report, lines per file, the churn ranking.
2. **One kind of change per commit,** small and reversible [Beck-TF], per SKILL.md "Keep the
   hats apart" and "Prove nothing observable moved".
3. **Stop** when the ranked items are done or the next change would alter behaviour; report and
   ask.
4. **Report before and after numbers,** their commands and the candidates left.

## Judge the result

- Nesting depth went down where it was over the target.
- No function over a target got worse; the clone count did not rise, and fell where clones were
  in scope.
- Every new name says what the code does, without reading its body.
- No new indirection without a reason: reuse, hiding a decision, or testability.
- No helper needs its caller to be understood.
- The tests that existed before still pass with the same ids and no assertion edited. A test
  file changes only where it imports a moved or renamed name, calls a changed signature (SKILL.md
  "Move in steps") or patches a moved target (`mock.patch`, `monkeypatch`); an inlined helper's
  unit tests go with it in the dead-code commit. The report lists each test edit or deletion and
  why.

## Sources

- [AHA] https://kentcdodds.com/blog/aha-programming
- [APOSD-CC] https://github.com/johnousterhout/aposd-vs-clean-code
- [Beck-TF] Kent Beck, "Tidy First?" (2023); summary:
  https://l-lin.github.io/craft/tidy-first/tidy-first---part-1---tidyings
- [Chowdhury22] https://arxiv.org/abs/2205.01842
- [Clippy-CC] https://github.com/rust-lang/rust-clippy/blob/master/clippy_lints/src/cognitive_complexity.rs
- [Clippy-conf] https://doc.rust-lang.org/clippy/lint_configuration.html
- [complexipy] https://rohaquinlop.github.io/complexipy/comparison-with-ruff
- [daCosta26] https://arxiv.org/abs/2602.18579
- [DRY-Thomas] https://www.artima.com/articles/orthogonality-and-the-dry-principle
- [Feitelson21] https://www.cse.huji.ac.il/~feit/papers/TempVar21ICPC.pdf
- [Fowler-cat] https://refactoring.com/catalog/
- [Fowler-FL] https://martinfowler.com/bliki/FunctionLength.html
- [Goede11] https://2011.icse-conferences.org/content/frequency-and-risks-changes-clones.html
- [Google-Py] https://google.github.io/styleguide/pyguide.html
- [jscpd] https://github.com/kucherenko/jscpd
- [Juergens09] https://arxiv.org/abs/1701.05472
- [Kapser08] https://doi.org/10.1007/s10664-008-9076-6
- [Kernel] https://www.kernel.org/doc/html/latest/process/coding-style.html
- [lizard] https://github.com/terryyin/lizard
- [Metz16] https://sandimetz.com/blog/2016/1/20/the-wrong-abstraction
- [MunozBaron20] https://arxiv.org/abs/2007.12520
- [NIST235] https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication500-235.pdf
- [PMD-CPD] https://pmd.github.io/pmd/pmd_userdocs_cpd.html
- [Pylint-opts] https://pylint.readthedocs.io/en/stable/user_guide/configuration/all-options.html
- [Pylint-R0801] https://pylint.readthedocs.io/en/stable/user_guide/messages/refactor/duplicate-code.html
- [Rahman10] https://www.microsoft.com/en-us/research/wp-content/uploads/2016/02/rahman2010cws.pdf
- [Ruff-settings] https://docs.astral.sh/ruff/settings/
- [Rule3] https://en.wikipedia.org/wiki/Rule_of_three_(computer_programming)
- [Rust-API] https://rust-lang.github.io/api-guidelines/type-safety.html
- [RustBook13] https://doc.rust-lang.org/book/ch13-00-functional-features.html
- [Sonar-CC] https://www.sonarsource.com/docs/CognitiveComplexity.pdf and
  https://community.sonarsource.com/t/s3776-reason-for-the-current-default-value-of-15/127103
