# checklist - coding-refactoring: refactoring-job reference page

`references/refactoring-job.md` for a refactor that is the task itself: targets with their sources
(project lint config first, a research-based fallback), complexity and duplicate detectors, churn
ranking, duplicates, extract or inline, a simplification catalogue, module splits, judging the
result. SKILL.md gains a pointer sentence after the in-task rule, a reference table and
refactoring-job keywords in the description; the in-task rule itself is unchanged.

Decisions: d-20261129-79e484a0, d-20261129-789af87f, d-20261129-13eb5540

## RED

- [x] Baseline probes, opus and haiku, given the router and the Python companion SKILL.md only,
      answering an 8-question refactoring-job scenario (2 cells; probe outputs kept outside the
      repo). Neither named a duplicate detector or a churn ranking; neither gave targets with a
      cited source, an extraction criterion or a module-split criterion. Both Skill gaps sections
      opened with "No numeric targets."; haiku: "Refactor-as-whole-task is silent."

## Commands

- [x] Every command in the reference page executed against a scratch sample (a git repo with a
      planted Python and Rust function over every target, a cross-file clone pair and a control
      file): ruff 0.17.6 (`--show-settings`, the C901/PLR selection, preview PLR1702 and the
      no-preview control that reports "no effect"), lizard 1.26.1 on Python and Rust, complexipy
      9.0.0, clippy 0.1.95 with the four `clippy.toml` keys (exit 0 with warnings), jscpd 5.4.3
      (exit 0 with three clones), pylint 4.1.4 R0801 (exit 8, message filed under the run's last
      file; an in-file clone missed), git 2.53.0 churn ranking. Each plant flagged, each control
      silent. PMD CPD is UNRUN and its row says so.

## Size

- [x] SKILL.md 1,740 to 1,828 words (limit 1,860, `len(text.split())`); description 489 to 544
      characters (limit +80, cap 1024); front matter parses with a YAML loader.
- [x] ASCII only; prose lines fit 100 columns; `skill_decisions.py check` 0 findings.

## Review fix round

- [x] The description phrase moved after "splitting a long function or module": placed early it
      pushed renaming, moving, name and splitting out of the 14 head tokens the keyword router
      keeps (`build_skill_triggers.py` MAX_HEAD). The rebuilt `skill_triggers.json` entry equals
      the pre-change entry; the new words reach the model through the listed description only.
- [x] The pointer opens with "These rules govern a refactor inside another task." so a reader
      does not take the refactoring job as a fourth case of the in-task list. SKILL.md now
      1,837 words, description 544 characters.
