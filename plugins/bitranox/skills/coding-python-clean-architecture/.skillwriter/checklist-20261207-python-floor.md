# skill-writer checklist - coding-python-clean-architecture (Python floor 3.12)

- [x] Change: the description ("Python 3.12+ projects") and the Target line ("Python >=3.12") now
      name the floor that library-mode.md and script-mode.md already state.
- Decisions: d-20261207-452e6362, d-20261207-e1033fb6
- [x] Step 0b: `skill_decisions.py show coding-python-clean-architecture --kind rejected,removed
      --full` printed nothing; the one live rule (forbid-external-submodule-root-packages) is
      untouched.
- [x] RED, opus and haiku, on SKILL.md lines 1-16 plus library-mode.md's header and packaging
      block: both wrote ">=3.10" for an application and ">=3.12" for a library, and both answered
      that the two files disagree, quoting "**Target:** Python >=3.10" against "Target Python
      >=3.12".
- [x] GREEN, opus and haiku, same questions on the edited text: both wrote ">=3.12" for an
      application and a library and answered that the files agree, quoting the new Target line.
      Tiers: opus and haiku, 2 arms x 2 tiers = 4 cells.
- [x] Skill gaps from GREEN, each decided:
  - No application packaging snippet: covered elsewhere, script-mode.md:28
    `# requires-python = ">=3.12"`; declined (excerpt gap).
  - Non-Negotiables not visible: covered elsewhere, SKILL.md:619 "## Non-Negotiables Checklist";
    declined (excerpt gap).
  - What to do with a project below 3.12: declined, recorded as rejected d-20261207-e1033fb6 (a
    policy nobody has ruled on).
  - "No compatibility shims" read two ways: text this change does not touch, and the probes
    reported it in RED too; declined, out of scope for a floor change.
  - The skill listing shows the installed copy's "3.10+": that is the installed release, which
    this change replaces on update; declined.
- [x] GREEN diffed against RED both ways: no RED answer lost; the only change is the floor value.
- [x] docs/skills.md regenerated with `build_skill_docs.py` (one line changed).
- [x] ASCII only, no history lines, no private hosts or paths.
