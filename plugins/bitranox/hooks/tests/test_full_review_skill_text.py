"""Text checks for the coding-full-review skill and the proposal that routes a review request to it.

The skill is a fixed reviewer table, two stages and an order. Each test pins one of them, so an
edit that drops a reviewer, moves consistency or documentation back into the first stage, lets the
documentation reviewer take its pages from the diff or drop the packaging text fields from its
list, lets a fixer repair a documentation defect that predates the change or edit the README of a
repo that is not the user's, buries or drops the documentation notice, starts a README job without
the user's word, points at a script or rubric that no longer exists, or stops the requesting skill from proposing the full review
fails here instead of reaching readers. The router test checks that a user's review request surfaces
the skill from the shipped trigger map.
"""

import json
import re
from pathlib import Path

import pytest

import skill_router as R

yaml = pytest.importorskip("yaml")

PLUGIN = Path(__file__).resolve().parents[2]
SKILLS_DIR = PLUGIN / "skills"
SKILL = "coding-full-review"
REQUESTING = "process-review-requesting-code-review"
REFERENCE = re.compile(r"bitranox:([a-z0-9][a-z0-9-]*[a-z0-9])")
TABLE_ROW = re.compile(r"^\| ([0-9]+) +\| ([0-9]+) +\| `bitranox:([a-z0-9-]+)` +\|", re.MULTILINE)
PLUGIN_PATH = re.compile(r"\$CLAUDE_PLUGIN_ROOT/(skills/[A-Za-z0-9_./-]+)")

EXPECTED_ORDER = [
    (1, 1, "coding-input-sanitization"),
    (2, 1, "coding-failure-modes"),
    (3, 1, "coding-resilience"),
    (4, 1, "coding-data-architecture"),
    (5, 1, "process-test-design"),
    (6, 1, "coding-clean-architecture"),
    (7, 1, "coding-refactoring"),
    (8, 1, "coding-performance-review"),
    (9, 2, "coding-consistency"),
    (10, 2, "docs-write-readme"),
]
DOCS_REVIEW = SKILLS_DIR / "docs-write-readme" / "references" / "review.md"


def _raw(skill=SKILL):
    return (SKILLS_DIR / skill / "SKILL.md").read_text(encoding="utf-8")


def _flat(skill=SKILL):
    return " ".join(_raw(skill).split())


def _front_matter(skill=SKILL):
    lines = _raw(skill).split("\n")
    assert lines[0] == "---", "SKILL.md does not open with front matter"
    return yaml.safe_load("\n".join(lines[1 : lines.index("---", 1)]))


def test_front_matter_parses_to_name_and_description_only():
    meta = _front_matter()
    assert sorted(meta) == ["description", "name"]
    assert meta["name"] == SKILL
    assert meta["description"].startswith("Use when the user asks for a review")
    assert len(meta["description"]) <= 1024


def test_the_reviewer_table_lists_the_ten_skills_in_order_and_stage():
    rows = [(int(n), int(stage), skill) for n, stage, skill in TABLE_ROW.findall(_raw())]
    assert rows == EXPECTED_ORDER


@pytest.mark.parametrize(
    "skill",
    ["coding-data-architecture", "coding-clean-architecture", "coding-performance-review"],
)
def test_data_architecture_architecture_and_performance_run_only_when_code_outside_tests_changed(
    skill,
):
    row = next(line for line in _raw().split("\n") if f"`bitranox:{skill}`" in line)
    runs = row.rstrip(" |").rsplit("|", 1)[1].strip()
    assert runs == (
        "when the change adds or edits code outside its tests; a change of only prose, Markdown"
        " or tests skips it"
    )


def test_stage_two_runs_consistency_and_documentation_over_the_stage_one_fix_commits():
    stage_two = [skill for _, stage, skill in EXPECTED_ORDER if stage == 2]
    assert stage_two == ["coding-consistency", "docs-write-readme"]
    flat = _flat()
    assert "over the whole range including the stage 1 fix commits" in flat
    assert (
        "Dispatch the consistency reviewer (9) and the documentation reviewer (10) together" in flat
    )
    assert "read each stage 1 fix commit against the finding it answers" in flat


def test_the_documentation_reviewer_lists_pages_from_the_repo_and_executes_examples():
    flat = " ".join(_docs_section().split())
    assert "List the pages from the repo at HEAD, never from the diff." in flat
    for kind in ("README", "CHANGELOG", "`docs/`", "`--help`", "`SKILL.md`"):
        assert kind in flat, f"the page list does not name {kind}"
    assert "Completeness:" in flat
    assert "Correctness: execute, do not read." in flat
    assert "compare the RESULT" in flat


def _docs_section():
    page = DOCS_REVIEW.read_text(encoding="utf-8")
    return page.split("## 2. Pages, completeness, correctness", 1)[1].split("\n## ", 1)[0]


def test_the_documentation_reviewer_is_dispatched_with_its_skill_and_its_review_page():
    stage_two = " ".join(_raw().split("## Stage 2", 1)[1].split("\n## ", 1)[0].split())
    for path in ("SKILL.md", "references/review.md"):
        assert f"`$CLAUDE_PLUGIN_ROOT/skills/docs-write-readme/{path}`" in stage_two
    assert "the second one is what it follows, beginning with the scope check" in stage_two
    row = next(line for line in _raw().split("\n") if "`bitranox:docs-write-readme`" in line)
    assert "always, its references/review.md" in row
    assert "each dispatched as its stage below says" in _flat(), "report only names no dispatch"


def test_the_scope_reaches_every_fixer_before_the_first_stage():
    before = _raw().split("## Before the first dispatch", 1)[1].split("\n## ", 1)[0]
    flat = " ".join(before.split())
    assert "settle whose repo it is" in flat
    assert "Every fixer's dispatch names the result." in flat
    assert "**In a repo that is not ours no fixer edits the README,**" in flat
    assert "also when its own fix makes the README false" in flat


def _section(heading):
    return " ".join(_raw().split(f"\n## {heading}\n", 1)[1].split("\n## ", 1)[0].split())


def test_the_fixer_corrects_only_what_the_change_made_wrong_on_a_page():
    stage_two = _section("Stage 2")
    assert "**the change itself made wrong or left out**" in stage_two
    assert "on every page, the README only in the user's own repo" in stage_two
    assert "for how a page is written and not for a README job" in stage_two
    assert "never edits `ai-stance.md` and changes nothing on GitHub" in stage_two


def test_a_licence_text_is_added_only_beside_a_part_the_change_adds():
    stage_two = _section("Stage 2")
    assert "A licence text missing beside a part the change adds is no question" in stage_two
    assert (
        "and beside a part that was shipped before the change, it goes into the report" in stage_two
    )


def test_a_documentation_fix_has_a_check_in_a_repo_without_tests():
    stage_two = _section("Stage 2")
    assert "In a repo without tests this is the whole check" in stage_two
    assert "the gate.py paragraph of the contract has nothing to run there" in stage_two


def test_the_documentation_notice_opens_the_report_and_starts_no_job():
    report = _section("The report")
    assert report.startswith("- **The documentation notice, near the top,**")
    notice = report.split(" - ", 1)[0]
    assert "above the scope, the fixed findings and every other list" in notice
    assert "however minor, in words that need no finding number to be understood" in notice
    assert "I recommend a job with `docs-write-readme`; it starts when you say so." in notice
    assert "Nothing wrong: one line that both were checked" in notice
    assert "Never start that job yourself, also when the user asked for fixes." in notice
    assert "In a repo that is not ours there is no notice." in notice


def test_the_body_fits_into_what_a_compaction_keeps():
    lines = _raw().split("\n")
    assert len("\n".join(lines[lines.index("---", 1) + 1 :])) <= 20_000 - 200


def test_the_page_list_takes_packaging_text_fields_and_leaves_technical_fields_out():
    flat = " ".join(_docs_section().split())
    assert "Add the human-readable text fields of the packaging metadata" in flat
    for field in ("`pyproject.toml`", "`plugin.json`", "`marketplace.json`", "keywords"):
        assert field in flat, f"the packaging text fields do not name {field}"
    assert "Its technical fields (versions, build configuration, dependency pins) stay out" in flat


def test_a_pre_existing_documentation_defect_is_only_reported_in_every_repo():
    assert (
        "**A documentation defect that predates the change is only reported, in every repo and"
        " whatever its rating,**" in _section("Stage 2")
    )
    assert "a commit of its own" not in _flat()
    assert "whether the range caused it or it predates the range" in " ".join(
        _docs_section().split()
    )


def test_every_cross_reference_names_an_existing_skill():
    refs = sorted(set(REFERENCE.findall(_raw())))
    assert len(refs) >= len(EXPECTED_ORDER), "fewer references than reviewers: the check is blind"
    missing = [ref for ref in refs if not (SKILLS_DIR / ref / "SKILL.md").is_file()]
    assert missing == [], f"{SKILL} points at skills that do not exist: {missing}"


def test_every_plugin_path_it_names_exists():
    paths = sorted(set(PLUGIN_PATH.findall(_raw())))
    concrete = [p for p in paths if "<" not in p]
    assert any(p.endswith("review_package.py") for p in concrete), "review_package.py not named"
    missing = [p for p in concrete if not (PLUGIN / p).exists()]
    assert missing == [], f"{SKILL} names plugin paths that do not exist: {missing}"


def test_the_severity_rubric_it_cites_is_a_heading_of_reviewer_prompts():
    assert '"Severity rubric" section' in _flat()
    prompts = (
        SKILLS_DIR
        / "process-agents-subagent-driven-development"
        / "references"
        / "reviewer-prompts.md"
    ).read_text(encoding="utf-8")
    assert re.search(r"^## Severity rubric$", prompts, re.MULTILINE)


def test_each_stage_has_one_fixer_and_no_reviewer_runs_twice():
    flat = _flat()
    assert flat.count("ONE fixer") == 2
    assert "No reviewer is dispatched a second time." in flat


def test_requesting_code_review_proposes_the_full_review_for_a_user_request():
    flat = _flat(REQUESTING)
    assert "## When the user asks for a review" in _raw(REQUESTING)
    assert "first propose `bitranox:coding-full-review` as the recommended reviewer" in flat
    assert "in one question, before running anything" in flat
    assert "and documentation" in flat
    assert "layering" in flat, "the proposal does not name the architecture reviewer"
    assert "A review you request yourself between your own steps" in flat
    assert "proposes nothing" in flat


@pytest.mark.parametrize(
    "prompt",
    [
        "review this branch",
        "can you review my changes",
        "do a code review of PR 12",
        "please review my pull request",
    ],
)
def test_a_user_review_request_surfaces_the_skill_from_the_shipped_map(prompt):
    triggers = json.loads((PLUGIN / "hooks" / "skill_triggers.json").read_text(encoding="utf-8"))
    assert SKILL in [name for name, _ in R.match(prompt, triggers)]
