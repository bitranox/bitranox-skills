# checklist - new skill: coding-python-refactoring

Python mechanisms for the refactoring rules: ruff fix safety, moving names (re-exports,
`mock.patch` targets, pickle, serialized field names), what pyright sees, and pytest proof
commands.

Decisions: d-20261129-cae911ad, d-20261129-be29bcaf, d-20261129-28b78d27

## RED

- [x] Baseline shared with the router (see its checklist): opus knew the unsafe-fix risk in
      general; neither tier named a measured behaviour change, the patch-target trap or pickle.

## GREEN

- [x] Every stated behaviour ran first: ruff 0.17.6 on an 11-finding sample (3 safe, 8 unsafe
      fixes; E712 and SIM201 changed results, run old against new); `mock.patch` after a move
      (three targets, one took effect); pickle after a module move (`ModuleNotFoundError`);
      `(str, Enum)` vs `StrEnum` str() on 3.11 and 3.14.
- [x] Retrieval probes, two rounds, opus and haiku (4 cells): round two 0 NONE answers.

## REFACTOR

- [x] Closed: a `noqa` on a complexity finding outside the task is reported and left; the
      `mutation_arm.py` invocation points at the router's line.
- [x] Declined: per-version ruff behaviour beyond 0.17.6 (the text names the version).
