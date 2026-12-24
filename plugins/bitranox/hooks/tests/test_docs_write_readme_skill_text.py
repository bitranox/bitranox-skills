"""Text checks for docs-write-readme.

The skill is the one home of the README rules (why first, short, uv only with a cooldown and uv's
own Python, badges repaired and never removed, the whole documentation checked afterwards). The
checks fail when the front matter stops parsing, a must-hold rule is dropped or moves out of the
part a compaction keeps, an install command loses one of its options, or pip returns to a command.
"""

import re
from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")

SKILL_DIR = Path(__file__).resolve().parents[2] / "skills" / "docs-write-readme"
SKILL = SKILL_DIR / "SKILL.md"
INSTALL_PAGE = SKILL_DIR / "references" / "install-page.md"
BADGES = SKILL_DIR / "references" / "badges.md"
AI_PAGES = SKILL_DIR / "references" / "ai-pages.md"
PAGES = (SKILL, INSTALL_PAGE, BADGES, AI_PAGES)
KEPT_AFTER_COMPACTION = 20_000 - 200  # characters of the body, less the "Base directory" line
MUST_HOLD = (
    "**Why comes first.** Directly under the badges, before any install line",
    "**The Python package is installed with uv only**, with a cooldown and uv's own Python in the"
    " highest version `pyproject.toml` declares",
    "after installing or updating uv",
    "No pip, no pipx, no Poetry, also where the old page had them.",
    "every binary, compiled or packed program a release carries is described",
    "Repair a broken badge; never remove it",
    "Look at what a badge shows, not at its HTTP status",
    "The command-line page covers every command, option, default, environment variable and exit code",
    "The API page covers every public name",
    "everything the program has is documented, and everything documented exists",
    "That includes the shipped skill",
    "**`ai-stance.md` is never edited**, not even to repair a link the checker calls `broken`",
    "**`ai-transparency.md` is updated in every README job** and describes this project, with the review by hand and the end-to-end tests",
    "Never leave out an AI page the repo has",
)
README_HEADINGS = (
    "## What you can use it for",
    "## What it does",
    "## Quick start",
    "## Documentation",
    "## License",
)
INSTALL_OPTIONS = (
    "--managed-python",
    "--python PYVER",
    '--exclude-newer "7 days"',
    '--exclude-newer-package "NAME=false"',
)


def _flat(text):
    return " ".join(text.split())


def _read(path):
    return path.read_text(encoding="utf-8")


def _body():
    lines = _read(SKILL).split("\n")
    return "\n".join(lines[lines.index("---", 1) + 1 :])


def _install_commands():
    starts = ("uv tool install -", "uvx --managed-python")
    return [line for page in PAGES for line in _read(page).split("\n") if line.startswith(starts)]


def test_no_page_fixes_a_python_version_in_a_command():
    fixed = [line for page in PAGES for line in _read(page).split("\n") if re.search(r"--python \d", line)]
    assert fixed == []


def test_front_matter_parses_to_name_and_description():
    lines = _read(SKILL).split("\n")
    meta = yaml.safe_load("\n".join(lines[1 : lines.index("---", 1)]))
    assert sorted(meta) == ["description", "name"]
    assert meta["name"] == "docs-write-readme"
    assert meta["description"].startswith("Use when")
    assert len(meta["description"]) <= 1024


@pytest.mark.parametrize("rule", MUST_HOLD)
def test_skill_states_each_rule_where_a_compaction_keeps_it(rule):
    assert _flat(rule) in _flat(_body()[:KEPT_AFTER_COMPACTION])


def test_readme_template_keeps_its_sections_in_order():
    lines = _read(SKILL).split("\n")
    positions = [lines.index(heading) for heading in README_HEADINGS]
    assert positions == sorted(positions)


def test_readme_template_links_both_ai_pages():
    lines = _read(SKILL).split("\n")
    documentation = lines[lines.index("## Documentation") : lines.index("## License")]
    assert [line for line in documentation if line.endswith("/ai-stance.md)")] != []
    assert [line for line in documentation if line.endswith("/ai-transparency.md)")] != []


@pytest.mark.parametrize(
    "statement",
    (
        "Do not change a word, a link or the formatting",
        "all code is always reviewed by hand",
        "When a repository has no end-to-end tests, leave that statement out of the page",
        "### Check every statement, in both directions",
        "**Complete:** then go the other way",
        "Do not point out that the commits have no AI co-author line",
    ),
)
def test_ai_page_reference_states_what_each_statement_rests_on(statement):
    assert statement in _flat(_read(AI_PAGES))


def test_every_install_command_carries_every_option():
    commands = _install_commands()
    assert len(commands) == 3
    for command in commands:
        assert [option for option in INSTALL_OPTIONS if option not in command] == []


def test_no_command_installs_with_pip_or_pipx():
    installer = re.compile(r"^\s*(?:uv |python3? -m |sudo )?(?:pip|pipx) install", re.MULTILINE)
    assert installer.search("uv pip install NAME") is not None
    assert [page.name for page in PAGES if installer.search(_read(page))] == []


def test_uv_is_installed_or_updated_before_the_program():
    text = _read(INSTALL_PAGE)
    assert text.index("astral.sh/uv/install.sh") < text.index("uv self update")
    assert text.index("uv self update") < text.index("uv tool install --managed-python")


def test_codecov_form_names_the_branch_in_badge_and_link():
    text = _read(BADGES)
    assert "codecov.io/gh/OWNER/REPO/branch/BRANCH/graph/badge.svg" in text
    assert "app.codecov.io/gh/OWNER/REPO/tree/BRANCH" in text


@pytest.mark.parametrize("page", ("references/install-page.md", "references/badges.md", "references/ai-pages.md"))
def test_skill_routes_to_each_reference_page(page):
    assert page in _read(SKILL)
    assert (SKILL_DIR / page).is_file()
