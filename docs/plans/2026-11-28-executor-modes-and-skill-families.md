# Executor Modes and Two Skill Families Implementation Plan

> **For Claude:** skill TEXT in this plan is authored in the fable session under
> `bitranox:meta-skill-writer` (user directive 2026-11-02: plans and skill texts on fable). The
> test files, probes and derived artifacts may be dispatched (`opus`) under
> `bitranox:process-agents-subagent-driven-development`. Steps use checkbox (`- [ ]`) syntax.

**Goal:** the plan executor ships two modes, cheap and quality, in place of its single flow, and
both name two new skill families: input sanitization split by language ([46]) and refactoring
([49]).

**Architecture:** three milestones, each its own release. M1 turns `coding-input-sanitization`
into a language-neutral router with a Python and a Rust companion. M2 adds a refactoring family of
the same shape. M3 rewrites `process-agents-subagent-driven-development` into the two modes, after
that skill's `references/` split (another session's change, backlog [60]) has landed.

**Tech Stack:** Markdown skill texts, `skill_decisions.py` ledgers, pytest text checks under
`plugins/bitranox/hooks/tests/`, `build_skill_triggers.py`, `build_skill_docs.py`,
`bump_version.py`, `claude -p` probes (RED/GREEN), cargo 1.95.0 for every Rust example.

This plan is written at three altitudes because the work spans more than a day. Only M1 carries
detailed tasks. M2 and M3 get theirs once their checkpoint (C1, C2 below) is decided.

## Global Constraints

- User decision 2026-11-28, confirmed 22:55 CET: "keep cheap and quality, delete "C"". Two
  executor modes; the single-mode flow is removed. Delivered by M3.
- User decision 2026-11-28: "cheap und quality sollen ebenfalls benutzen :
  process-test-diven-development und coding-consistency, wowie coding-failure modes,
  coding-*-input sanitation, coding resiliance". Both modes name
  `process-test-driven-development`, `coding-consistency`, `coding-failure-modes`,
  `coding-input-sanitization`, `coding-resilience`, beside `coding-data-architecture` and
  `coding-performance-review`. Delivered by M3; the sanitization family by M1.
- User decision 2026-11-28: "Input-Sanitization ... fuer rust und python teilen wie auch die
  anderen Skills (in den Plan damit) - und ein refracturing skill sollten wir auch haben !".
  Delivered by M1 and M2.
- User decision 2026-11-28 ("Empfehlung uebernehmen"): implementers, fixers and the final reviewer
  load all of those skills; the per-task review of the quality mode stays spec + quality only;
  sanitization and resilience are skipped with a one-line reason when a task touches no untrusted
  input or external resource. Delivered by M3.
- User decision 2026-11-28 23:12 CET, [49] shape: "Router + Rust + Python (Recommended)". Delivered
  by M2.
- The name `coding-input-sanitization` stays and becomes the router: 12 other skills reference it
  (measured with grep on 11.29.7), and none of them may break.
- Every Rust example in a shipped skill compiles and its assertions run as tests on the installed
  toolchain (cargo 1.95.0 on the authoring machine), the rule `coding-rust-consistency` states for
  itself. Every Python claim that is moved keeps its "measured on" note.
- No skill of the two families is mirrored (checked in `hooks/mirrored_skills.py`: no entry), so
  no twin repo is touched.
- History is append-only, one version bump per pushed change, through `bump_version.py`. Another
  session works in this repo: every push is announced to it first, and the version is re-read
  from `origin/master` right before the bump.
- Public repo: no private project name, host name or absolute home path in any committed text.

## Frozen inputs

Staged read-only at `~/ab-runs-skillchores/modes-build/inputs/` with `SHA256SUMS`:

| File                                         | What it is                                |
|----------------------------------------------|-------------------------------------------|
| `cheap-flow.md`                              | the cheap arm's flow as it ran in the A/B |
| `quality-SKILL.md`                           | the quality arm's whole SKILL.md          |
| `quality-DIFF-vs-11.28.txt`                  | its 11 hunks against the shipped 11.28.0  |
| `coding-input-sanitization-SKILL-11.29.7.md` | the sanitization skill M1 starts from     |

Base commit of this plan: the commit titled "Split coding-python-textual routing tables out of
SKILL.md (11.29.7)".

## Elephants in the room

1. **"Cheap" gets dearer.** The cheap arm missed its cost bar by 0.46 USD while naming two
   specialist skills. The decisions above add five more, plus the refactoring family, to every
   implementer and fixer. Nobody has measured what that costs. M3 measures the token load of the
   whole set before the text ships and reports it; the skip rule for sanitization and resilience
   is the only brake decided so far.
2. **Neither mode was measured in the form it ships.** The A/B arms ran without TDD,
   consistency, sanitization, resilience and refactoring in their briefs. M3 ships an untested
   combination; the measurement is the later Python-workpiece run ([47]), outside this plan.
3. **Parallel waves never fired.** The A/B sandbox made the workpiece's `.git` read-only, so
   `git worktree add` failed and the quality arm ran serially. Shipping waves switched on ships
   an unexercised procedure. Put to the user at C2.
4. **The third mode of the first request is gone.** [45] began with "make a third, ultra mode".
   Its two ingredients (data architecture and performance) are now in both modes, so no third
   mode is built. Stated here so the cut is a recorded choice, not an omission.
5. **A refactoring skill may already exist elsewhere.** This marketplace has none (no skill name
   matches `refactor` or `simplif`), but the session lists a third-party `simplify` skill and a
   `code-simplifier` plugin. M2 starts with a survey, so the family adds what those lack instead
   of restating them.
6. **How a mode is chosen is undecided.** Nothing recorded says who picks the mode, what the
   default is, or what becomes of Attended Mode. C2.
7. **The Rust sanitization text is new knowledge, not a move.** The current skill is Python
   throughout. A Rust companion written from memory would teach wrong crate APIs with confidence;
   M1 builds a scratch crate and runs every claim before the text is written.

## HIGH plan

| Milestone | Delivers                                                   | Backlog | Blocked on                          |
|-----------|------------------------------------------------------------|---------|-------------------------------------|
| M1        | sanitization router + Python companion + Rust companion    | [46]    | nothing                             |
| M2        | refactoring router + Python companion + Rust companion     | [49]    | checkpoint C1 (the survey's result) |
| M3        | executor with a cheap and a quality mode; single flow gone | [45]    | the `references/` split, and C2     |

Cut from this plan: a third mode; the A/B of the two modes on a Python workpiece ([47] carries
it); pruning the A/B branches.

**Checkpoint C1 (after M2's survey, mine to decide, logged):** which refactoring rules the
family holds beyond what the surveyed skills already give.

**Checkpoint C2 (before M3, the user's, one question at a time):** (a) who picks the mode and
which is the default; (b) whether parallel waves ship switched on, or as an option until a run
has exercised them; (c) what Attended Mode becomes.

Risks, ranked: M3's text conflicts with the other session's split (mitigated by waiting for its
section-to-file list); the cost of the skill set (elephant 1); a Rust claim that holds on one
crate version only (each example names the crate version it ran on).

## MID plan

### M1: sanitization family

- `coding-input-sanitization` (router): the principle (boundary, two directions), where it
  applies, the in-rules and the sink table stated without a language's API, the differential
  parser rule and the replica method, the checklist, the common mistakes that hold in any
  language, and a "Route by language" table. Its description keeps every keyword it has and names
  both companions.
- `coding-python-input-sanitization`: every Python-specific rule the router gives up, moved
  word for word: Pydantic lax-mode fields, the case rule, strict CSV, `html.escape` modes,
  `HttpUrl` normalisation, `re.fullmatch` and `isdigit`, the `isascii` shortcut, `subprocess`
  argv and `shlex`, `Path.resolve` confinement, `pickle` and `yaml.load`.
- `coding-rust-input-sanitization`: the same headings for Rust, each claim run first: serde
  `deny_unknown_fields` and bounded fields, newtypes with `TryFrom`, `str::parse` strictness
  against the Python list (signs, underscores, whitespace, non-ASCII digits), sqlx bound
  parameters, template autoescape, `std::process::Command` argv and a leading `-`, path
  confinement with `canonicalize` plus `starts_with`, the `url` crate's host normalisation
  against the numeric and trailing-dot spellings, regex anchoring (`is_match` is unanchored).
- Interface between them: the router's sink table is the list of headings each companion must
  answer; a test fails when a companion lacks one.
- Verification: lossless-move check (every line of the frozen 11.29.7 text is in the router or
  the Python companion), family text test, routing probe on opus and haiku, RED/GREEN probe per
  new skill, the Rust scratch crate green, `repo-gate.py --ci`.

### M2: refactoring family (detailed after C1)

- Survey the public catalogues and the two skills named in elephant 5; record what each covers.
- `coding-refactoring` (router), `coding-python-refactoring`, `coding-rust-refactoring`, same
  shape and same verification as M1. Working outline, to be confirmed at C1: behaviour stays
  fixed and is proven by a test that existed before the change; one kind of change per commit;
  a moved name keeps every caller; what the type checker proves about a rename and what it does
  not; when not to refactor inside a task.

### M3: two executor modes (detailed after C2 and the split)

- Read the split commit's section-to-file list; re-base the 11 quality hunks onto the files
  those sections now live in.
- Quality mode: the shipped flow plus lens review of the plan, specialist skills, the 11-lens
  final review with one fix round, then the failure-modes review; waves per C2 (b).
- Cheap mode: the frozen `cheap-flow.md` generalised (no workpiece names, the repo's own gate in
  place of the cargo commands), with no per-task review.
- One "Skills every writer loads" section both modes point at, with the skip rule; the per-task
  reviewer is named as the exception.
- Remove the single flow; update every skill that cites it (`process-plan-writing-plans`'
  handoff text names "Subagent-Driven" and "Attended").
- Measure the token load of the skill set per implementer, by request usage from `claude -p`
  against an empty baseline, never bytes divided by four, and report it before the push.
- Verification: decisions ledger answered, `repo-gate.py --ci`, a dry dispatch of each mode on a
  scratch plan with two tasks, reading the ledger lines each mode must write.

## DETAILED plan: M1

Work in the worktree `.claude/worktrees/ow45-modes` (branch `ow45-modes`). Run tests with the
CI dependency set:

```bash
env -u VIRTUAL_ENV uv run --with pytest --with PyYAML --with lxml --with defusedxml \
  --with ruamel.yaml --with httpx2 python -m pytest plugins/bitranox/hooks/tests/ -q
```

### Task 1: family text test, RED

**Files:**
- Create: `plugins/bitranox/hooks/tests/test_input_sanitization_skill_family_text.py`

**Interfaces:**
- Produces: the names `coding-python-input-sanitization` and `coding-rust-input-sanitization`,
  and the rule that every sink named in the router's table has a heading in each companion.

**Out of scope:**
- `test_consistency_skill_family_text.py` - the pattern this file follows; it is not generalised
  into a shared helper here, because a third family (M2) decides the helper's shape.

**STOP conditions:**
- the router's sink table has no first column a test can read as a list of sink names.

- [ ] **Step 1: Write the test**

```python
"""Text checks for the input-sanitization skill family, which ships no scripts.

Four properties of the family's text break silently: front matter a YAML loader rejects, a
`bitranox:<name>` cross-reference to a skill that does not exist, a routing link lost on one
side, and a sink the router names that a companion never answers.
"""

import re
from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")

SKILLS_DIR = Path(__file__).resolve().parents[2] / "skills"
GENERIC = "coding-input-sanitization"
COMPANIONS = ("coding-python-input-sanitization", "coding-rust-input-sanitization")
FAMILY = (GENERIC, *COMPANIONS)
REFERENCE = re.compile(r"bitranox:([a-z0-9][a-z0-9-]*[a-z0-9])")
SINK_ROW = re.compile(r"^\| ([A-Z][A-Za-z /()]+?) +\| ", re.MULTILINE)
EXPECTED_SINKS = 8


def _text(skill):
    return (SKILLS_DIR / skill / "SKILL.md").read_text(encoding="utf-8")


def _front_matter(skill):
    lines = _text(skill).split("\n")
    assert lines[0] == "---", f"{skill}: SKILL.md does not open with front matter"
    end = lines.index("---", 1)
    return yaml.safe_load("\n".join(lines[1:end]))


def _references(skill):
    return sorted(set(REFERENCE.findall(_text(skill))))


def _router_sinks():
    table = _text(GENERIC).split("## On the way OUT", 1)[1].split("\n## ", 1)[0]
    return [name.strip() for name in SINK_ROW.findall(table) if name.strip() != "Sink"]


@pytest.mark.parametrize("skill", FAMILY)
def test_front_matter_parses_to_name_and_description_only(skill):
    meta = _front_matter(skill)
    assert sorted(meta) == ["description", "name"]
    assert meta["name"] == skill
    assert meta["description"].startswith("Use when ")
    assert len(meta["description"]) <= 1024


@pytest.mark.parametrize("skill", FAMILY)
def test_every_cross_reference_names_an_existing_skill(skill):
    refs = _references(skill)
    assert refs, f"{skill}: no bitranox: reference found, so this check examined nothing"
    missing = [ref for ref in refs if not (SKILLS_DIR / ref / "SKILL.md").is_file()]
    assert missing == [], f"{skill} points at skills that do not exist: {missing}"


def test_the_router_routes_to_each_companion_in_body_and_description():
    refs = _references(GENERIC)
    description = _front_matter(GENERIC)["description"]
    for companion in COMPANIONS:
        assert companion in refs, f"{GENERIC} body does not route to {companion}"
        assert companion in description, f"{GENERIC} description does not name {companion}"


@pytest.mark.parametrize("companion", COMPANIONS)
def test_each_companion_loads_the_router(companion):
    assert GENERIC in _references(companion)
    assert f"bitranox:{GENERIC}" in _front_matter(companion)["description"]


def test_the_router_names_the_expected_number_of_sinks():
    assert len(_router_sinks()) == EXPECTED_SINKS, _router_sinks()


@pytest.mark.parametrize("companion", COMPANIONS)
def test_each_companion_answers_every_sink_the_router_names(companion):
    headings = {line[4:].strip() for line in _text(companion).split("\n") if line.startswith("### ")}
    missing = [sink for sink in _router_sinks() if sink not in headings]
    assert missing == [], f"{companion} has no '### <sink>' heading for: {missing}"
```

- [ ] **Step 2: Run it, expect RED for the right reason**

Run the command above with `-k input_sanitization`. Expected: `9 failed, 3 passed` (measured on
the base commit when this plan was written): the companion-parametrized tests
fail with `FileNotFoundError` on `coding-python-input-sanitization/SKILL.md`;
`test_the_router_names_the_expected_number_of_sinks` PASSES already (the 11.29.7 table has 8
sink rows: SQL, HTML / templates, Shell / subprocess, File path, Deserialization, Outbound URL
(SSRF), Log / response header, Device command stream). If that one fails, fix `SINK_ROW` before
going on: it is the control that the reader of the table works.

- [ ] **Step 3: Commit the test alone** (`git add` it first; the commit gate runs the hooks
  suite, so this commit is made together with Task 2's first GREEN, not on a red suite).

### Task 2: move the Python text, lossless

**Files:**
- Modify: `plugins/bitranox/skills/coding-input-sanitization/SKILL.md`
- Create: `plugins/bitranox/skills/coding-python-input-sanitization/SKILL.md`
- Create: `plugins/bitranox/skills/coding-python-input-sanitization/.skillwriter/checklist-20261128-new-skill.md`
- Append (through `skill_decisions.py add --from-file` only): both skills' `decisions.jsonl`

**REQUIRED SUB-SKILL:** `bitranox:meta-skill-writer`. Run
`python3 plugins/bitranox/hooks/skill_decisions.py show coding-input-sanitization` before the
first edit, and answer every live `rule` entry whose anchor leaves the router with a superseding
entry naming the companion.

**Move map** (source = the frozen 11.29.7 text; "stays" = router, "moves" = Python companion):

| Source passage                                                       | Goes                                                                                                    |
|----------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------|
| Overview, Where this applies                                         | stays                                                                                                   |
| IN: typed model, bound length, arbitrary bytes (first two sentences) | stays, with "(Pydantic in Python)" replaced by a pointer to the language skill                          |
| IN: the `isascii` / `isprintable` shortcut sentence                  | moves                                                                                                   |
| IN: lax-mode model field, case rule per character, strict CSV        | moves                                                                                                   |
| When a different parser reads the value (both paragraphs)            | stays; the `parse_qs` / Go mismatch list stays as the worked example                                    |
| Sink table                                                           | stays with the Rule column worded without an API; the Python API cells move under `### <sink>` headings |
| HTML built by hand, Outbound URL paragraphs                          | move, under `### HTML / templates` and `### Outbound URL (SSRF)`                                        |
| Quick checklist                                                      | stays; the four Python-API lines move to a companion checklist                                          |
| Common mistakes 1-6                                                  | stay                                                                                                    |
| Common mistake "A regex or `isdigit()` ..."                          | moves                                                                                                   |
| Language notes                                                       | replaced by the "Route by language" table                                                               |

- [ ] **Step 1:** write the companion from the moved passages, word for word, under the headings
  the router's sink table names, with a frontmatter description that starts "Use when " and ends
  "Loads alongside bitranox:coding-input-sanitization."
- [ ] **Step 2:** edit the router; add this table after the Overview:

```markdown
## Route by language

| Code at the boundary | Load as well                                                                                |
|----------------------|---------------------------------------------------------------------------------------------|
| Python               | `bitranox:coding-python-input-sanitization` (Pydantic lax mode, `re`, `html.escape`, URLs)  |
| Rust                 | `bitranox:coding-rust-input-sanitization` (serde, `str::parse`, `Command`, the `url` crate) |
| anything else        | nothing: this skill alone; take each sink's primitive from the language's own library       |
```

- [ ] **Step 3: lossless check.** Every non-blank line of the frozen text, with its leading
  list marker and whitespace stripped, must occur in the router or the Python companion; list
  the misses and account for each (a re-padded table row or a deliberately reworded pointer):

```bash
python3 - <<'EOF'
from pathlib import Path
import re
frozen = Path.home() / "ab-runs-skillchores/modes-build/inputs/coding-input-sanitization-SKILL-11.29.7.md"
skills = Path("plugins/bitranox/skills")
norm = lambda s: re.sub(r"\s+", " ", s).strip()
new = norm(" ".join((skills / n / "SKILL.md").read_text(encoding="utf-8")
                    for n in ("coding-input-sanitization", "coding-python-input-sanitization")))
sentences = [norm(s) for s in re.split(r"(?<=[.:])\s+(?=[A-Z`*\[-])", norm(frozen.read_text(encoding="utf-8"))) if len(norm(s)) > 40]
missing = [s for s in sentences if s not in new]
print(f"{len(sentences)} sentences checked, {len(missing)} missing")
for s in missing:
    print("MISSING:", s[:160])
EOF
```

Expected: a non-zero "checked" count and every `MISSING` line explained in the checklist file.
Control: delete one moved paragraph from the companion, re-run, and see it listed; restore it.

- [ ] **Step 4:** the Task 1 tests for the router and the Python companion pass; the Rust ones
  still fail on the missing file.

### Task 3: Rust claims, run before written

**Files:**
- Create (scratchpad, not the repo): a cargo crate `sanit-probe` with one test per claim
- Create: `plugins/bitranox/skills/coding-rust-input-sanitization/SKILL.md` and its
  `.skillwriter/checklist-20261128-new-skill.md`; ledger through `skill_decisions.py`

**REQUIRED SUB-SKILLS:** `bitranox:meta-skill-writer`, `bitranox:coding-rust`.

**STOP conditions:**
- a crate needed for a claim cannot be fetched (no network): write the claim down as unverified
  in the checklist and leave it OUT of the skill text.

- [ ] **Step 1:** in the scratch crate, write one `#[test]` per row and record the result. Each
  row is a question, not an expected answer; the skill states what the run showed.

| Claim to settle                                                                                                                                         | Crate             |
|---------------------------------------------------------------------------------------------------------------------------------------------------------|-------------------|
| what `"1_0"`, `"+2"`, `" 7 "`, `"007"`, an Arabic-Indic digit and a 5000-digit string do in `str::parse::<i64>` and `::<u32>`                           | std               |
| whether serde rejects an unknown field without `deny_unknown_fields`, and with it                                                                       | serde, serde_json |
| whether a `String` field has any length bound by default, and the shape of a bounded newtype with `TryFrom<String>` and `#[serde(try_from = "String")]` | serde             |
| what `serde_json` does with a duplicate key and with a key differing only in case                                                                       | serde_json        |
| whether `Regex::is_match` is anchored; the anchored spelling; whether `\d` matches non-ASCII digits                                                     | regex             |
| whether `Command::new(p).arg(user)` passes a leading `-` through as an option, and that no shell runs                                                   | std               |
| what `Path::new(base).join("../x")` and `.join("/etc/passwd")` return, and `canonicalize` + `starts_with` on each (and on a path that does not exist)   | std               |
| what `Url::parse` gives as host for `http://2130706433/`, `http://0x7f.1/`, `http://LOCALHOST./`, and `http://192.0.2.10:8000\@evil.example/`           | url               |
| whether `sqlx::query(...).bind(v)` keeps `v` out of the SQL text (assert on the query string)                                                           | sqlx (no DB)      |
| whether the chosen template crate escapes `<` by default and how a value opts out                                                                       | askama            |
| what `String::from_utf8` and `from_utf8_lossy` do with invalid bytes and with NUL                                                                       | std               |

- [ ] **Step 2:** `cargo test` in the scratch crate: all green, `Cargo.lock` versions noted.
- [ ] **Step 3:** write the companion: opening lines as in `coding-rust-consistency` ("Every
  code example here compiles and its assertions ran as tests on ..." with the versions from
  Step 2), an "On the way IN" part, then one `### <sink>` heading per router sink, each with the
  primitive, the "never", and the measured edge case. A sink with no Rust-specific content says
  so in one line under its heading.
- [ ] **Step 4:** all Task 1 tests pass.

### Task 4: probes

**REQUIRED SUB-SKILL:** `bitranox:meta-skill-writer` (its RED/GREEN and routing-probe steps).

- [ ] **Step 1: routing probe**, opus and haiku, 10 prompts: 4 Python boundary tasks, 4 Rust,
  2 neutral (a Go handler, "what is sanitization"). Pass: the router is chosen in 10 of 10 and
  the right companion in the 8 language prompts. Build the probe tree outside the session's
  temp directory, and put `--` before the prompt.
- [ ] **Step 2: RED/GREEN per new skill**, text-only subagent (`bitranox:baseline-probe`): one
  scenario per companion whose correct answer needs a moved or new rule (Python: a quantity
  field fed `"1_0"`; Rust: a path joined with a user-supplied absolute path). RED without the
  skill text, GREEN with it; re-run GREEN on the final text after any fix.
- [ ] **Step 3:** record both in the checklist files, with the commands.

### Task 5: derived artifacts, changelog, release

**Files:**
- Modify (generated): `plugins/bitranox/hooks/skill_triggers.json`, `docs/skills.md`
- Modify: `README.md` (skill count), `docs/installation.md` if it states the count,
  `CHANGELOG.md`, `plugin.json` and `pyproject.toml` through the jig

- [ ] **Step 1:** `python3 plugins/bitranox/hooks/build_skill_triggers.py` and
  `python3 plugins/bitranox/hooks/build_skill_docs.py`; raise the README count by 2 after
  reading the current number from the file.
- [ ] **Step 2:** update the skills that name the old Python-only content. Run
  `grep -rn 'coding-input-sanitization' plugins/bitranox/skills --include=SKILL.md` and, for each
  of the 12 referencing skills, decide by its sentence: a pointer to the principle stays; a
  pointer to a moved Python rule (the `re.fullmatch` / `isdigit` rule cited from the tree-top
  memory hook, the lax-mode rule) is re-pointed to the companion.
- [ ] **Step 3:** write `notes.md` (`### Added` the two skills, `### Changed` the router), then
  `git fetch` and `uv run plugins/bitranox/hooks/bump_version.py --part minor --changelog notes.md`.
- [ ] **Step 4:** `python3 plugins/bitranox/hooks/repo-gate.py --ci`. Expected: exit 0.
- [ ] **Step 5:** commit in one command of its own, announce the push to the other session,
  push `ow45-modes:master`, then `ci_wait.py --ref HEAD`. Delete backlog line [46] in that
  commit; its closing reason goes in the commit message.

## M2 and M3 tasks

Not written yet, on purpose: M2's tasks follow checkpoint C1, M3's follow checkpoint C2 and the
other session's split. Task-level text for a choice not yet made would be a stale brief.

## Self-review notes

- Spec coverage: each quoted decision in Global Constraints names its milestone. Clauses owned by
  M3 (both modes, the skill list, the per-task review exception, the skip rule) have no task yet,
  as the section above says.
- Memory and time bounds: no code path here takes caller-sized input; the lossless check reads
  three files of known size.
- Platforms: the new test is pure text reading with `encoding="utf-8"` and runs on every CI cell.
- Run: Task 1's test file, extracted from this plan, against the base commit: 9 failed, 3 passed,
  the sink-count control among the passes. Nothing else in M1 is code that can run before its text
  exists.
