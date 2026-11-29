Reference page of `bitranox:coding-refactoring`, read from its SKILL.md for a refactoring job.

# A refactoring job: targets, finding the work, judging the result

Keys in square brackets resolve under "Sources".

## When this file applies

The refactor is the task itself: a user or a plan asks for shorter functions, less duplication or
more readable code in a stated scope. Inside any other task the "When to refactor inside a task"
rule of SKILL.md governs, and this page does not widen it: a finding it helps you see outside the
lines that task changes goes to `OPEN-WORK.md` as a `FOUND:` line, not into the diff.

## Targets

Read the project's own limits first; a project target wins over every fallback below.

- Python: `ruff check --show-settings <file>` (look for `linter.mccabe.max_complexity` and the
  `linter.pylint.*` lines), and `[tool.pylint]` in `pyproject.toml` or a `.pylintrc`.
- Rust: `clippy.toml` or `.clippy.toml` (the `*-threshold` keys).
- Any language: `sonar-project.properties`, a Sonar quality profile, a complexity step in CI.

Where the project sets none, use the fallback. "Lint ceiling" is the tool's default.

| Metric | Fallback | Lint ceiling (tool default) | Evidence | Measured by |
|---|---|---|---|---|
| Function length | 25 lines | ruff: no line rule, PLR0915 counts statements (50); clippy `too_many_lines` 100 (pedantic) | CONVENTION: rounded from the MEASURED finding that methods of 24 SLOC or fewer are less change- and bug-prone (SLOC: no blanks, no comments) [Chowdhury22] | Python: `uvx lizard -T nloc=25 -C 10 -a 5 <path>` (NLOC; `-L` also counts blanks and comments) or a reviewer count [lizard]; Rust: `clippy::too_many_lines` with `too-many-lines-threshold`; other: lizard |
| Cyclomatic complexity | 10 | ruff C901 10; pylint none by default; clippy has no cyclomatic lint | CONVENTION: McCabe's 10, which NIST says has significant supporting evidence, with 15 used successfully [NIST235] | Python: ruff C901 or lizard `-C 10`; Rust: lizard `-C 10`; other: lizard |
| Cognitive complexity | 15 | Sonar S3776 15; clippy `cognitive_complexity` 25 (restriction group, its docs disown it as a measure) [Clippy-CC]; complexipy 15 [complexipy] | CONVENTION: Sonar's rule default, "not a scientific constant" [Sonar-CC]; the metric MEASURED against comprehension time, no threshold [MunozBaron20] | Python: `uvx complexipy <path> --max-complexity-allowed 15`; Rust: `clippy::cognitive_complexity` with `cognitive-complexity-threshold`; other: Sonar |
| Nesting depth | 3 | ruff PLR1702 5 (preview); pylint `max-nested-blocks` 5; clippy `excessive_nesting` inert (0) | CONVENTION: "more than 3 levels of indentation" is too many [Kernel], which counts the function body, so it maps to block depth only approximately; the evidence supports the direction, not a number | Python: ruff PLR1702 (preview) or reviewer; Rust: `excessive-nesting-threshold` in clippy.toml; other: reviewer judgement, no tool |
| Parameters | 5 (Python), 7 (Rust) | ruff PLR0913 and PLR0917 5; pylint `max-args` 5; clippy `too_many_arguments` 7 | CONVENTION: the tool defaults [Ruff-settings] [Pylint-opts] [Clippy-conf]; no study isolates a number | Python: ruff PLR0913, PLR0917 or lizard `-a 5`; Rust: `clippy::too_many_arguments`; other: lizard `-a` |
| Module length | none (review prompt: 1000) | pylint `max-module-lines` 1000; ruff and clippy have no module-length rule | CONVENTION: pylint's default [Pylint-opts]; no empirical threshold exists | Python: pylint C0302 or `wc -l`; Rust and other: `wc -l` |

None of these ruff rules is in ruff's default rule set [Ruff-settings], so a green project gate
says nothing about them.

- **Targets, never gates.** A function over a target is a candidate to look at, not a defect.
- **Never split below usefulness.** Do not create one- to three-line helpers called once whose
  body reads as easily as their name [APOSD-CC] [Beck-TF].
- **A long but simple function is fine:** one long `match` or case statement that does a small
  thing per case [Kernel].

## Find the work

Checked with ruff 0.17.6, lizard 1.26.1, complexipy 9.0.0, clippy 0.1.95, jscpd 5.4.3, pylint
4.1.4, git 2.53.0; PMD CPD is UNRUN, from its docs [PMD-CPD].

1. **Run the complexity checks with the targets on the command line**, even where the project
   does not select those rules: the project's value where it sets one, else the fallback.

   ```bash
   ruff check --select C901,PLR0912,PLR0913,PLR0915,PLR0917 \
     --config 'lint.mccabe.max-complexity = 10' \
     --config 'lint.pylint.max-args = 5' --config 'lint.pylint.max-positional-args = 5' <path>
   ruff check --preview --select PLR1702 --config 'lint.pylint.max-nested-blocks = 3' <path>
   uvx lizard -T nloc=25 -C 10 -a 5 <path>
   uvx complexipy <path> --max-complexity-allowed 15
   ```

   For Rust, add the missing keys below to `clippy.toml` (create it if absent) for the run only,
   then restore or delete it:

   ```toml
   too-many-lines-threshold = 25
   cognitive-complexity-threshold = 15
   excessive-nesting-threshold = 3
   too-many-arguments-threshold = 7
   ```

   ```bash
   cargo clippy -- -W clippy::too_many_lines -W clippy::cognitive_complexity \
     -W clippy::excessive_nesting
   ```

   clippy exits 0 despite warnings; read them.

2. **Run a duplicate detector.** jscpd covers any language, PMD CPD covers Python and Rust, and
   pylint R0801 covers Python. ruff has no duplicate rule; clippy sees duplicates only inside one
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
   the copies (read its `==alpha:[8:20]` lines) [Pylint-R0801].

   When a tool is missing: no Node means pylint R0801 (Python) or PMD CPD; no detector at all
   means the report says so and claims no clone count.

3. **Rank the candidates by how often their files change.** The clone studies found the harm in
   copies that change, not in stable ones [Juergens09] [Goede11]:

   ```bash
   git log --format= --name-only -- <path> | sort | uniq -c | sort -rn
   ```

4. **Pick the items:** first those the task scope names, then the top 3 to 5 by churn times
   size; list the rest in the report.

## Duplicates

Merge when the copies encode the same knowledge and change together; leave incidental
look-alikes and stable clones alone [DRY-Thomas] [Goede11] [Kapser08]. The rule of three is the
default threshold, a heuristic and not a law [Rule3]. Evidence both ways: 52% of clone
groups were inconsistent and nearly every second unintentional inconsistent change was a fault
(MEASURED [Juergens09]), while up to 71% of clones were judged positive (MEASURED [Kapser08]) and
most bugs had no link to clones (MEASURED [Rahman10]).

1. **Diff the copies first.** If the history shows the copies change for different reasons,
   they are different knowledge: leave them. Otherwise follow SKILL.md "Duplicates that differ":
   one parameterised helper that reproduces each copy exactly, then report the difference and
   ask; making them agree is a separate fix commit.
2. **Use the moves in this order:** Slide Statements to bring the shared lines together, Extract
   Function, Parameterize Function, then Pull Up Method or Combine Functions into Class where the
   copies live on related types [Fowler-cat].
3. **A boolean parameter that selects a branch per caller is the wrong abstraction.** Inline the
   helper back into its callers and re-extract what is really shared: duplication is far cheaper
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

| Refactoring                                   | Use when                                                                                                                            | Source                     |
|-----------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------|----------------------------|
| Replace Nested Conditional with Guard Clauses | special cases wrap the normal path in nesting                                                                                       | [Fowler-cat] [Beck-TF]     |
| Decompose Conditional                         | a condition or its branches need reading to understand                                                                              | [Fowler-cat]               |
| Consolidate Conditional Expression            | several checks lead to the same result                                                                                              | [Fowler-cat]               |
| Split Loop                                    | one loop does two unrelated jobs                                                                                                    | [Fowler-cat]               |
| Split Phase                                   | one block parses and computes, or computes and formats                                                                              | [Fowler-cat]               |
| Replace Loop with Pipeline                    | a loop filters, maps and collects                                                                                                   | [Fowler-cat]               |
| Introduce Parameter Object                    | the same parameters travel together through several functions                                                                       | [Fowler-cat]               |
| Extract Variable / Inline Variable            | an expression needs a name / a name says no more than its expression                                                                | [Fowler-cat] [Feitelson21] |
| Extract Function / Inline Function            | see "Extract or inline"                                                                                                             | [Fowler-cat]               |
| Remove Flag Argument                          | a boolean argument picks the branch; one left by merging copies follows "Duplicates" step 3                                         | [Fowler-cat]               |
| Slide Statements                              | related lines are apart                                                                                                             | [Fowler-cat] [Beck-TF]     |
| Remove Dead Code                              | the code is shown unused (SKILL.md "Dead code")                                                                                     | [Fowler-cat] [Beck-TF]     |
| Replace Conditional with Polymorphism         | the SAME switch on a type repeats in several places; not for one switch                                                             | [Fowler-cat]               |
| Explaining Variables, Explaining Constants    | a well-named intermediate makes an expression readable (MEASURED)                                                                   | [Beck-TF] [Feitelson21]    |
| Python                                        | one `for` clause per comprehension; early `return`; a frozen dataclass or `NamedTuple` as the parameter object                      | [Google-Py] [Fowler-cat]   |
| Rust                                          | `?` for error passing; `let ... else` for an early exit; iterator chains for map, filter and collect; newtypes; methods on the type | [RustBook13] [Rust-API]    |

## Splitting a module

Module length is a prompt to review, never a rule: no study gives a threshold, and pylint's 1000
is a default [Pylint-opts].

- **Split by cohesion and change coupling:** code that changes together stays together, code that
  changes for different reasons moves apart; `git log --name-only` shows which files change in
  the same commits.
- **Split only into deep modules:** each piece hides more than its interface costs to learn;
  thin modules calling into each other add indirection, not clarity [APOSD-CC].
- **Move in steps,** with the re-export and search steps of SKILL.md "What a rename or move must
  reach" and the step order of "Keep the hats apart".

## Run the job

1. **Record the before numbers:** the lint counts at the targets, the clone report, lines per
   file, and the churn ranking.
2. **Change one kind of thing per commit** and follow SKILL.md "Keep the hats apart" and "Prove
   nothing observable moved"; tidyings go in small reversible commits of their own
   [Beck-TF].
3. **Stop** when the ranked items are done or the next change would alter behaviour (report
   and ask instead).
4. **Report the before and after numbers,** the commands behind them, and the candidates left.

## Judge the result

- Nesting depth went down where it was over the target.
- No function's complexity went up; total complexity and the clone count went down.
- Every new name says what the code does, without reading its body.
- No new indirection without a reason: reuse, hiding a decision, or testability.
- No helper needs its caller to be understood.
- The tests that existed before the change still pass, unchanged (same ids, no assertion edited).

## Sources

- [AHA] https://kentcdodds.com/blog/aha-programming
- [APOSD-CC] https://github.com/johnousterhout/aposd-vs-clean-code
- [Beck-TF] Kent Beck, "Tidy First?" (O'Reilly 2023); summary:
  https://l-lin.github.io/craft/tidy-first/tidy-first---part-1---tidyings
- [Chowdhury22] https://arxiv.org/abs/2205.01842
- [Clippy-CC] https://github.com/rust-lang/rust-clippy/blob/master/clippy_lints/src/cognitive_complexity.rs
- [Clippy-conf] https://doc.rust-lang.org/clippy/lint_configuration.html
- [complexipy] https://rohaquinlop.github.io/complexipy/comparison-with-ruff
- [daCosta26] https://arxiv.org/abs/2602.18579
- [DRY-Thomas] https://www.artima.com/articles/orthogonality-and-the-dry-principle
- [Feitelson21] https://www.cse.huji.ac.il/~feit/papers/TempVar21ICPC.pdf
- [Fowler-cat] https://refactoring.com/catalog/ (each entry at
  https://refactoring.com/catalog/<name>.html)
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
- [PMD-CPD] https://pmd.github.io/
- [Pylint-opts] https://pylint.readthedocs.io/en/stable/user_guide/configuration/all-options.html
- [Pylint-R0801] https://pylint.readthedocs.io/en/stable/user_guide/messages/refactor/duplicate-code.html
- [Rahman10] https://www.microsoft.com/en-us/research/wp-content/uploads/2016/02/rahman2010cws.pdf
- [Ruff-settings] https://docs.astral.sh/ruff/settings/
- [Rule3] https://en.wikipedia.org/wiki/Rule_of_three_(computer_programming)
- [Rust-API] https://rust-lang.github.io/api-guidelines/type-safety.html
- [RustBook13] https://doc.rust-lang.org/book/ch13-00-functional-features.html
- [Sonar-CC] https://www.sonarsource.com/docs/CognitiveComplexity.pdf and
  https://community.sonarsource.com/t/s3776-reason-for-the-current-default-value-of-15/127103
