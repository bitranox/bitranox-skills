# Refactoring-job reference file Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use bitranox:process-agents-subagent-driven-development to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

Mode: quality

**Goal:** Give `bitranox:coding-refactoring` a reference file for a refactoring job that IS the
task (make this module shorter, less duplicated, easier to read): targets, how to find the work,
when to merge duplicates and when not, when to extract and when to inline, a simplification
catalogue, module splitting, and how to judge the result.

**Architecture:** One new file, `plugins/bitranox/skills/coding-refactoring/references/refactoring-job.md`,
read only when the refactor is the task itself, so implementers that load the router for an
in-task refactor carry none of it. The router's SKILL.md gains a pointer and a reference table;
each language companion gains one line naming its tool commands in that file. The in-task rule
(refactor only when preparatory, a third copy, or a review finding) stays unchanged.

**Tech Stack:** Markdown skill text, pytest text tests in `plugins/bitranox/hooks/tests/`, the
skill decision ledger (`skill_decisions.py`), `bump_version.py`.

## Global Constraints

- User decision 2026-11-29: "yes, add it as a reference file, research online for best practices for refractoring, make and present a plan before implementing" - one reference file, not a SKILL.md section; the plan is shown before any skill text changes.
- User decision 2026-11-29: targets come from the project's lint config first; where it sets none, the fallback is the research set, chosen option "Research set (Recommended)": "25 lines, complexity 10, cognitive 15, nesting 3, parameters 5 (Python) / 7 (Rust)."
- The in-task refactor rule of SKILL.md (decision d-20261129-ca34491a) is not changed or weakened.
- Every number and every claim in the file names its source, and every row says MEASURED or CONVENTION inside the row itself (the caveat lives in the unit it qualifies).
- Every tool command in the file is run once against a scratch sample before it ships (Task 3), and the file quotes the version it was run on; a command that cannot be run here stays only if its row says UNRUN and names the documentation it rests on.
- Public repo: ASCII only, no em-dashes, no private names or paths, no Claude/AI attribution.
- Size, counted as `len(text.split())` for both limits: the reference file stays at or under 2,000 words; SKILL.md (1,740 words at 5bdb8c43) stays at or under 1,860; the description grows by at most 80 characters.
- Release: one minor bump (the next minor from origin) through `bump_version.py`, CHANGELOG `### Added`; the trigger and docs rebuilds run unconditionally.

---

## Research basis (frozen 2026-11-29, three research passes)

Summarised here so each task can cite it; the URLs go into the file.

- Function length: Fowler (intention vs implementation, FunctionLength bliki), Google style
  ("about 40 lines, think about breaking up"), Linux kernel ("one or two screenfuls", inversely
  proportional to complexity). MEASURED: Chowdhury et al. MSR 2022 (785K Java methods): 24 SLOC or
  fewer less change- and bug-prone; decomposed large methods cheaper than one large method.
  MEASURED: da Costa et al. JSS 2026 eye tracking: extraction cut time up to 78.8% on hard tasks,
  raised it up to 166.9% on trivial ones. Ousterhout vs Martin debate: entangled shallow helpers.
- Complexity: NIST SP 500-235 (McCabe 10, 15 used successfully); cyclomatic largely tracks size.
  Sonar cognitive complexity: white paper sets NO threshold, 15 is rule S3776's default ("not a
  scientific constant"); MEASURED Munoz Baron et al. ESEM 2020: correlates with comprehension
  time, mixed for correctness. Clippy keeps `cognitive_complexity` in restriction, default 25,
  and its docs disown it as a measure.
- Nesting: evidence supports the direction (deeper is harder), not a number. Parameters: no study
  isolates a number; ruff/pylint 5, clippy 7, Clean Code 0-2.
- Tool defaults (checked against current docs): ruff C901 10, PLR0913 5, PLR0917 5, PLR0912 12,
  PLR0911 6, PLR0915 50, PLR1702 5 (preview); none of these in ruff's default rule set; ruff has
  no module-length rule. pylint max-module-lines 1000. clippy too_many_lines 100 (pedantic),
  too_many_arguments 7 (warn), excessive_nesting inert until set in clippy.toml.
- Module size: no empirical threshold; split by cohesion, change coupling (Common Closure),
  information hiding (Parnas), and only into deep modules (Ousterhout).
- Duplication: rule of three (OPINION); DRY is knowledge, not text (Thomas); Metz "duplication is
  far cheaper than the wrong abstraction", remedy inline back and re-extract; AHA. MEASURED:
  Juergens et al. ICSE 2009: 52% of clone groups inconsistent, nearly every second unintentional
  inconsistent change is a fault; Kapser & Godfrey: up to 71% of clones judged positive; Rahman et
  al.: no significant link of most bugs to clones; Goede & Koschke: most clones rarely change.
  Conclusion: consolidate clones whose copies must change together; diff copies before merging.
- Detection tools (verified locally by the research agent): jscpd 5.4.3 (`npx --yes jscpd
  --min-lines 3 --min-tokens 20 --reporters console .`, exit 0 even with clones unless
  `--exit-code`/`--threshold`), PMD CPD 7.30.0 (`pmd cpd --minimum-tokens 30 --dir <p> --language
  python|rust`, exit 4 on duplicates), pylint R0801 (`uvx pylint --disable=all
  --enable=duplicate-code <files>`, compares files of the same run only, missed an in-file clone),
  ruff has no duplicate rule, clippy only in-expression (`if_same_then_else`, `match_same_arms`,
  `branches_sharing_code`), cargo-dupes not run.
- Simplification catalogue: Fowler 2nd ed catalog entries (Guard Clauses, Decompose Conditional,
  Consolidate Conditional, Split Loop, Split Phase, Replace Loop with Pipeline, Introduce Parameter
  Object, Extract/Inline Variable and Function, Remove Flag Argument, Slide Statements, Remove Dead
  Code, Replace Conditional with Polymorphism for a REPEATED switch only); Beck "Tidy First?" 15
  tidyings incl. One Pile; MEASURED Feitelson ICPC 2021: well-named explaining variables help.
  Python: Google style forbids multiple for clauses in one comprehension. Rust: `?`, `let ... else`,
  iterator chains, newtypes, methods on the type.

---

### Task 0: RED baseline (done by the controller before Task 1)

- [x] **Step 1:** `claude -p --tools ''` probe, opus and haiku, given the router and Python companion
  SKILL.md only, a refactoring-job scenario with eight questions (targets, finding work, order,
  duplicates, extraction, simplification moves, showing improvement, module split).
  Pre-registered: RED missing 2 or more of the five behaviours (reads project limits first, names a
  duplicate detector, ranks by churn, diffs copies before merging, records before/after numbers)
  means proceed; fewer means report and shrink the scope.
  Result: both tiers named no duplicate detector and no churn ranking, had no numeric targets of
  their own source, no extraction criterion and no module-split criterion; haiku reported
  "Refactor-as-whole-task is silent". Proceed. One run per arm: the missing behaviours are absent
  from the text itself, so a repeat cannot supply them.

### Task 1: Write `references/refactoring-job.md`

**Files:**
- Create: `plugins/bitranox/skills/coding-refactoring/references/refactoring-job.md`

**Interfaces:**
- Produces: the section headings Task 2 links to and Task 4 tests, exactly:
  `## When this file applies`, `## Targets`, `## Find the work`, `## Duplicates`,
  `## Extract or inline`, `## Simplification catalogue`, `## Splitting a module`,
  `## Run the job`, `## Judge the result`, `## Sources`.

**Out of scope:**
- `SKILL.md` text outside the pointer Task 2 adds: the in-task rule and the proof sections stay as
  they are; the reference file points at them instead of repeating them.

**STOP conditions:**
- the file would exceed 2,000 words with every section present (report which section to cut);
- a claim cannot be tied to a source from the research basis above.

- [ ] **Step 1:** Write the file with these sections and contents:
  - `## When this file applies` - the refactor is the task itself (a user or plan asks for shorter,
    less duplicated, more readable code). Inside any other task the SKILL.md rule governs; a
    finding from this file outside that task's lines goes to `OPEN-WORK.md`, not into the diff.
  - `## Targets` - first read the project's own limits (ruff `[tool.ruff.lint]` mccabe and pylint
    settings via `ruff check --show-settings`, `[tool.pylint]`, `clippy.toml`, sonar settings);
    a target the project sets wins. Fallback table, one row per metric with columns Metric,
    Fallback, Lint ceiling (tool default), Evidence (MEASURED or CONVENTION and a short source key
    such as [Juergens09], each key resolved once under Sources, inside the
    cell), and Measured by (the command that measures it for Python, for Rust, for other languages,
    or "reviewer judgement, no tool"): function length, cyclomatic complexity, cognitive complexity, nesting depth,
    parameters, module length. Fallback values: 25 lines, cyclomatic 10, cognitive 15, nesting 3,
    parameters 5 (Python) / 7 (Rust), module length none (review prompt at pylint's 1000).
    Function length row: CONVENTION "rounded from Chowdhury's 24 SLOC finding" (SLOC excludes
    blanks and comments). Measured by: Python has no ruff or pylint line-count rule (PLR0915 counts
    statements, ceiling 50), so lizard (`uvx lizard -T nloc=25 -C 10 -a 5 <path>`)
    or reviewer count; Rust `clippy::too_many_lines` with `too-many-lines-threshold`.
    Cognitive complexity: Python complexipy (`uvx complexipy <path> --max-complexity-allowed 15`),
    Rust `clippy::cognitive_complexity` with `cognitive-complexity-threshold`. Nesting: Rust
    `excessive-nesting-threshold` in clippy.toml, Python ruff PLR1702 (preview) or reviewer.
    Other languages: lizard for length, CCN and parameters, jscpd for duplicates.
    Rules under the table: targets, never gates; never split below usefulness (do not create
    one-to-three-line helpers called once whose body reads as easily as their name); a long but
    flat function (one `match`, a table of cases) is fine.
  - `## Find the work` - run the complexity lints with the targets on the command line even when
    the project does not select them (ruff and clippy commands from Task 3); run a duplicate
    detector (jscpd for any language, PMD CPD, pylint R0801 with all files in one run); rank
    candidates by how often their files change (`git log --format= --name-only -- <path> | sort |
    uniq -c | sort -rn`), since the clone research found harm in copies that change, not in stable
    ones. Pick the top items; list the rest.
    When a tool is missing: no Node means pylint R0801 (Python) or PMD CPD; no detector at all
    means the report says so and claims no clone count.
  - `## Duplicates` - merge when the copies encode the same knowledge and change together; leave
    incidental look-alikes and stable clones; rule of three as the default threshold. Diff the
    copies first: a difference is either a bug (ask, separate fix commit, per SKILL.md
    "Duplicates that differ") or proof they are different knowledge, which means the copies
    change for different reasons as their history shows; every other case follows that SKILL.md
    section (one parameterised helper, agreement as a separate fix). Order of moves: Slide
    Statements, Extract Function, Parameterize Function, Pull Up Method, Combine Functions into
    Class. A boolean parameter that selects a branch per caller is the wrong-abstraction sign:
    inline back into the callers and re-extract (Metz).
  - `## Extract or inline` - extract a block with one purpose that you can name without reading it
    and whose caller reads correctly without opening it (Fowler); inline a helper whose body is as
    clear as its name or that cannot be understood without its caller (Ousterhout, Beck One Pile).
    Evidence line: extraction helps on hard code and slows readers on trivial code (da Costa 2026).
  - `## Simplification catalogue` - compact table: refactoring, use when, source; the Fowler and
    Beck entries of the research basis, plus a Python row (one `for` clause per comprehension,
    early `return`, frozen dataclass or NamedTuple as parameter object) and a Rust row (`?`,
    `let ... else`, iterator chains for map/filter/collect, newtypes, methods on the type).
  - `## Splitting a module` - split by cohesion and change coupling, only into deep modules (each
    piece hides more than its interface costs); move with the re-export steps of SKILL.md "What a
    rename or move must reach"; module length is a prompt to review, not a rule.
  - `## Run the job` - record the before numbers (lint counts at the targets, clone report,
    lines per file); one kind of change per commit and the proof steps of SKILL.md; stop when the
    ranked items are done or a change would alter behaviour; report before and after numbers.
  - `## Judge the result` - nesting down; no function's complexity up; total complexity and clone
    count down; every new name says what; no new indirection without reuse, hiding, or
    testability; no helper that needs its caller to be understood; tests that existed before the
    change still pass unchanged.
  - `## Sources` - every URL of the research basis, one line each.
- [ ] **Step 2:** Run `python3 plugins/bitranox/hooks/strip_typographic_tells.py` on the file and
  `wc -w` it; expect 2,000 or fewer words and no tells.

### Task 2: Point SKILL.md and the companions at the file

**Files:**
- Modify: `plugins/bitranox/skills/coding-refactoring/SKILL.md` (end of "When to refactor inside
  a task", plus a "Reference files" table after "Route by language", plus the description)
- Modify: `plugins/bitranox/skills/coding-python-refactoring/SKILL.md` (one line)
- Modify: `plugins/bitranox/skills/coding-rust-refactoring/SKILL.md` (one line)

- [ ] **Step 1:** In the router, after the in-task rule: "When the refactor IS the task (shorter,
  less duplicated, more readable code is what was asked for), Read `references/refactoring-job.md`
  for targets, how to find and rank the work, and how to judge the result." Add the Read
  instruction line the meta-skill-writer hub rule requires, and a two-column reference table.
- [ ] **Step 2:** Description: add refactoring-job keywords (reduce complexity, duplicate code) in
  at most 80 more characters, measured with `len()`; rewrite rather than append if needed.
- [ ] **Step 3:** Each companion: one line under its tool section naming the reference file's
  "Find the work" commands for its language.
- [ ] **Step 4 (moved from Task 4, because the commit gate refuses a SKILL.md change without a
  checklist in that skill's own `.skillwriter/`):** the three ledger entries of Task 4 Step 2,
  written with `skill_decisions.py add --from-file` once the text exists, and one checklist per
  touched skill dir (`checklist-20261129-job-reference.md`): the router's carries
  `Decisions: <the three ids>` and the Task 0 RED result; each companion's carries
  `Decisions: none - <reason>`. Task 5 appends its GREEN results to the router's checklist.

### Task 3: Verify every command the file prints

**Files:**
- Modify: `references/refactoring-job.md` (only to correct a command or quote the version run)

- [ ] **Step 1:** In a `mktemp -d` scratch dir that is a git repository (at least 3 commits, one
  file touched in more of them than the rest) build a two-file Python sample and a small Cargo
  crate, each with one planted clone, one function over every fallback target, and one nested
  block; plus a clean control file.
- [ ] **Step 2:** Run each command of "Find the work" (ruff complexity selection with the targets
  passed as `--config` overrides, clippy with `-W clippy::too_many_lines` and the thresholds in a
  scratch `clippy.toml` (record the lint group of `cognitive_complexity` from its lint page),
  jscpd, PMD CPD (UNRUN row if Java is absent), pylint R0801, the
  git churn line, lizard, complexipy). Each must flag the planted item and stay silent on the
  control, and the churn line must rank the most-touched file first; record exit
  codes. Fix the file where a command or exit-code claim is wrong.

### Task 4: Tests (ledger and checklists moved to Task 2 Step 4)

**Files:**
- Modify: `plugins/bitranox/hooks/tests/test_refactoring_skill_family_text.py`
- Modify: `plugins/bitranox/skills/coding-refactoring/.skillwriter/decisions.jsonl` (via
  `skill_decisions.py add --from-file`)
- Create: `plugins/bitranox/skills/coding-refactoring/.skillwriter/checklist-20261129-job-reference.md`

- [ ] **Step 1:** Tests: the file exists and SKILL.md links it; every Interfaces heading is present;
  each fallback table row carries MEASURED or CONVENTION and a [Key] that resolves to one
  line under `## Sources` holding a URL; the file is within 2,000
  words and SKILL.md within 1,860 (both by `len(text.split())`); the in-task rule anchor in
  SKILL.md is unchanged; the companions are NOT required to link the file (they name commands). Prove two of them RED with
  `mutation_arm.py` (delete the SKILL.md link; drop the evidence word from one row).
- [ ] **Step 2:** Ledger: one `rule` entry for "a refactoring job reads the reference file;
  project lint config beats fallback targets", anchor in SKILL.md; one `rule` entry for "consolidate
  clones that change together, diff before merging", anchor in the reference file; one `rejected`
  entry for "hard size gates" (targets only, evidence does not support a number for nesting or
  parameters).
- [ ] **Step 3:** Checklist with `Decisions: <ids>`.

### Task 5: Probe the text on opus and haiku

- [ ] **Step 1:** GREEN, same scenario and questions as Task 0 (`claude -p --tools ''`): give a
  refactoring job ("this 180-line Python module has three similar parsing functions and a
  90-line function; make it more readable") with SKILL.md only (RED) and with SKILL.md plus the
  reference (GREEN). Pass: GREEN reads project limits first, names a detector, ranks by churn,
  diffs the copies before merging, records before/after numbers; RED misses at least two of
  these. Fix gaps in the text and re-run the probe on the final text.
- [ ] **Step 2:** Routing arm: the new SKILL.md only, same scenario; pass when the answer says it
  would read `references/refactoring-job.md` before planning the work.

### Task 6: Release

- [ ] **Step 1:** `uv run plugins/bitranox/hooks/bump_version.py --part minor --changelog notes.md`
  with an `### Added` entry; rebuild `build_skill_triggers.py` and `build_skill_docs.py`.
- [ ] **Step 2:** Commit, coordinate with peer sessions, push, watch CI; close the queued
  `skill:coding-refactoring` contribution entry.
