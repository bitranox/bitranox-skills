---
name: coding-refactoring
description: Use when restructuring code without meaning to change what it does, in any language - extracting a function, merging duplicated code, renaming or moving a name, splitting a long function or module, a job to reduce complexity, nesting or duplicate code, deleting dead code, running an auto-fixer (ruff --fix, clippy --fix, cargo fix) over code you did not write, or deciding whether a cleanup you noticed belongs in the current task, its own commit, or the backlog. Routes Python to coding-python-refactoring, Rust to coding-rust-refactoring and Bash to coding-bash-refactoring.
---

# Refactoring (any language)

A refactor changes the structure of code and nothing a caller can observe. This skill holds when
to refactor inside a task, how to keep it apart from behaviour changes, and how to prove nothing
observable moved; a language skill adds what that language's tools prove and what they miss.

**Behaviour** is everything a caller outside the changed code can see, for every input: return
values, raised error types and messages, output written (files, logs, wire formats), the order of
results and of side effects, the public names and signatures, and what a stored or serialized
value reads back as. Speed and memory are not behaviour here, but a change made for them is not a
refactor either: label it.

## Route by language

| Code being restructured | Load as well                                                                                  |
|-------------------------|-----------------------------------------------------------------------------------------------|
| Python                  | `bitranox:coding-python-refactoring` (ruff fix safety, mock.patch targets, pickle, pyright)   |
| Rust                    | `bitranox:coding-rust-refactoring` (clippy groups, `pub` signatures, derives, `cfg`)          |
| Bash                    | `bitranox:coding-bash-refactoring` (dynamic scope, `set -e` in conditions, subshells, lizard) |
| anything else           | nothing: this skill alone; map each part by its role, as below                                |

**Any other language** has no companion: map each part by its role. Its syntax check, linter,
formatter and test runner take the places the companions give `bash -n`, clippy and pytest in
this skill's proof steps; what an extraction or a move silently changes there (scoping,
evaluation order, names resolved at run time) comes from that language's own reference, checked
by a test.

## Reference files

Use the Read tool to load the file identified as relevant for full details.

| Topic                                                               | File                          |
|---------------------------------------------------------------------|-------------------------------|
| Refactoring job: targets, finding and ranking work, splits, judging | references/refactoring-job.md |

## When to refactor inside a task

Refactor only when one of these holds:

- **Preparatory:** the restructure makes the change your task asks for smaller or safer ("make the
  change easy, then make the easy change"). Do it first, in its own commit, then the task's change.
- **A third copy:** your change would otherwise add a third copy of logic that already exists twice.
- **A review finding names it.** A fixer refactors what the finding asks, no more.

Anything else you notice (a long function elsewhere, a repo-wide lint rewrite, a swallowed
exception in another module, a suspected bug) is NOT yours to change in this task. Report it to
whoever dispatched you (the controller, for a subagent) and add it as a `FOUND:` line to the
repository's `OPEN-WORK.md` (the `backlog_add` tool where the session has it, else by hand:
`- [ ] (YYYY-MM-DD) [rank] FOUND: what | size: how much | open: why | next: the action`, rank a
free multiple of ten below every `USER:` item); never a TODO comment in a file the task does not
own. A
bug is fixed in this task only when the task cannot be finished without the fix, and then in its
own commit with its own test, never folded into a refactor commit.

A task that itself asks for a behaviour or interface change is not a refactor; this skill covers
only the restructuring around it. When that change breaks a published interface and the plan does
not say how it is released (a major version, or a new item beside a deprecated old one), report it
and ask before choosing; carry on with the parts that do not depend on the answer. An interface is
published when code outside this repository uses it: a released package or crate, a documented
API, CLI or file format, a plugin interface. Inside one application whose callers all live in this
repository, change every caller in the same commit instead.

The one allowance: a rename or a small extract inside lines your task already changes may ride in
the task's commit. Anything that touches a line the task would not otherwise change gets its own
commit; a preparatory refactor of that size goes first, in its own commit.

These rules govern a refactor inside another task. When the refactor IS the task (shorter, less
duplicated, more readable code is what was asked for), Read `references/refactoring-job.md` for
targets, how to find and rank the work, and how to judge the result; the project's own lint
limits win over its fallback targets.

## Keep the hats apart

- **One kind of change per commit.** A rename, an extract, an inline, a move, a dead-code deletion
  and a behaviour change are six kinds. Several changes of the same kind may share a commit.
- **The refactor commit changes no test assertion.** A test file may change only where it imports a
  moved or renamed name, calls a changed unpublished signature (expected values unchanged) or
  patches a moved target (a `mock.patch` or `monkeypatch` string). A deleted helper's own unit
  tests, and their imports of it, go with it in the dead-code commit, once its behaviour is pinned
  through its caller (steps 1 and 2 below). The commit message names each test edit or deletion and
  why. A refactor that needs a changed expectation was a behaviour change.
- **Every commit leaves the full gate green**, not just the tests of the touched module: the
  project's own gate (what its CI runs: lint, type check, whole test suite). The language skill
  adds the checks a rename or move needs on top of a gate that does not run them.
- **Move in steps, never in one jump.** For a changed signature or a moved name: add the new one,
  make the old one call it (or re-export it), move the callers, then delete the old one in a later
  commit. Between those commits the duplication is intended; say so in the commit message.

## Prove nothing observable moved

1. **Pin the current behaviour before you touch it.** Read the tests that cover the code you will
   restructure, and measure what they exercise (the language skill names the coverage command).
   Where they leave a branch or an input class unpinned, write characterization tests
   that assert what the code does TODAY, quirks included, and commit them first. They must pass on
   the unchanged code.
2. **Prove those tests can fail.** Mutate the line you are about to restructure and require a red
   test, then restore. `mutation_arm.py` (home: `<plugin>/skills/compuse-toolbox/scripts/`, run
   with `python3`) does it for any language: `--mutate FILE OLD NEW` (two files holding the text
   to replace and its replacement) with `--test <pytest node id>` or `--cmd "cargo test"`; it
   restores the file, and `--help` lists the rest. A test run that collected zero tests is a
   failure, not a pass.
3. **After the refactor, compare like with like:** the same collected test ids (less a deleted
   helper's tests), all passing, no assertion changed, the gate green. Where the inputs can be
   enumerated or generated, run old and new side by side on the same inputs: `diffbehave.py`
   (same home) runs two commands on the same stdin cases and diffs what they did, or keep the old
   body under a test-only name and compare both in a test. Read a pure move with
   `git diff --color-moved` (`references/refactoring-job.md`, "Splitting a module").
4. **Check what the compiler or type checker cannot see** (the next section) before the last step
   of a move deletes anything.

## Duplicates that differ

Two copies that differ, even in one line, are not one behaviour. Merging them picks a behaviour
for the callers of the other copy: a behaviour change. As a refactor, extract one helper whose
parameter reproduces each copy exactly, and keep both call sites' results unchanged. Then report
the difference and ask which is right; making them agree is a separate fix commit with a test that
changes an expectation on purpose.

## What a rename or move must reach

The compiler or type checker proves the callers it compiles. It does not see:

- names held in strings: reflection, config files, CLI flags, log keys, entry points, mock or
  monkeypatch targets, documentation and examples;
- serialized forms: a renamed field or a moved type changes what is written, and what stored data
  reads back as;
- code it did not build: other feature flags or platforms, tests deselected by markers, other
  repositories that import the name;
- ordering a derive or a default takes from declaration order.

Search every spelling of the old name across the whole repository, docs and config included, and
for a published name keep the old one working until a major release.

## Dead code

Delete only what you have shown is unused: no string or reflective reference, no registration side
effect (a decorator, an import that registers a handler), not part of the public interface, not a
fallback path that simply has not fired. Delete it; never comment it out. Stop at the first red
test and name the removal that caused it. Deleting tested dead code lowers coverage; that is
expected.

## Auto-fixers

A fixer's "safe" label is that tool's claim about its own rewrite. Fixer output follows the same
"when to refactor" rule as a hand edit: on lines the task changes it may ride along, elsewhere it
waits for its own change. Run it on the files the task touches, never the whole repository inside
a task; take only the fixes the tool calls safe unless
you have read each other one; review the diff; commit it apart from hand edits. A repository-wide
fixer run is its own change with its own review, not a side effect of a task.

## Simpler means easier to read

The goal is code a reader follows on the first pass, not fewer lines: no nested conditional
expressions, no dense one-liners, keep an abstraction that carries its weight. Fix a problem in
the shared mechanism rather than stacking a special case on it.

## Common mistakes

| Mistake                                            | What happens instead                                                |
|----------------------------------------------------|---------------------------------------------------------------------|
| Refactor and behaviour change in one commit        | A reviewer cannot tell which line changed what callers see          |
| Merging two copies that differ, even in one line   | One copy's callers silently get the other's behaviour               |
| Trusting a green suite that never covered the code | The refactor is unproven; nothing could have gone red               |
| Renaming with the checker as the only proof        | A string, a patch target or a stored record still names the old one |
| A repo-wide auto-fix inside a task                 | Hundreds of unreviewed lines bury the task's change                 |
| Fixing a bug found mid-refactor inline             | The refactor commit changes behaviour and its tests change          |

## Checklist

- [ ] The refactor is preparatory, removes a third copy, or a review finding names it
- [ ] Current behaviour pinned by tests that pass on the unchanged code and were shown to fail
- [ ] One kind of change per commit; no assertion changed in a refactor commit
- [ ] Same test ids before and after; full gate green on every commit
- [ ] Every spelling of a renamed or moved name searched; published names still work
- [ ] Out-of-scope candidates reported and added to the backlog, not changed

## See also

`bitranox:coding-consistency` (two places that must agree), `bitranox:process-test-design`
(characterization tests, mutation), `bitranox:compuse-toolbox` (`mutation_arm.py`,
`diffbehave.py`), `bitranox:coding-data-architecture` (when the structure should change shape).
