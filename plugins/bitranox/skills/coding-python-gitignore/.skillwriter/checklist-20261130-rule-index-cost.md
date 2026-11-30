# skill-writer checklist - coding-python-gitignore (2026-11-30, rule-index cost)

igittigitt 2.6.0 decides most rules by the path's last segment through a dictionary lookup, like
git's dir.c. The skill still said "per-path cost `O(depth x rules)`", which tells a reader that
trimming any rule makes matching cheaper. The sentence is replaced by a "Large rule sets stay
cheap" paragraph that names the indexed shapes and says every other rule is tried one by one. The
change is applied identically to the twin in `libs/igittigitt/skills/python-gitignore/`.

## PLAN
- [x] Receipt issued (`skill_receipt.py start meta-skill-writer`).
- [x] Ledger read (`skill_decisions.py show`): no conflict. Rejected d-20261126-f395b15b forbids
      release-history notes, so the text states current behaviour with no version stamp.
- [x] Skill type: reference. Test: retrieval questions answered with a direct quote or NONE plus
      a `Skill gaps` section: does trimming 400 name/suffix rules to 40 make matching 10x cheaper,
      and which of a set of rules adds per-path work.
- [x] Scope: the "Why igittigitt specifically" paragraph. Frontmatter unchanged.

## Ground truth (igittigitt 2.6.0)
- [x] Every example and every probe rule classified with the shipped `_rule_shape` (30 patterns):
      `*.pyc`, `*.tar.gz`, `*~`, `node_modules`, `build/`, `**/foo`, `a/**/*.log`, `a/b/**/*.log`,
      `doc/**`, `!keep.txt`, `!*.bak` indexed; `/build`, `/vendor/`, `src/*.py`, `**/build/*.log`,
      `x/*/y`, `*.py[co]`, `*.lo?`, `?b` one by one.
- [x] 50,000 matches, 3 runs each: 5 rules 0.21 s, 405 name/suffix rules 0.23 s, 405 anchored
      rules 2.85 s.
- [x] `dir_cache_max` "main speed-up on trees" re-measured and kept: a 417-rule tree walk takes
      0.66 s with the cache and 4.4-5.1 s with `dir_cache_max=0` (3 interleaved runs).

## RED
- [x] haiku and opus `baseline-probe`, given the old paragraph: opus answered "yes, about 10x
      cheaper" from `O(depth x rules)`; both tiers said all five rule kinds add per-path work.

## GREEN
- [x] haiku and opus, given the first new text: both answered "no" with a direct quote and named
      `/dist`, `src/*.gen.py`, `*.py[co]` as the rules that add work.
- [x] Round 2 (nine rules incl. `**/cache/*.tmp`, `!*.bak`, `logs/**/*.txt`, `/vendor/`): both tiers
      correct on all nine.
- [x] Round 3 (haiku, seven rules): six correct; `a/b/**/*.log` undecided because "a fixed
      directory" read as one directory (CLOSED: "a fixed path of one or more directories", plus
      the `a/b/**/*.log` example); round 4 checks that wording.
- [x] Round 4 (haiku, six rules incl. `x/y/z/**/*.tmp`, `logs/**`, `**/out/*.txt`, `!build/`):
      all six correct; its gaps were inferences the closed list already decides.
- [x] GREEN skill gaps: "anchored" never defined and `doc/**` read as a contradiction (CLOSED: the
      indexed shapes are listed, everything else is "every other pattern"); `*.egg-info` and
      `*.tar.gz` as a `*suffix` (CLOSED: "`*` followed by literal text"); negations (CLOSED:
      own bullet); no absolute figure for "about what a handful does" (DECLINED: the measured
      ratio depends on path depth and host; the sentence carries the decision a reader acts on);
      cache versus rule count, case-insensitive matching, parse time (DECLINED: outside what a
      reader trimming rules needs).
- [x] RED against GREEN, both directions: no correct RED answer is lost.

## REFACTOR
- [x] Tiers: haiku and opus for RED and GREEN, haiku for rounds 3 and 4.
- Decisions: d-20261130-b1d056f2

## Quality
- [x] Present tense; no session narrative, no scratch paths, no version stamp.
- [x] No address, hostname or machine path added.
- [x] Frontmatter untouched: no routing keyword moved.
- [x] Mirrored skill: the twin carries the same paragraph byte for byte.
