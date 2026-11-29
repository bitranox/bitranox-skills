Read from `bitranox:coding-refactoring` SKILL.md for a refactoring job.

# A refactoring job: targets, finding the work, judging the result

Keys in square brackets resolve under "Sources".

## When this file applies

The refactor is the task itself: a user or plan asks for shorter functions, less duplication or
more readable code in a stated scope. Inside any other task SKILL.md "When to refactor inside a
task" governs and this page does not widen it: a finding outside the lines that task changes goes
to `OPEN-WORK.md` as a `FOUND:` line, not into the diff.

## Targets

A project target wins over every fallback below, and a limit is the project's only when its
config file sets it:

- Python: `[tool.ruff.lint]` in `pyproject.toml` or `ruff.toml` (`mccabe.max-complexity`,
  `pylint.*`), `[tool.pylint]` or `.pylintrc`. `uvx ruff check --show-settings` prints tool
  defaults too, so it cannot show which limits the project set.
- Rust: `clippy.toml` or `.clippy.toml` (the `*-threshold` keys).
- Any language: `sonar-project.properties`, a Sonar quality profile, a complexity step in CI.

Where the project sets none, use the fallback.

| Metric | Fallback | Lint ceiling (tool default) | Evidence | Measured by |
|---|---|---|---|---|
| Function length | 25 lines | ruff: no line rule, PLR0915 counts statements (50); clippy `too_many_lines` 100 (pedantic) | CONVENTION: rounded from the MEASURED finding that methods of 24 SLOC or fewer are less change- and bug-prone (SLOC excludes blanks and comments) [Chowdhury22] | Python: lizard `-T nloc=25` (NLOC; `-L` also counts blanks and comments) or a reviewer count [lizard]; Rust: `clippy::too_many_lines` with `too-many-lines-threshold`; other: lizard |
| Cyclomatic complexity | 10 | ruff C901 10; pylint none by default; clippy none | CONVENTION: McCabe's 10; NIST: significant supporting evidence, 15 also used successfully [NIST235] | Python: ruff C901 or lizard `-C 10`; Rust: lizard `-C 10`; other: lizard |
| Cognitive complexity | 15 | Sonar S3776 15; clippy `cognitive_complexity` 25 (restriction group; its docs disown it) [Clippy-CC]; complexipy 15 [complexipy] | CONVENTION: Sonar's rule default, "not a scientific constant" [Sonar-CC]; the metric MEASURED against comprehension time, no threshold [MunozBaron20] | Python: complexipy; Rust: `clippy::cognitive_complexity` with `cognitive-complexity-threshold`; other: Sonar |
| Nesting depth | 3 | ruff PLR1702 5 (preview); pylint `max-nested-blocks` 5; clippy `excessive_nesting` inert (0) | CONVENTION: "more than 3 levels of indentation" is too many [Kernel] (it counts the function body, so block depth maps approximately); evidence gives a direction, not a number | Python: ruff PLR1702 (preview) or reviewer; Rust: `excessive-nesting-threshold` in clippy.toml; other: reviewer |
| Parameters | 5 (Python), 7 (Rust); other languages: none, the project or reviewer decides | ruff PLR0913 and PLR0917 5; pylint `max-args` 5; clippy `too_many_arguments` 7 | CONVENTION: the tool defaults [Ruff-settings] [Pylint-opts] [Clippy-conf]; no study isolates a number | Python: ruff PLR0913, PLR0917 or lizard `-a 5`; Rust: `clippy::too_many_arguments`; other: lizard `-a` |
| Module length | none (review prompt: 1000) | pylint `max-module-lines` 1000; ruff and clippy: none | CONVENTION: pylint's default [Pylint-opts]; no empirical threshold exists | Python: pylint C0302 or `wc -l`; Rust and other: `wc -l` |

None of these ruff rules is in ruff's default set [Ruff-settings]: a green gate says nothing
about them.

- **Targets, never gates.** A function over a target is a candidate, not a defect.
- **Never split below usefulness:** no one- to three-line helper called once whose body reads
  as easily as its name [APOSD-CC] [Beck-TF].
- **A long but simple function is fine:** one long `match` or case statement that does a small
  thing per case [Kernel].

## Find the work

Checked with ruff 0.17.6, lizard 1.26.1, complexipy 9.0.0, clippy 0.1.95, jscpd 5.4.3, pylint
4.1.4, git 2.53.0; PMD CPD is UNRUN, from its docs [PMD-CPD].

1. **Run the complexity checks with the targets on the command line** (the project's value,
   else the fallback), even for rules the project does not select.
   Python (PLR0912 and PLR0915 run at ruff's defaults, 12 branches and 50 statements):

   ```bash
   uvx ruff check --select C901,PLR0912,PLR0913,PLR0915,PLR0917 \
     --config 'lint.mccabe.max-complexity = 10' \
     --config 'lint.pylint.max-args = 5' --config 'lint.pylint.max-positional-args = 5' <path>
   uvx ruff check --preview --select PLR1702 --config 'lint.pylint.max-nested-blocks = 3' <path>
   uvx lizard -T nloc=25 -C 10 -a 5 <path>
   uvx complexipy <path> --max-complexity-allowed 15
   ```

   Rust: add the missing keys to `clippy.toml` (create it if absent) for the run only, then
   restore or delete it:

   ```toml
   too-many-lines-threshold = 25
   cognitive-complexity-threshold = 15
   excessive-nesting-threshold = 3
   too-many-arguments-threshold = 7
   ```

   ```bash
   cargo clippy -- -W clippy::too_many_lines -W clippy::cognitive_complexity \
     -W clippy::excessive_nesting
   uvx lizard -T nloc=25 -C 10 -a 7 <path>
   ```

   clippy exits 0 despite warnings; read them.

2. **Run a duplicate detector.** jscpd: any language; PMD CPD: Python and Rust; pylint
   R0801: Python. ruff has no duplicate rule; clippy sees duplicates only inside one
   expression (`if_same_then_else`, default; `match_same_arms`, pedantic; `branches_sharing_code`,
   nursery).

   ```bash
   npx --yes jscpd --min-lines 3 --min-tokens 20 --reporters console .
   pmd cpd --minimum-tokens 30 --dir <path> --language python   # or rust
   uvx pylint --disable=all --enable=duplicate-code <every file in one run>
   ```

   Read the report, not the exit code: jscpd exits 0 even with clones unless given `--exit-code`
   or `--threshold` [jscpd], PMD CPD exits 4 on duplicates [PMD-CPD], and pylint R0801 exits 8,
   compares only files of one run, missed an in-file clone, and names the run's last file, not
   the copies (read its `==<module>:[<start>:<end>]` lines) [Pylint-R0801].

   No Node means pylint R0801 (Python) or PMD CPD (unrun here); for a clone inside one file,
   read the file for repeated blocks. With no detector run, the report says so and claims no
   clone count.

3. **Rank the candidates by how often they change.** The clone studies found the harm in copies
   that change, not in stable ones [Juergens09] [Goede11]. Per file, then per function:

   ```bash
   git log --format= --name-only -- <path> | sort | uniq -c | sort -rn
   git log -L :<function>:<file> -s --format=%h | grep -c .
   ```

   `-L` finds an indented method only when `.gitattributes` names git's driver
   (`*.py diff=python`, `*.rs diff=rust`); otherwise it exits 128 with "no match". With no git
   history, rank by size alone and say so in the report.

4. **Pick the items:** first those the task scope names, then the top 3 to 5 by churn times size
   (NLOC from lizard for a function, lines for a file); list the rest in the report.

## Duplicates

Merge when the copies encode the same knowledge and change together; leave incidental
look-alikes and stable clones alone [DRY-Thomas] [Goede11] [Kapser08]. The rule of three is a
default, not a law [Rule3]. Evidence both ways: 52% of clone
groups were inconsistent and about half of unintentional inconsistent changes were faults
(MEASURED [Juergens09]), while up to 71% of clones were judged positive (MEASURED [Kapser08]) and
most bugs had no link to clones (MEASURED [Rahman10]).

1. **Diff the copies first.** If the history shows the copies change for different reasons,
   they are different knowledge: leave them. Otherwise follow SKILL.md "Duplicates that differ".
2. **Use the moves in this order:** Slide Statements (shared lines together), Extract Function,
   Parameterize Function, then Pull Up Method or Combine Functions into Class for copies on
   related types [Fowler-cat].
3. **A boolean parameter that selects a branch per caller is the wrong abstraction.** Inline the
   helper into its callers and re-extract what is really shared: duplication is far cheaper
   than the wrong abstraction [Metz16] [AHA].

## Extract or inline

- **Extract** a block with one purpose that you can name without reading it, where the caller
  reads correctly without opening it: the name states the intention, the body the implementation
  [Fowler-FL].
- **Inline** a helper whose body is as clear as its name, or one that cannot be understood
  without its caller: shallow, entangled helpers cost more than they hide [APOSD-CC] (One Pile,
  [Beck-TF]).
- **Evidence:** extraction cut reading time by up to 78.8% on hard tasks and raised it by up to
  166.9% on trivial ones (MEASURED [daCosta26]); decomposed large methods were cheaper to maintain
  than one large method (MEASURED [Chowdhury22]).

## Simplification catalogue

| Refactoring                                   | Use when                                                                                                       | Source                     |
|-----------------------------------------------|----------------------------------------------------------------------------------------------------------------|----------------------------|
| Replace Nested Conditional with Guard Clauses | special cases wrap the normal path in nesting                                                                  | [Fowler-cat] [Beck-TF]     |
| Decompose Conditional                         | a condition or its branches need reading to understand                                                         | [Fowler-cat]               |
| Consolidate Conditional Expression            | several checks lead to the same result                                                                         | [Fowler-cat]               |
| Split Loop                                    | one loop does two unrelated jobs                                                                               | [Fowler-cat]               |
| Split Phase                                   | one block parses and computes, or computes and formats                                                         | [Fowler-cat]               |
| Replace Loop with Pipeline                    | a loop filters, maps and collects                                                                              | [Fowler-cat]               |
| Introduce Parameter Object                    | the same parameters travel together                                                                            | [Fowler-cat]               |
| Extract Variable / Inline Variable            | an expression needs a name / a name says no more than its expression                                           | [Fowler-cat] [Feitelson21] |
| Extract Function / Inline Function            | see "Extract or inline"                                                                                        | [Fowler-cat]               |
| Remove Flag Argument                          | a boolean argument picks the branch; one left by merging copies follows "Duplicates" step 3                    | [Fowler-cat]               |
| Slide Statements                              | related lines are apart                                                                                        | [Fowler-cat] [Beck-TF]     |
| Remove Dead Code                              | the code is shown unused (SKILL.md "Dead code")                                                                | [Fowler-cat] [Beck-TF]     |
| Replace Conditional with Polymorphism         | the SAME type switch repeats in several places                                                                 | [Fowler-cat]               |
| Explaining Variables, Explaining Constants    | a well-named intermediate makes an expression readable (MEASURED)                                              | [Beck-TF] [Feitelson21]    |
| Python                                        | one `for` clause per comprehension; early `return`; a frozen dataclass or `NamedTuple` as the parameter object | [Google-Py] [Fowler-cat]   |
| Rust                                          | `?` to pass errors; `let ... else` to exit early; iterator chains; newtypes; methods on the type               | [RustBook13] [Rust-API]    |

## Splitting a module

Module length is a review prompt, never a rule (see Targets).

- **Split by cohesion and change coupling:** code that changes together stays together, code that
  changes for different reasons moves apart; `git log --name-only` shows which files change in
  the same commits.
- **Split only into deep modules:** each piece hides more than its interface costs to learn;
  thin modules calling into each other add indirection, not clarity [APOSD-CC].
- **Move in steps** per SKILL.md "What a rename or move must reach" and "Keep the hats apart".

## Run the job

1. **Record the before numbers** in the job's report and the commit message body: the lint
   counts at the targets, the clone report, lines per file, and the churn ranking.
2. **Change one kind of thing per commit,** in small reversible commits [Beck-TF], per SKILL.md
   "Keep the hats apart" and "Prove nothing observable moved".
3. **Stop** when the ranked items are done or the next change would alter behaviour (report
   and ask instead).
4. **Report the before and after numbers,** the commands behind them, and the candidates left.

## Judge the result

- Nesting depth went down where it was over the target.
- No function over a target got worse; the clone count did not rise, and fell where clones were
  in scope.
- Every new name says what the code does, without reading its body.
- No new indirection without a reason: reuse, hiding a decision, or testability.
- No helper needs its caller to be understood.
- The tests that existed before still pass with the same ids and no assertion edited; a test
  file changed only where a moved or renamed name is imported.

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
