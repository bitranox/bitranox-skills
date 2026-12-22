"""commit_suite.select: which tests a commit of the marketplace runs."""

import ast
from collections.abc import Callable
from pathlib import Path

import commit_suite as CS
import pytest

HOOKS = "plugins/bitranox/hooks"
SKILLS = "plugins/bitranox/skills"

CONFTEST = '_HOOK_MODULES = {"block-x": "block_x"}\n'
FILES = {
    f"{HOOKS}/base.py": "X = 1\n",
    f"{HOOKS}/middle.py": "import base\n",
    f"{HOOKS}/block-x.py": "from middle import base\n",
    f"{HOOKS}/lister.py": 'NAMES = ("base.py", "lonely.py")\n',
    f"{HOOKS}/lonely.py": "",
    f"{HOOKS}/dispatch.json": "{}",
    f"{HOOKS}/tests/conftest.py": CONFTEST,
    f"{HOOKS}/tests/test_base.py": "import base\n",
    f"{HOOKS}/tests/test_block_x.py": "import block_x\n",
    f"{HOOKS}/tests/test_lister.py": "import lister\n",
    f"{HOOKS}/tests/test_block_x_by_path.py": 'SCRIPT = "hooks/block-x.py"\n',
    f"{HOOKS}/tests/test_lonely.py": 'from importlib import import_module\nM = import_module("lonely")\n',
    f"{HOOKS}/tests/test_lister_data.py": 'import lister\nF = "dispatch.json"\n',
    f"{HOOKS}/tests/test_tree.py": '"""Reads the tree; mentions base.py only here."""\nS = "coding-demo"\n',
    f"{SKILLS}/coding-demo/SKILL.md": "text\n",
    f"{SKILLS}/coding-demo/scripts/_shared.py": "",
    f"{SKILLS}/coding-demo/scripts/tool.py": "import _shared\n",
    f"{SKILLS}/coding-demo/scripts/other.py": "",
    f"{SKILLS}/coding-demo/scripts/tests/conftest.py": "",
    f"{SKILLS}/coding-demo/scripts/tests/test_tool.py": "",
    f"{SKILLS}/coding-demo/scripts/tests/test_other.py": "import other\n",
}
ALWAYS = {"test_tree.py"}


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    for rel, text in FILES.items():
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return tmp_path


def _picked(root: Path, *changed: str, before: Callable[[str], str | None] = lambda rel: None) -> set[str]:
    selection = CS.select(root, changed, before)
    assert selection.whole_because == ""
    return {path.name for path in selection.paths}


def _whole(root: Path, *changed: str, before: Callable[[str], str | None] = lambda rel: None) -> str:
    selection = CS.select(root, changed, before)
    assert root / HOOKS / "tests" in selection.paths
    assert selection.whole_because
    return selection.whole_because


def test_a_changed_module_selects_every_test_that_reaches_it_by_import(repo):
    """Through middle.py and the alias of block-x.py as well as directly."""
    assert _picked(repo, f"{HOOKS}/base.py") == {"test_base.py", "test_block_x.py", "test_block_x_by_path.py"} | ALWAYS


def test_a_test_helper_using_an_alias_leads_to_the_tests_using_the_helper(repo):
    tests = repo / HOOKS / "tests"
    (tests / "conftest.py").write_text('_HOOK_MODULES = {"block-x": "bx"}\n', encoding="utf-8")
    (tests / "fakes.py").write_text("import bx\n", encoding="utf-8")
    (tests / "test_lister.py").write_text("import fakes\nimport lister\n", encoding="utf-8")
    assert "test_lister.py" in _picked(repo, f"{HOOKS}/block-x.py")


def test_a_changed_module_selects_no_test_of_what_it_imports(repo):
    assert _picked(repo, f"{HOOKS}/block-x.py") == {"test_block_x.py", "test_block_x_by_path.py"} | ALWAYS


def test_a_file_name_in_a_module_string_is_no_edge(repo):
    """lister.py lists base.py; its tests do not run for a change to base.py."""
    assert "test_lister.py" not in _picked(repo, f"{HOOKS}/base.py")


def test_a_bare_module_name_in_a_test_string_is_a_reference(repo):
    assert _picked(repo, f"{HOOKS}/lonely.py") == {"test_lonely.py"} | ALWAYS


def test_a_changed_test_selects_itself_and_a_deleted_one_nothing(repo):
    (repo / HOOKS / "tests" / "test_lister.py").unlink()
    changed = (f"{HOOKS}/tests/test_base.py", f"{HOOKS}/tests/test_lister.py")
    assert _picked(repo, *changed) == {"test_base.py"} | ALWAYS


def test_a_deleted_module_still_selects_the_tests_that_import_it(repo):
    (repo / HOOKS / "base.py").unlink()
    assert _picked(repo, f"{HOOKS}/base.py") >= {"test_base.py", "test_block_x.py"}


def test_a_changed_data_file_selects_the_tests_that_name_it(repo):
    assert _picked(repo, f"{HOOKS}/dispatch.json") == {"test_lister_data.py"} | ALWAYS


def test_a_file_outside_the_plugin_runs_only_what_names_it(repo):
    assert _picked(repo, "OPEN-WORK.md") == ALWAYS


def test_a_file_name_is_matched_as_a_whole(repo):
    (repo / HOOKS / "tests" / "test_lister_data.py").write_text(
        'import lister\nF = "my-dispatch.json"\n', encoding="utf-8")
    assert "dispatch.json" in _whole(repo, f"{HOOKS}/dispatch.json")


def test_a_hook_file_no_test_names_selects_the_whole_suite(repo):
    (repo / HOOKS / "new.py").write_text("", encoding="utf-8")
    assert "new" in _whole(repo, f"{HOOKS}/new.py")
    assert "thing.cmd" in _whole(repo, f"{HOOKS}/thing.cmd")


def test_a_typescript_file_is_left_to_the_plugin_test_at_push(repo):
    assert _picked(repo, f"{HOOKS}/register.ts") == ALWAYS


@pytest.mark.parametrize("name", ["base.py", "tests/test_base.py"])
def test_a_file_that_does_not_parse_selects_the_whole_suite(repo, name):
    (repo / HOOKS / name).write_text("def (\n", encoding="utf-8")
    assert "SyntaxError" in _whole(repo, f"{HOOKS}/base.py")


def test_a_new_conftest_alias_selects_only_the_tests_of_that_module(repo):
    before = "_HOOK_MODULES = {}\n"
    assert _picked(repo, f"{HOOKS}/tests/conftest.py", before=lambda rel: before) == (
        {"test_block_x.py", "test_block_x_by_path.py"} | ALWAYS)


@pytest.mark.parametrize("before", [None, CONFTEST + "import os\n", "def (\n"])
def test_any_other_conftest_edit_selects_the_whole_suite(repo, before):
    assert "conftest.py" in _whole(repo, f"{HOOKS}/tests/conftest.py", before=lambda rel: before)


def test_a_skill_text_selects_the_hook_tests_naming_the_skill(repo):
    (repo / HOOKS / "tests" / "test_lister_data.py").write_text('import lister\nS = "coding-demo"\n', encoding="utf-8")
    assert _picked(repo, f"{SKILLS}/coding-demo/SKILL.md") == {"test_lister_data.py"} | ALWAYS


def test_a_skill_script_selects_its_own_tests(repo):
    scripts = f"{SKILLS}/coding-demo/scripts"
    assert _picked(repo, f"{scripts}/_shared.py") == {"test_tool.py"} | ALWAYS
    assert _picked(repo, f"{scripts}/other.py") == {"test_other.py"} | ALWAYS


def test_a_skill_conftest_selects_its_directory(repo):
    tests = f"{SKILLS}/coding-demo/scripts/tests"
    assert repo / tests in CS.select(repo, [f"{tests}/conftest.py"], lambda rel: None).paths


def test_a_whole_run_keeps_the_skill_tests(repo):
    changed = (f"{HOOKS}/tests/conftest.py", f"{SKILLS}/coding-demo/scripts/other.py")
    selection = CS.select(repo, changed, lambda rel: None)
    assert selection.whole_because
    assert {path.name for path in selection.paths} == {"tests", "test_other.py"}


def test_every_selected_path_exists_in_this_checkout():
    """The real tree parses, and a change to a leaf hook stays well below the whole suite."""
    root = Path(CS.__file__).resolve().parents[3]
    leaf = f"{HOOKS}/block-env-dump.py"
    assert ast.parse((root / leaf).read_text(encoding="utf-8"))
    selection = CS.select(root, [leaf], lambda rel: None)
    assert selection.whole_because == ""
    names = {path.name for path in selection.paths}
    assert "test_block_env_dump.py" in names
    assert len(names) < len(list((root / HOOKS / "tests").glob("test_*.py"))) // 2


def test_a_test_named_after_no_module_always_runs(repo):
    """A tree-wide guard names modules in its allow list, and is about none of them."""
    guard = repo / HOOKS / "tests" / "test_no_bare_thing.py"
    guard.write_text('import base\nALLOWED = {"lister.py"}\n', encoding="utf-8")
    assert guard.name in _picked(repo, f"{HOOKS}/lonely.py")
    assert "test_lister.py" not in _picked(repo, f"{HOOKS}/lonely.py")


def test_the_tree_wide_guards_of_this_checkout_always_run():
    root = Path(CS.__file__).resolve().parents[3]
    picked = {path.name for path in CS.select(root, [], lambda rel: None).paths}
    assert CS._ALSO_GUARDS <= picked
    assert {"test_no_bare_isabs.py", "test_no_bare_git_walkup.py", "test_session_path_confinement.py",
            "test_quadratic_regex_starts.py", "test_memory_writes_switch.py"} <= picked


def test_the_root_conftest_selects_the_whole_suite(repo):
    assert "conftest.py" in _whole(repo, "conftest.py")


def test_tests_beside_the_scripts_directory_are_a_skills_own(repo):
    skill = repo / SKILLS / "coding-beside"
    for rel, text in {"scripts/gate.py": "", "scripts/other.py": "",
                      "tests/test_gate.py": "import gate\n", "tests/test_other.py": "import other\n"}.items():
        (skill / rel).parent.mkdir(parents=True, exist_ok=True)
        (skill / rel).write_text(text, encoding="utf-8")
    picked = _picked(repo, f"{SKILLS}/coding-beside/scripts/gate.py")
    assert "test_gate.py" in picked and "test_other.py" not in picked


def test_the_skills_directory_itself_as_a_changed_path_does_not_crash(repo):
    CS.select(repo, [SKILLS], lambda rel: None)
