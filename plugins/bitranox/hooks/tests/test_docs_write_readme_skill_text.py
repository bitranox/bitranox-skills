"""Text checks for docs-write-readme.

The skill is the one home of the README rules (why first, short, uv only with a cooldown and uv's
own Python, badges repaired and never removed, the whole documentation checked afterwards). The
checks fail when the front matter stops parsing, a must-hold rule is dropped or moves out of the
part a compaction keeps, an install command loses one of its options, or pip returns to a command.
"""

import re
import subprocess
import sys
from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")

SKILL_DIR = Path(__file__).resolve().parents[2] / "skills" / "docs-write-readme"
SKILL = SKILL_DIR / "SKILL.md"
INSTALL_PAGE = SKILL_DIR / "references" / "install-page.md"
BADGES = SKILL_DIR / "references" / "badges.md"
AI_PAGES = SKILL_DIR / "references" / "ai-pages.md"
LICENCES = SKILL_DIR / "references" / "licences.md"
EXPLORE = SKILL_DIR / "references" / "explore-the-code.md"
CATALOGUE = SKILL_DIR / "references" / "skill-catalogue.md"
REVIEW = SKILL_DIR / "references" / "review.md"
PAGES = (SKILL, INSTALL_PAGE, BADGES, AI_PAGES, LICENCES, EXPLORE, CATALOGUE, REVIEW)
KEPT_AFTER_COMPACTION = 20_000 - 200  # characters of the body, less the "Base directory" line
MUST_HOLD = (
    "**A README job is for the user's own repos.** In a repo that is not ours, or a pull request to one, its README stays as it is",
    "**When you review a change** (reviewer 10 of `bitranox:coding-full-review`), references/review.md replaces the steps below: you report, and edit nothing. A review recommends a README job; the user starts it.",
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
    "**Nothing we ship lacks its licence.** The License section names our own licence and every third-party part",
    "each part's licence text travels with it",
    "also check the licences of the modules the program uses",
    "Copyleft (MPL and LGPL only in a part we ship), a limit on use, or no licence: the user decides",
    "a release they approved does not wait for it",
    "Two things are only reported: `ai-stance.md` (rule 8), and the licence fields and build settings of `pyproject.toml`",
    '**"Explore the code" and the DeepWiki badge are for a public repo only.**',
    "Name a service only when you saw its page showing this repo's content in a browser",
    "Keep a DeepWiki badge that is already there while its wiki is missing",
    '**A shipped Claude Code skill can be found.** The README gets the "Claude Code skill" section when it lacks it',
    "every README job of a public repo looks it up in the public catalogue",
    'Fork, push or post nothing there before the user said yes to the shown text, also after "register it"',
    "A skill is shipped when it is in `skills/*/SKILL.md`. One in `.claude/skills/` serves the repo's own developers",
    "**A repo that ships a skill has the topic `claude-code`**, and with a `.claude-plugin/plugin.json` also `claude-code-plugin`",
    "Read the topics in every README job; `null` means none. GitHub takes 20 at most",
)
EXPLORE_RULES = (
    "**\"Explore the code\" is a paragraph of its own below the README's documentation list, for a public repo only.**",
    "Name only a service whose page you saw showing this repo's content",
    "with none, or without a browser, leave the whole paragraph out",
    "Add no picture and no badge of GitDiagram",
    "**The DeepWiki badge goes into the badge row** under the same condition as the DeepWiki link",
    "Never do it from a script or CI, because a captcha guards the form",
    "the user named for this (none named: ask; never take the account's)",
    "Until you see the wiki, add neither badge nor link, keep a badge that is already there",
)
REVIEW_RULES = (
    "Where SKILL.md or another page of this skill says write, fix, set, add or ask, you write a finding or an open question instead",
    "no edit in the checkout",
    "no `gh repo edit`, no `gh workflow run`, no fork, pull request, comment or DeepWiki form",
    "OWNER/REPO is the repo the change goes INTO",
    "Always name it, because without a name `gh` can answer for the repo a fork came from",
    "do not ask it about a GitHub repo of the same name",
    "A fork under the user's own account is not ours, and neither is a pull request to another project",
    'write "not ours, because <command> failed"',
    "The scope is the first line of your report",
    "appear nowhere in your report, not as a predating defect",
    "Not ours: the README is not edited; what the change makes false in it is for the user to raise",
    "The range caused it when the page was right at the base",
    "a silent page that leads its reader into the new refusal misleads like a wrong one",
    "A shipped part whose licence text is missing from the built package is a finding",
    "Neither holds back a release",
    "Its age does not lower the rating either: a page silent since before the change is rated by the same question, and marked as predating.",
    "**The README's form is no finding but part of the notice** (section 4): one short line for each rule it breaks, however minor.",
    "In this order: the scope with its answers; the documentation notice; the findings;",
    "**The documentation notice** is for the user's own repos, public and private.",
    "It ends with the recommendation of a job with `docs-write-readme`, which the user starts.",
    '"README and documentation checked, no rework needed." In a repo that is not ours leave it out.',
    "**For the user** is a section of your report, not a finding",
    "leave `uv self update` out",
)
LICENCE_RULES = (
    "**Missing notices do not hold back a release** the user has approved",
    "The licence text with its copyright line lies beside the part and is in the BUILT wheel and sdist",
    '**"Unmodified" needs proof:** the checksum of our file equals the checksum of the upstream file',
    "When we ship nothing of others, the first sentence is the whole section",
    "**The notices travel with that download:**",
    "No licence means no permission to pass the part on",
    "**An MPL or LGPL module that only uv installs needs no question:**",
    "**MPL or LGPL in a part we ship:** in the repo, wheel or sdist, or inside a program file",
    "**GPL, AGPL and any other copyleft licence, except MPL and LGPL** (others are EPL, EUPL and CC BY-SA): whether we ship the part or only uv installs it",
    "**An open question does not hold back a release,** also when the part has no licence",
    "This permits no release: each one needs the user's own go",
    "do not remove, replace or relicense anything",
    "record counts:** follow it and do not ask again",
    "A decision that does not mention that program does not cover it",
    "Never change them without the user's yes: they are the published licence statement",
    "It is not legal advice",
    "**Name every part, also when a fact about it is missing:**",
)
CATALOGUE_RULES = (
    "**Listed means a row of its own:** the link in the row's FIRST cell leads to this repo",
    "is open, for a new row or a correction:** open no second one",
    '**Its row is right:** do nothing; the report says "listed"',
    "Never add a second row, and leave the count as it is",
    "tell the user the reason given there",
    "propose a row, also when nobody asked for one",
    "A repair that is not merged yet comes first: propose the row after the merge",
    "`isPrivate` from section 1 has to be `false`",
    "**Several repos in one pull request are refused.**",
    "tell the user about the risk when you ask",
    "Add no footer or remark about the tool that wrote the row, the commit or the text",
    "**Show the user the row, its place, the title and the text, and ask.",
    "Fork, push and open only after the yes",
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


def test_readme_template_marks_the_outside_pages_as_made_by_ai():
    lines = _read(SKILL).split("\n")
    documentation = lines[lines.index("## Documentation") : lines.index("## License")]
    paragraph = _flat("\n".join(documentation[documentation.index("") + 1 :]).split("Explore the code:")[1])
    assert "(https://gitdiagram.com/OWNER/REPO)" in paragraph
    assert "(https://deepwiki.com/OWNER/REPO)" in paragraph
    assert paragraph.endswith("Both are made by AI of third parties and may contain errors.")


def test_readme_template_has_the_deepwiki_badge_with_a_picture_that_loads_on_github():
    lines = _read(SKILL).split("\n")
    badge = "[![Ask DeepWiki](https://img.shields.io/badge/Ask-DeepWiki-blue.svg)](https://deepwiki.com/OWNER/REPO)"
    assert lines.index("# <name>") < lines.index(badge) < lines.index(README_HEADINGS[0])
    assert "deepwiki.com/badge.svg" not in _read(SKILL)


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


@pytest.mark.parametrize("rule", EXPLORE_RULES)
def test_explore_page_states_when_paragraph_and_badge_go_in(rule):
    assert _flat(rule) in _flat(_read(EXPLORE))


@pytest.mark.parametrize("rule", LICENCE_RULES)
def test_licence_page_states_each_rule(rule):
    assert _flat(rule) in _flat(_read(LICENCES))


@pytest.mark.parametrize("rule", CATALOGUE_RULES)
def test_catalogue_page_states_each_rule(rule):
    assert _flat(rule) in _flat(_read(CATALOGUE))


@pytest.mark.parametrize("rule", REVIEW_RULES)
def test_review_page_states_each_rule(rule):
    assert rule in _flat(_read(REVIEW))


def test_review_page_tries_the_install_line_only_with_directories_of_its_own():
    snippet = _read(REVIEW).split("T=$(mktemp -d)", 1)[1].split("```", 1)[0]
    for name in ("HOME", "UV_CACHE_DIR", "UV_TOOL_DIR", "UV_TOOL_BIN_DIR", "UV_PYTHON_INSTALL_DIR"):
        assert re.search(rf'\b{name}="\$T', snippet), f"{name} still points at the user's own"


def test_the_checker_lines_that_may_stay_are_on_the_badge_page():
    assert 'references/badges.md, "Finish the check"' in _flat(_read(SKILL))
    page = _flat(_read(BADGES).split("## Finish the check", 1)[1].split("\n## ", 1)[0])
    assert "For `unchecked`, act on the reason:" in page
    assert "You may finish on exit 1 when only these lines remain" in page


def test_body_fits_into_what_a_compaction_keeps():
    assert len(_body()) <= KEPT_AFTER_COMPACTION


def test_licence_listing_needs_no_new_python_and_refuses_an_empty_list():
    code = _read(LICENCES).split("python -c '\n")[1].split("\n'\n")[0]
    # Python before 3.12 cannot reuse the outer quote inside an f-string, and ast.parse does not refuse it.
    assert re.findall(r'f"[^"]*\{[^}"]*"[^}"]*"[^}]*\}', code) == []
    empty = subprocess.run([sys.executable, "-c", code], input="", capture_output=True, encoding="utf-8", check=False)
    assert empty.returncode == 1
    assert "nothing listed" in empty.stderr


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


@pytest.mark.parametrize("page", [f"references/{page.name}" for page in PAGES if page != SKILL])
def test_skill_routes_to_each_reference_page(page):
    assert page in _read(SKILL)
    assert (SKILL_DIR / page).is_file()
