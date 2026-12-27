---
name: coding-bash-refactoring
description: Use when restructuring Bash code without changing behaviour - extracting or splitting a function, moving a function to another sourced file, renaming a function that is called by name from a string, a trap, complete -F or export -f, turning x=$(cmd) into local x=$(cmd), wrapping code in $( ) or a subshell, calling an extracted function from if, || or &&, measuring Bash function length with lizard, or proving with bash -n, shellcheck, shfmt -d and the tests that a refactor changed nothing. Loads alongside bitranox:coding-refactoring.
---

# Refactoring in Bash

Bash mechanisms for the refactoring rules. When to refactor, keeping refactors apart from
behaviour changes and the proof steps live in `bitranox:coding-refactoring`: load it alongside
this skill. This skill adds what Bash changes silently when code moves into a function, a file or
a subshell, and what its tools prove. It ships no scripts.

Every behaviour stated as measured here ran on GNU bash 5.3.9, shellcheck 0.11.0, shfmt 3.12.0
and lizard 1.26.1 on Linux.

## Size targets

The house targets and gates are in `references/refactoring-job.md` of `bitranox:coding-refactoring`,
the one home of the numbers. Measuring them in Bash:

- `uvx lizard -l sh <path>` reports length (NLOC) and cyclomatic complexity for functions written
  `name() {` or `function name() {`, and skips `function name {` without parentheses (measured):
  write functions in the `name() {` form, or count the others by review.
- lizard's parameter column reads 0 for every Bash function, because parameters are positional
  (measured): count the positional parameters a function reads (`local src=$1 dst=$2`) by review.
  The job reference sets no Bash parameter number, so the project or the reviewer decides.

## An extraction changes what the code sees

- **Variables are dynamically scoped.** A function sees the `local` variables of every caller on
  the stack, and assigning a name it did not declare `local` writes the CALLER's variable: a helper
  assigning `count=99` changed its caller's `local count` from 1 to 99 (measured). Declare every
  variable an extracted function assigns `local`, pass in what it reads, and after the extraction
  list each name it reads that is neither a parameter nor its own `local`.
- **`set -e` is off inside a function called from a condition.** In `if f; then`, `f || ...`,
  `f && ...` or `! f`, errexit is ignored for the whole body of `f`: a `false` inside it did not
  stop it (measured). The simpler fix is the call: write `f` as a plain command, not in a condition,
  and errexit stays on in its body, with an `ERR` trap under `set -E` for the message (both
  measured). That holds only while no caller further up is tested either. Code that relied on
  `set -e` and moves into a function a caller does test checks its own failures (`cmd || return`).
- **`local x=$(cmd)` hides the failure of `cmd`.** The line's status is that of `local`, which is
  0: under `set -e` the function ran on with an empty `x` (measured). Write `local x` and
  `x=$(cmd)` as two lines; shellcheck reports the joined form as SC2155.
- **`$( )` and `( )` run in a subshell.** An assignment inside is lost (`v=$(bump)` left the
  counter `bump` increments at 0) and `exit` ends only the subshell (`out=$(g)` with `exit 3` in
  `g` gave the caller status 3, and the caller ran on), both measured. Code that assigns a variable
  or exits does not move into a function called through `$( )`: return the value on stdout and
  assign it in the caller, or use a nameref out-parameter.
- **`x=$(f)` runs `f` without `set -e`.** Bash drops errexit inside `$( )`, under
  `set -Eeuo pipefail` too: a `false` in `f` did not stop it, and the caller got status 0 and the
  rest of the output (measured). `shopt -s inherit_errexit` keeps it on (measured; Bash 4.3 has no
  such option); without it a function called through `$( )` checks its own failures
  (`cmd || return`).

## Moving or renaming a function

- **The last definition wins, silently.** Sourcing two files that both define `f` raised no error,
  and the second definition replaced the first (measured). Before moving a function to another
  file, search every sourced file for its name; after the move, no other file still defines it.
- **A name in a string is a call.** The port pattern passes function names as arguments
  (`uc__deploy read_config`), and `trap '...' ERR`, `complete -F`, `export -f` and `declare -f`
  hold a name as text. Search the bare word across the repository (`grep -rnw -- name .`), not
  only the call sites, and rename every hit.
- **A block placed below a top-level `exit` never runs.** `bash -n` passes and the script still
  exits 0; shellcheck says so only at info level (SC2317), which `-S warning` hides. Before you
  add code at the end of a script, list every `exit` and `exec`
  (`grep -nE '(^|[;&|[:space:]])(exit|exec)\b' script.sh`) and look for one that always runs:
  outside every function and branch, and not an `exec` that only redirects. Insert above it, or at
  the end when there is none. Record a failure the way the file does (`|| rc=1` before an
  `exit "$rc"`), then run the script and check the block's effect.

## Proving the refactor changed nothing

- Same functions before and after: source the script without running it
  (`source script.sh --source-only`, the guard in `canonical-example.md` of
  `bitranox:coding-bash-clean-architecture`) and diff `declare -F` taken on the base and after the
  change; only an extracted, deleted or renamed function may differ.
- The gate: `bash -n` on every file, `shellcheck -x` with no new finding, `shfmt -d -i 4`
  printing nothing (`bitranox:coding-bash-reference` says what each catches), and the tests (bats or
  the script's `--selftest`) green under `LC_ALL=C TZ=UTC`, as the house rules in
  `bitranox:coding-bash-clean-architecture` say.
- Characterization tests first, in their own commit, passing on the unchanged code; mutate the
  line you will restructure (`mutation_arm.py --mutate ... --cmd "bash tests/run.sh"`, as the
  router says) and require a red test.
- Old against new: `diffbehave.py` runs the old and the new script on the same stdin cases and
  diffs what they did.

## Checklist (Bash)

- [ ] Every variable an extracted function assigns is `local`; what it reads arrives as arguments
- [ ] No code that relied on `set -e` now runs in a function a caller tests with `if`, `||`, `&&`
      or `!`
- [ ] No `local x=$(cmd)`; no assignment or `exit` moved into a `$( )`
- [ ] A function called through `$( )` checks its own failures, or `inherit_errexit` is set
- [ ] A moved function is defined once across the sourced files; every bare-word use of a renamed
      name changed
- [ ] `declare -F` differs only by the extracted, deleted or renamed functions; `bash -n`,
      shellcheck, `shfmt -d -i 4` and the tests green

## See also

`bitranox:coding-refactoring` (the rules these mechanisms serve),
`bitranox:coding-bash-clean-architecture` (the house rules for scripts, ports as function names),
`bitranox:coding-bash-reference` (scoping, `set -e`, subshells),
`bitranox:compuse-toolbox` (`mutation_arm.py`, `diffbehave.py`).
