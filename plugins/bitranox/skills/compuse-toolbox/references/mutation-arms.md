# Driving `mutation_arm` so its verdict means something

Each of these has produced a verdict that looked right and meant nothing.

- **Run an inert control first.** Before trusting any KILLED, run a mutation that cannot change
  behaviour (a comment-only or docstring-only edit). It MUST come back SURVIVED. KILLED means the
  test fails without any real change (red or flaky at baseline, or the "inert" text is read by a
  doctest or `inspect`); INCONCLUSIVE (exit 2) means the runner never ran the test, usually an
  interpreter without pytest or the project - a pytest exit 1 with no FAILED/ERROR summary line is
  scored INCONCLUSIVE, never KILLED. Read the envelope's `failure` field and `caught_by`, not only
  the verdict word: a kill names the FAILED node id that caught it.
- **Know which interpreter runs the arm** (the report names it as `runner` / `runner_source`):
  `--python PATH`, else `--with DEP` through uv, else `./.venv`'s python under the current
  directory, else the interpreter running the tool. Launch it from the project root, or pass
  `--python PATH`: a bare `uv run` with no `.venv` in the current directory runs the arm on uv's
  interpreter, which has neither pytest nor the project, and every arm reads INCONCLUSIVE.
- **`--mutate` takes FILE PATHS** (`FILE OLD_FILE NEW_FILE`), not literal strings, and every
  `--mutate` in one call is ONE arm. A fix spanning two places is proved in one run, not as two arms
  that each survive.
- **Write each anchor file in its own EARLIER command, with an absolute path.** A `printf ... >
  old.txt` chained into the same command lands in the shell's current directory (often the repo
  root, where it can get staged), and the tool then refuses with "No such file or directory" naming
  the file rather than the directory.
- **A whole-suite arm must hand pytest the source tree too.** Under `--doctest-modules`, doctests are
  collected only from the paths pytest is given, so `tests` alone never runs them and an invariant
  held only by a doctest reads as SURVIVED. Name both as the arm's tests (`"tests": ["tests",
  "src"]` in a `--battery` spec, or `--test tests --test src`) and check the collected count
  includes the doctest items before reading a survivor as a gap.
- **Name the FAST nodes in a battery's `tests` when the module also holds slow tests.** pytest
  does not stop at the first failure, so every arm, and the baseline before and after, pays for
  the whole module: a module with slow real-data tests ran 29 arms past a 580-second command
  limit, while the same arms on named fast node ids took seconds. List the node ids that exercise
  the mutated code (`tests/t.py::test_a`), not the file.
- **A NON-pytest suite runs through `--cmd "<command>"`** (`cargo test -p crate`, `make check`),
  split without a shell. Its exit decides the arm: 0 survived, a failure killed, and a mutant that
  does not BUILD (or a command that cannot run) INCONCLUSIVE, because a compile error is not a test
  catching the change. The restore writes the original bytes with a FRESH mtime: an mtime-keyed
  build cache (cargo, make) would otherwise see the restored file as older than the mutant's build
  and keep running the mutant.

- **A KILLED BY ERROR usually asks you to fix the TEST, not the mutation.** The note says every
  catching test died on a raised exception before its assertion. Two test shapes cause most of
  them: a test proving a branch IGNORES an input feeds that input garbage, so the mutant that
  stops ignoring it raises while parsing it (give the ignored input a VALID value, and the mutant
  returns a wrong value the assertion catches); and a test that indexes a field only one outcome
  carries before checking the exit code (`out["data"]["step"]` raising `KeyError` once the mutant
  succeeds), where asserting the exit code or ok flag on its own line first turns the same arm
  into a kill by assertion. Narrow the mutation only when neither applies.
- **A TIMEOUT can hide a kill, and can leave state behind.** pytest runs on after the first
  failure, so a slow test elsewhere in the arm runs out the clock after a fast one already failed:
  the report names those as `failed_before_timeout`. Set `--timeout` above the longest wait of ANY
  test the arm runs, or name only the test meant to catch it. The kill takes the arm's process
  tree only: a container, work dir or temp build it started can still be there, so check and stop
  it before a re-run races it.
- **A battery's baseline runs every test any arm names**, the arms' own `tests` included, so a
  test already red on its own refuses the battery instead of reading KILLED. `--help` prints the
  spec layout.
- **Prove a test that lives in the same file as the code with `--mutate`, never `--revert`.**
  `--revert` of that file (a Rust `#[cfg(test)]` module) removes the test with the fix; a `--cmd`
  arm whose run then reports zero tests (`0 passed; 0 failed`, `no tests ran`) is INCONCLUSIVE,
  not SURVIVED, but it proves nothing either way.

- **A RED that fails only because a new helper is missing proves the helper is new, not the
  property.** `--revert` to the old code and a test that cannot import the helper it calls goes red
  on the missing name. Mutate the specific behaviour instead (drop the kwarg, restore the old
  literal), so the failure names the property under test.

## Reading a SURVIVED arm

A survivor says no test in THIS arm noticed the change. It does not say the code is dead or that a
test is missing. Work down this list before you write either:

1. **Run it against the whole suite.** An arm runs only the tests it names, and the test that pins
   the line can live in another file. If a differential over real data exists, run that too
   (`--cmd`): killed there means the fixtures lack that case.
2. **Can the test's input reach the line, and does its output depend on it?** A mutation of how an
   INVALID plan is handled cannot fail a test that feeds a valid one: re-aim the arm. For a
   fallback, ask what the output would be without it; if it is the same, change the input.
3. **Does something else do the mutated step's work?** A second guard in series, a poll loop that
   repeats the step, or a fixture that always pairs two conditions
   (`bitranox:process-test-design`, "A surviving mutation can be absorbed by the fixture"). Add an
   input only this line decides, hold the poll off, or assert on state only this line changes, such
   as a lock file the first guard prevents.
4. **A property that must hold on every repetition needs three rounds,** since a one-off effect can
   supply the difference between the first two.
5. **Only then is it equivalent.** Before deleting the code, name the property it might guard and
   run a check of that property, writing it if none exists. If the code goes, rerun the
   whole battery: a deleted clause can be what killed another arm.

After each change to the test, rerun the same arm and require KILLED.

## When the tool is not in reach

A `.pyc` is validated against the source's mtime SECOND and SIZE, so a length-preserving mutation
in the same second as the last edit is invisible to the cache, in both directions (a stale mutant
served after the restore, or a pre-mutation cache served in place of the mutant, which reads
SURVIVED). Hand-rolled, set `PYTHONDONTWRITEBYTECODE=1` in the pytest environment (pytest has no
`-B` flag and exits with a usage error on it), remove every `__pycache__` under the tree before and
after the arm, restore from a copy taken first with a plain copy (never `cp -p` or `copy2`,
which bring the OLD mtime back for a build cache to trust; never `git checkout --`, which discards
uncommitted work), and prefer a length-CHANGING mutation, which invalidates the cache on size alone.
