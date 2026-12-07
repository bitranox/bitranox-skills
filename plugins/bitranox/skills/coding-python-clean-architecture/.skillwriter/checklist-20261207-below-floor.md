# Review checklist - projects below the 3.12 floor (2026-12-07)

Change: the description names no Python version; the Target line reads "Python >=3.12 for new
projects"; a new paragraph says a project whose `requires-python` is below 3.12 uses the skill
unchanged, keeps its floor, writes only what the floor supports (with the common 3.11/3.12
constructs and their older forms), and checks with `pyright --pythonversion <floor>` plus the tests
on the floor's interpreter.

- [x] Step 0b: `skill_decisions.py show` listed rejected d-20261207-e1033fb6 (below-floor policy
      unstated); its reopen_if ("the user rules on how the skill treats a project below its floor")
      is answered by the user decision of 2026-12-07, carried in the superseding rule's evidence.
- [x] Premise measured: grep over the skill's six .md files for PEP 695 class/def generics,
      `type X =`, override, StrEnum, TaskGroup, tomllib, ExceptionGroup/except*, NotRequired,
      datetime.UTC, assert_never, LiteralString: 0 hits; control `@dataclass|Protocol`: 59 hits.
- [x] Every claim executed before GREEN: `pyright --pythonversion 3.10` reports StrEnum, override,
      `type` alias, `class Box[T]`, Self, TaskGroup, datetime.UTC, NotRequired, Never, assert_never,
      LiteralString and except*, and does not report `import tomllib`; a 3.10-only control file
      (`(str, Enum)`, TypeVar + `Protocol[T]`) has 0 errors; under 3.12 the newer file has 0 errors.
      `python3.10 -c 'import tomllib'` raises ModuleNotFoundError. `f"{Status.OPEN}"` on a
      `(str, Enum)` member gives `open` on 3.10 and `Status.OPEN` on 3.11 and 3.12; `.value` gives
      `open` on all three.
- [x] RED (SKILL.md before the change, headless `claude -p`, no tools, opus and haiku; scenario: a
      published library with `requires-python = ">=3.10"` to restructure). opus Q1: "Does the skill
      apply? No, at least not as written", deciding line the description and Target. Both tiers:
      Q2 (change the floor) and Q5 (how to check the floor) NOT STATED.
- [x] GREEN (same questions, new text, opus and haiku): Q1 yes, quoting "A project whose
      `requires-python` is below 3.12 still uses this skill."; Q2 no, quoting "Leave its
      `requires-python` as it is"; Q3 `class Status(str, Enum)` with `.value`; Q4
      `T = TypeVar("T")` + `class Repository(Protocol[T])`; Q5 pyright plus
      `uv run --python 3.10 pytest`, quoted.
- [x] Re-probe after the fix round ("the list names the common cases"), both tiers, with an
      off-list case (a timezone-aware UTC now on a 3.10 floor): both wrote
      `datetime.now(timezone.utc)` and quoted the pyright line. No new undecided gap.
- [x] Tiers and cells: opus and haiku, RED 2 cells, GREEN 2 cells, re-probe 2 cells.
- [x] Gaps declined:
      - typing_extensions backports vs "No compatibility shims": no user decision covers it;
        rejected d-20261207-c4b3a2c8.
      - re-exports and deprecation when a published library moves modules: covered by
        library-mode.md "Versioning & Deprecation" (lines 29-50, `deprecated()` helper, a
        deprecation window of at least one minor release).
      - which mode fits restructuring an existing library: SKILL.md mode selection already says
        "If ambiguous, ask the user"; predates this change and is not about the floor.
      - TypeVar variance of a narrow reader port: pyright --pythonversion 3.10 warns "Type variable
        "T" used in generic Protocol "Reader" should be covariant" (reportInvalidTypeVarUse), so
        the check the new text prescribes reports it.
      - Enum versus Literal for a closed set: owned by bitranox:coding-python-data-architecture.
      - CI matrix and installing a floor interpreter: owned by bitranox:coding-python-uv and
        bitranox:devops-bmk.
      - non-negotiables that may not fit a library, Clock port shape: predate this change, owned
        by library-mode.md and port-contracts.md, which the probe was not given.
- [x] Fix-round checks: added lines at most 100 columns (except the single-line description),
      fences balanced, frontmatter parses (`['description', 'name']`, description 304 chars).
- [x] Description changed, so skill_triggers.json and docs/skills.md regenerated.
- [x] ASCII only, no history lines, no private hosts or paths.
- [x] Decisions: d-20261207-dcdc35ae, d-20261207-92be392f, d-20261207-c4b3a2c8
