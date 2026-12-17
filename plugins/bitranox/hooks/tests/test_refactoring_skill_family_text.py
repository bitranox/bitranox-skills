"""Text checks for the refactoring skill family, which ships no scripts.

Four properties of the family's text break silently: front matter a YAML loader rejects, a
`bitranox:<name>` cross-reference to a skill that does not exist, a routing link lost on one
side, and a companion that drops the proof section the router's steps send the reader to.

The router's refactoring-job reference page adds five more: the router's link to it, its section
headings, a target row without its evidence word or source key (or a key that resolves to no URL),
its size and the router's, and the in-task refactor rule it must not widen.
"""

import re
from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")

SKILLS_DIR = Path(__file__).resolve().parents[2] / "skills"
GENERIC = "coding-refactoring"
COMPANIONS = ("coding-python-refactoring", "coding-rust-refactoring", "coding-bash-refactoring")
FAMILY = (GENERIC, *COMPANIONS)
REFERENCE = re.compile(r"bitranox:([a-z0-9][a-z0-9-]*[a-z0-9])")
PROOF_HEADING = "## Proving the refactor changed nothing"

JOB_LINK = "references/refactoring-job.md"
JOB_FILE = SKILLS_DIR / GENERIC / JOB_LINK
JOB_HEADINGS = (
    "## When this file applies",
    "## Targets",
    "## Find the work",
    "## Duplicates",
    "## Extract or inline",
    "## Simplification catalogue",
    "## Splitting a module",
    "## Run the job",
    "## Judge the result",
    "## Sources",
)
# 2000 held until the house gates (cyclomatic 10, 5 parameters) took about 50 words of the page.
JOB_MAX_WORDS = 2100
# 1900 held until the Bash row and the any-other-language paragraph took about 80 words.
ROUTER_MAX_WORDS = 2000
# A key starts with a letter and holds only letters, digits and hyphens, so `[<start>:<end>]` (a
# pylint report excerpt) and `[tool.pylint]` are not keys; `[text](url)` is a Markdown link.
SOURCE_KEY = re.compile(r"\[([A-Za-z][A-Za-z0-9-]*)\](?!\()")
SOURCE_ENTRY = re.compile(r"^- \[([A-Za-z][A-Za-z0-9-]*)\]")
EVIDENCE = re.compile(r"\b(?:MEASURED|CONVENTION)\b")
URL = re.compile(r"https?://\S+")
TABLE_SEPARATOR = re.compile(r"^\|[\s:|-]+\|$")
IN_TASK_RULE = "Refactor only when one of these holds:"
# The first line of each bullet, verbatim: a fourth bullet or a rewritten one widens the rule.
IN_TASK_BULLETS = (
    "- **Preparatory:** the restructure makes the change your task asks for smaller or safer"
    ' ("make the',
    "- **A third copy:** your change would otherwise add a third copy of logic that already exists"
    " twice.",
    "- **A review finding names it.** A fixer refactors what the finding asks, no more.",
)


def _text(skill):
    return (SKILLS_DIR / skill / "SKILL.md").read_text(encoding="utf-8")


def _front_matter(skill):
    lines = _text(skill).split("\n")
    assert lines[0] == "---", f"{skill}: SKILL.md does not open with front matter"
    end = lines.index("---", 1)
    return yaml.safe_load("\n".join(lines[1:end]))


def _references(skill):
    return sorted(set(REFERENCE.findall(_text(skill))))


def _headings(skill):
    return [line for line in _text(skill).split("\n") if line.startswith("## ")]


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


def test_the_router_defines_behaviour_and_the_proof_steps():
    headings = _headings(GENERIC)
    assert "## Prove nothing observable moved" in headings, headings
    assert "**Behaviour** is everything a caller outside the changed code can see" in _text(GENERIC)


@pytest.mark.parametrize("companion", COMPANIONS)
def test_each_companion_carries_the_proof_section_and_a_checklist(companion):
    headings = _headings(companion)
    assert PROOF_HEADING in headings, f"{companion} lacks {PROOF_HEADING!r}: {headings}"
    assert any(h.startswith("## Checklist") for h in headings), headings


def _job_text() -> str:
    return JOB_FILE.read_text(encoding="utf-8")


def _section(text: str, heading: str) -> list[str]:
    """The lines under `heading` up to the next `## ` heading; empty when the heading is absent."""
    lines = text.split("\n")
    if heading not in lines:
        return []
    body = lines[lines.index(heading) + 1 :]
    ends = [i for i, line in enumerate(body) if line.startswith("## ")]
    return body[: ends[0]] if ends else body


def _target_rows(text: str) -> list[str]:
    """The data rows of the Targets table: its header row and separator row dropped."""
    table = [line for line in _section(text, "## Targets") if line.startswith("|")]
    return [line for line in table[1:] if not TABLE_SEPARATOR.match(line)]


def _source_entries(text: str) -> list[tuple[str, str]]:
    """(key, entry text) per `- [Key] ...` bullet under Sources, its indented lines included."""
    entries: list[tuple[str, str]] = []
    for line in _section(text, "## Sources"):
        start = SOURCE_ENTRY.match(line)
        if start:
            entries.append((start.group(1), line))
        elif line.startswith(" ") and entries:
            key, joined = entries[-1]
            entries[-1] = (key, f"{joined}\n{line}")
    return entries


def _source_problems(text: str) -> list[str]:
    """Every key used before Sources that resolves to no single URL entry, and every unused key."""
    entries = _source_entries(text)
    bullets = [line for line in _section(text, "## Sources") if line.startswith("- ")]
    problems = [f"Sources line without a [Key] lead: {b!r}" for b in bullets[len(entries) :]]
    body = text.split("\n## Sources\n", 1)[0]
    used = set(SOURCE_KEY.findall(body))
    defined = [key for key, _ in entries]
    counts = {key: defined.count(key) for key in sorted(used)}
    problems += [f"[{k}] has {n} Sources entries" for k, n in counts.items() if n != 1]
    problems += [f"[{key}] entry holds no URL" for key, entry in entries if not URL.search(entry)]
    unused = sorted(set(defined) - used)
    problems += [f"[{k}] is listed under Sources but never used" for k in unused]
    return problems


def test_the_router_links_the_refactoring_job_reference():
    assert JOB_FILE.is_file(), f"{JOB_FILE} is missing"
    assert JOB_LINK in _text(GENERIC), f"{GENERIC} SKILL.md does not link {JOB_LINK}"


def test_the_job_reference_carries_every_section_in_order():
    headings = [line for line in _job_text().split("\n") if line.startswith("## ")]
    assert tuple(headings) == JOB_HEADINGS, headings


def test_every_target_row_states_its_evidence_and_every_key_resolves_to_a_url():
    text = _job_text()
    rows = _target_rows(text)
    assert rows, "no data row found in the Targets table, so this check examined nothing"
    problems = [f"no MEASURED or CONVENTION: {r[:60]!r}" for r in rows if not EVIDENCE.search(r)]
    problems += [f"no [Key]: {r[:60]!r}" for r in rows if not SOURCE_KEY.search(r)]
    assert _source_entries(text), "no Sources entry found, so the key check examined nothing"
    assert problems + _source_problems(text) == []


@pytest.mark.parametrize(
    ("path", "limit"),
    [(JOB_FILE, JOB_MAX_WORDS), (SKILLS_DIR / GENERIC / "SKILL.md", ROUTER_MAX_WORDS)],
    ids=["job-reference", "router"],
)
def test_the_word_budget_holds(path: Path, limit: int):
    words = len(path.read_text(encoding="utf-8").split())
    assert words <= limit, f"{path.name}: {words} words, over the budget of {limit}"


def test_the_in_task_refactor_rule_is_unchanged():
    lines = _text(GENERIC).split("\n")
    assert IN_TASK_RULE in lines, f"{GENERIC} lost the line {IN_TASK_RULE!r}"
    start = lines.index(IN_TASK_RULE) + 2
    assert lines[start - 1] == "", "the rule's list no longer follows its line after one blank line"
    end = lines.index("", start) if "" in lines[start:] else len(lines)
    bullets = [line for line in lines[start:end] if line.startswith("- ")]
    assert len(bullets) == 3, f"the rule lists {len(bullets)} conditions, not 3: {bullets}"
    assert tuple(bullets) == IN_TASK_BULLETS, bullets


# The house size numbers: the Fallback cell of each Targets row starts with its number. Two of them
# are gates because the bitranox templates select the ruff rules that enforce them (`C90`, `PLR`).
HOUSE_TARGETS = {
    "Function length": "20 lines",
    "Cyclomatic complexity": "10 (gate)",
    "Nesting depth": "2",
    "Parameters": "5 (Python, gate)",
}
GATE_RULE = "Two numbers are gates: the bitranox templates select ruff `C90`"
STALE_FALLBACKS = (
    "nloc=25",
    "max-nested-blocks = 3",
    "too-many-lines-threshold = 25",
    "excessive-nesting-threshold = 3",
)


def _fallback_cells() -> dict[str, str]:
    """Metric -> Fallback cell of the Targets table rows that carry a house number."""
    cells = {}
    for row in _target_rows(_job_text()):
        parts = [cell.strip() for cell in row.strip().strip("|").split("|")]
        if parts[0] in HOUSE_TARGETS:
            cells[parts[0]] = parts[1]
    return cells


@pytest.mark.parametrize("metric", sorted(HOUSE_TARGETS))
def test_job_fallback_is_the_house_number(metric):
    assert _fallback_cells()[metric].startswith(HOUSE_TARGETS[metric])


def test_job_names_the_two_gates():
    assert GATE_RULE in " ".join(_job_text().split())


@pytest.mark.parametrize("stale", STALE_FALLBACKS)
def test_job_keeps_no_stale_fallback_number(stale):
    assert stale not in _job_text()


def test_the_bash_companion_names_the_plain_call_beside_the_checked_one():
    """A function body that relied on `set -e` has two fixes; the call is the one-line fix."""
    bullets = _text("coding-bash-refactoring").split("\n- **")
    errexit = [b for b in bullets if b.startswith("`set -e` is off inside a function called")]
    assert len(errexit) == 1, f"expected one bullet on errexit in a condition, found {len(errexit)}"
    text = " ".join(errexit[0].split())
    assert "write `f` as a plain command" in text
    assert "no caller further up is tested" in text
    assert "`cmd || return`" in text
