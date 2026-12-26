---
name: coding-python-refactoring
description: Use when restructuring Python code without changing behaviour - running ruff check --fix or --unsafe-fixes over SIM, UP, PLR or E712 findings, extracting or merging functions, moving or renaming a function, class or module, keeping a re-export in an old module, a mock.patch or monkeypatch target string after a move, a pickled or serialized class that moved, deleting an unused import in __init__.py, or proving with pytest that a refactor changed nothing. Loads alongside bitranox:coding-refactoring.
---

# Refactoring in Python

Python mechanisms for the refactoring rules. When to refactor, keeping refactors apart from
behaviour changes and the proof steps live in `bitranox:coding-refactoring`: load it alongside
this skill. This skill adds what ruff, pyright and pytest prove about a Python refactor and what
they miss. It ships no scripts.

Measured on ruff 0.17.6 and CPython 3.14 where a result is quoted.

## Auto-fixers: ruff

- **`ruff check --fix` applies only fixes ruff calls safe.** `--unsafe-fixes` adds the rest, and
  ruff's own docs say an unsafe fix can change runtime behaviour or drop comments. Measured on a
  small file with SIM, UP and E712 findings: 3 safe fixes, 8 more unsafe ones, and two of the
  unsafe ones changed results:
  - E712 turned `if flag == True: return True` / `return False` into `return flag`, so `g(2)`
    returned `2` where it returned `False`;
  - SIM201 turned `not s == "a"` into `s != "a"`, which differs for a class whose `__eq__` and
    `__ne__` are not each other's negation.
- Run it on the files the task touches, look first: `ruff check --fix --diff <files>`. Read every
  unsafe fix before applying it, one rule at a time (`--select E712 --unsafe-fixes`), and commit
  fixer output apart from hand edits.
- **F401 in `__init__.py` is unsafe for a reason:** removing an import there removes a name from
  the package's interface. A name that is a deliberate re-export goes in `__all__`.
- **UP042 (`(str, Enum)` to `StrEnum`) changes behaviour:** `str()` and an f-string of a member
  give `Class.MEMBER` for the mixin and the value for `StrEnum`, on the same interpreter.
- Complexity findings (`C901`, `PLR0912` branches, `PLR0915` statements) say where a split may
  help; the thresholds are project settings (`lint.mccabe.max-complexity`,
  `lint.pylint.max-branches`, `lint.pylint.max-statements`). A `# noqa` on one is not a finding
  your task owns unless the task touches that function; otherwise report it, leave the `noqa`.
- **When the refactor is the task,** "Find the work" in the router's `references/refactoring-job.md`
  holds the commands with targets: ruff C901/PLR0913/PLR0917 and preview PLR1702 (PLR0912 and
  PLR0915 run at ruff's defaults), `lizard`, `complexipy`, and pylint `duplicate-code` and `jscpd`
  for clones.

## Moving or renaming a name

- **Keep the old import working:** in the old module, `from new.place import name` and list it in
  `__all__`. Callers that do `from old import name` keep working. Do both before any `ruff --fix`:
  F401 deletes a re-export that `__all__` does not list.
- **Cutting a function or class out by AST starts at its first decorator.** `node.lineno` and
  `ast.get_source_segment` begin at the `def` or `class` line, so a moved `@dataclass` arrives
  without its decorator, and a deletion leaves the decorator behind on the next definition. Start
  at `min([node.lineno, *(d.lineno for d in node.decorator_list)])`, also when inserting above a
  definition; `end_lineno` is right. The imports the body needs do not come along.
- **A `mock.patch` target string patches a module attribute, not the function.** Measured after
  moving `slug` from `app.util` to `app.helpers` with a re-export left in `app.util`, and a caller
  that does `from app.helpers import slug`:
  - `mock.patch("app.util.slug", ...)`: the caller still ran the real `slug`;
  - `mock.patch("app.helpers.slug", ...)`: the real `slug` again;
  - `mock.patch("app.caller.slug", ...)`: patched.
  A test that patches the old path passes and asserts nothing. After a move, grep every
  `patch(`, `monkeypatch.setattr(` and `setattr(` string for the old dotted path and point it at
  the namespace the code looks the name up in.
- **A pickle stores the class's module path.** Measured: a `Rec` pickled from `app.old`, then
  `app/old.py` moved to `app/new.py`: `pickle.loads` raised `ModuleNotFoundError: No module named
  'app.old'`. A pickled function is stored the same way, by module and name. Keep the old module
  importable (a re-export of the class or function) while stored pickles exist.
- **A renamed dataclass or Pydantic field changes the serialized key**, and with it every stored
  record, API response and config file. Keep the wire name with an alias, or treat it as a
  behaviour change.
- **pyright strict sees typed call sites.** It does not see names in strings (`getattr`,
  `importlib.import_module`, entry points in `pyproject.toml`, `__all__` entries it cannot
  resolve), nor tests excluded by markers. Run `pyright` on the whole project, then grep.

## Proving the refactor changed nothing

- Same tests before and after: `pytest --collect-only -q > before.txt` on the base and again after,
  then `diff`: only a deleted helper's own tests may be missing (the router's test-edit rule);
  then the full gate (for a bmk project, `make test`).
- Characterization tests first, in their own commit, passing on the unchanged code. Make sure they
  can fail: `mutation_arm.py --mutate ... --test <node id>` (as the router says) on the line you
  will restructure must turn one of them red. Collect the exact node id first; `pytest -k` matches
  substrings and can run an unrelated test.
- What the suite exercises: `pytest --cov=<package> --cov-branch --cov-report=term-missing` on the
  module, and read the Missing column for the function you will change.
- Old against new on many inputs: compuse-toolbox `diffbehave.py`, or keep the old body as a
  private test helper and compare both over a list of inputs (edge values, empty, Unicode, None).

## Checklist (Python)

- [ ] ruff fixes limited to the task's files; each unsafe fix read; fixer output in its own commit
- [ ] Moved names re-exported from the old module and listed in `__all__`
- [ ] Every `patch(` / `monkeypatch.setattr(` string re-pointed after a move
- [ ] Moved classes and functions that are pickled or serialized stay importable from the old path
- [ ] `pytest --collect-only` identical before and after, less a deleted helper's tests; full gate
      green

## See also

`bitranox:coding-refactoring` (the rules these mechanisms serve),
`bitranox:coding-python-consistency` (two copies that compute the same value differently),
`bitranox:process-test-design` (characterization tests, mutation, patch seams),
`bitranox:coding-python-clean-architecture` (where a moved piece belongs).
