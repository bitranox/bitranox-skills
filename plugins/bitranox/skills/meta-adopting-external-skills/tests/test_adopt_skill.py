"""Tests for adopt_skill.py (the adopting-external-skills mechanical helper).

Behaviour is exercised against synthetic trees in tmp_path. No real network or git is used:
the end-to-end tests run on local-path sources and monkeypatch subprocess to prove the helper
never issues a commit/push/PR/clone.

All content is ASCII.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import adopt_skill as AS

# --------------------------------------------------------------------------
# License fixtures
# --------------------------------------------------------------------------

MIT = ("MIT License\n\nCopyright (c) 2024 Test Author\n\n"
       "Permission is hereby granted, free of charge, to any person obtaining a copy "
       "of this software and associated documentation files...\n")
APACHE = ("Apache License\nVersion 2.0, January 2004\n\nCopyright 2024 Test Author\n"
          "Licensed under the Apache License, Version 2.0...\n")
ISC = ("ISC License\n\nCopyright (c) 2024 Test Author\n\n"
       "Permission to use, copy, modify, and/or distribute this software for any purpose...\n")
BSD3 = ("Copyright (c) 2024 Test Author\n\n"
        "Redistribution and use in source and binary forms, with or without modification...\n"
        "3. Neither the name of the copyright holder nor the names of its contributors...\n")
BSD2 = ("Copyright (c) 2024 Test Author\n\n"
        "Redistribution and use in source and binary forms, with or without modification...\n")
GPL = ("GNU GENERAL PUBLIC LICENSE\nVersion 3, 29 June 2007\n\nCopyright (c) 2024 Test Author\n")
AGPL = ("GNU AFFERO GENERAL PUBLIC LICENSE\nVersion 3\n")


# --------------------------------------------------------------------------
# classify_license_text
# --------------------------------------------------------------------------

@pytest.mark.parametrize("text,expected", [
    (MIT, "MIT"), (APACHE, "Apache-2.0"), (ISC, "ISC"),
    (BSD3, "BSD-3-Clause"), (BSD2, "BSD-2-Clause"),
    (GPL, "REJECT"), (AGPL, "REJECT"),
    ("", None), ("some random text", None),
])
def test_classify_license_text(text, expected):
    assert AS.classify_license_text(text) == expected


def test_gpl_with_mit_phrase_still_rejected():
    mixed = GPL + "\npermission is hereby granted, free of charge\n"
    assert AS.classify_license_text(mixed) == "REJECT"


@pytest.mark.parametrize("sid,expected", [
    ("MIT", "MIT"), ("Apache-2.0", "Apache-2.0"), ("ISC", "ISC"),
    ("BSD", "BSD-3-Clause"), ("GPL-3.0", "REJECT"), ("AGPL-3.0", "REJECT"),
    ("Unlicense", None), ("", None),
])
def test_classify_license_id(sid, expected):
    assert AS.classify_license_id(sid) == expected


# --------------------------------------------------------------------------
# find_license (searches the whole tree, beyond a skill subdir)
# --------------------------------------------------------------------------

def _tree(tmp_path, files):
    for rel, content in files.items():
        fp = tmp_path / rel
        fp.parent.mkdir(parents=True, exist_ok=True)
        fp.write_text(content, encoding="utf-8")
    return tmp_path


def test_find_license_accepts_mit_with_copyright(tmp_path):
    _tree(tmp_path, {"LICENSE": MIT})
    lic = AS.find_license(tmp_path)
    assert lic["status"] == "accept"
    assert lic["id"] == "MIT"
    assert lic["copyright"] == "Copyright (c) 2024 Test Author"


def test_find_license_rejects_gpl(tmp_path):
    _tree(tmp_path, {"LICENSE": GPL})
    assert AS.find_license(tmp_path)["status"] == "reject"


def test_find_license_absent_when_none(tmp_path):
    _tree(tmp_path, {"README.md": "no license here\n"})
    assert AS.find_license(tmp_path)["status"] == "absent"


def test_find_license_from_manifest_field(tmp_path):
    _tree(tmp_path, {"package.json": '{"name": "x", "license": "MIT"}\n'})
    lic = AS.find_license(tmp_path)
    assert lic["status"] == "accept" and lic["id"] == "MIT"


def test_find_license_searches_repo_root_not_just_subdir(tmp_path):
    # License at repo root; the skill lives in a subdir with no LICENSE of its own.
    _tree(tmp_path, {"LICENSE": MIT, "skills/foo/SKILL.md": "# Foo\n"})
    assert AS.find_license(tmp_path)["status"] == "accept"


def test_apache_captures_notice(tmp_path):
    _tree(tmp_path, {"LICENSE": APACHE, "NOTICE": "Product X\nCopyright 2024 Test Author\n"})
    lic = AS.find_license(tmp_path)
    assert lic["id"] == "Apache-2.0"
    assert "Product X" in lic["notice"]


# --------------------------------------------------------------------------
# name + cross-ref helpers
# --------------------------------------------------------------------------

@pytest.mark.parametrize("raw,expected", [
    ("Git Worktrees", "git-worktrees"), ("my_cool_skill", "my-cool-skill"),
    ("Already-Fine", "already-fine"), ("--weird__name--", "weird-name"),
])
def test_normalize_name(raw, expected):
    assert AS.normalize_name(raw) == expected


def test_derive_name_from_url_and_path():
    assert AS.derive_name("https://github.com/x/cool-skill.git", "") == "cool-skill"
    assert AS.derive_name("/some/dir/my-skill", "") == "my-skill"
    assert AS.derive_name("/some/dir/SKILL.md", "") == "SKILL"
    assert AS.derive_name("https://x/y", "pkg/inner") == "inner"


def test_rewrite_cross_refs():
    text = "See superpowers:oldname, superpowers:git-worktrees and obra:thing."
    out, n = AS.rewrite_cross_refs(text, "oldname", "newname")
    assert "bitranox:newname," in out
    assert "bitranox:git-worktrees" in out
    assert "bitranox:thing" in out
    assert n == 3


@pytest.mark.parametrize("text", [
    "Run `git commit` before you push.",
    "git is the tool this skill drives.",
    "Use `git-worktrees` for isolation.",
    "See superpowers:git-worktrees.",       # a different skill that merely starts with the name
    "Files live in .git/hooks/.",
])
def test_the_name_as_an_ordinary_word_is_left_alone(text):
    """An upstream skill called `git` must not rewrite the git TOOL wherever the word appears."""
    out, _n = AS.rewrite_cross_refs(text, "git", "devops-git")
    assert "devops-git" not in out, out


@pytest.mark.parametrize("text,expected", [
    ("See superpowers:git for more.", "See bitranox:devops-git for more."),
    ("Invoke bitranox:git first.", "Invoke bitranox:devops-git first."),
    ("Run skills/git/run.py.", "Run skills/devops-git/run.py."),
    ("Run skills\\git\\run.py.", "Run skills\\devops-git\\run.py."),
])
def test_the_name_as_the_skills_identity_is_rewritten(text, expected):
    """Control: a skill reference or a path under skills/ IS the skill's identity."""
    out, n = AS.rewrite_cross_refs(text, "git", "devops-git")
    assert (out, n) == (expected, 1)


def test_rewrite_identity_keeps_crlf_and_a_title_that_says_more():
    text = "---\r\nname: git\r\n---\r\n# git\r\n\r\nbody\r\n"
    out, n = AS.rewrite_identity(text, "git", "devops-git")
    assert (out, n) == ("---\r\nname: devops-git\r\n---\r\n# devops-git\r\n\r\nbody\r\n", 2)
    titled = "---\nname: git\n---\n# git for teams\n"
    out, n = AS.rewrite_identity(titled, "git", "devops-git")
    assert (out, n) == ("---\nname: devops-git\n---\n# git for teams\n", 1)


def test_an_upstream_skill_named_git_keeps_the_git_tool_end_to_end(tmp_path):
    repo, skills = _fake_repo(tmp_path)
    src = _tree(tmp_path / "up" / "git", {
        "SKILL.md": "---\nname: git\ndescription: Use when driving git\n---\n# git\n\n"
                    "Run `git commit -m x`, then see superpowers:git and skills/git/run.py.\n",
        "LICENSE": MIT,
    })
    r = subprocess.run([sys.executable, AS.__file__, str(src), "--name", "devops-git",
                        "--dest", str(skills)], capture_output=True)
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")
    text = (skills / "devops-git" / "SKILL.md").read_text(encoding="utf-8")
    assert "name: devops-git\n" in text and "\n# devops-git\n" in text
    assert "`git commit -m x`" in text and "Use when driving git" in text
    assert "bitranox:devops-git" in text and "skills/devops-git/run.py" in text
    assert b"left for review" in r.stdout      # the prose mentions are reported, not rewritten


def test_rewrite_cross_refs_noop_when_same_name():
    text = "no references to rewrite"
    out, n = AS.rewrite_cross_refs(text, "x", "x")
    assert out == text and n == 0


def test_is_url():
    assert AS.is_url("https://github.com/x/y")
    assert AS.is_url("git@github.com:x/y.git")
    assert not AS.is_url("/local/path")
    assert not AS.is_url("./rel/path")


# --------------------------------------------------------------------------
# scaffolding + attribution
# --------------------------------------------------------------------------

def test_ships_scripts_and_scaffold(tmp_path):
    skill = _tree(tmp_path, {"SKILL.md": "# S\n", "helper.py": "x = 1\n"})
    script = AS.ships_scripts(skill)
    assert script and script.name == "helper.py"
    stub = AS.scaffold_tests(skill, script)
    assert stub.exists()
    assert (skill / "tests" / "conftest.py").exists()
    assert "'helper.py'" in stub.read_text(encoding="utf-8")      # loaded by path


def test_scaffold_skipped_when_tests_present(tmp_path):
    skill = _tree(tmp_path, {"SKILL.md": "# S\n", "helper.py": "x = 1\n",
                             "tests/test_helper.py": "def test_x():\n    assert True\n"})
    assert AS.scaffold_tests(skill, skill / "helper.py") is None


def test_ships_scripts_ignores_tests_dir(tmp_path):
    skill = _tree(tmp_path, {"SKILL.md": "# S\n", "tests/test_x.py": "def test():\n    pass\n"})
    assert AS.ships_scripts(skill) is None


def test_add_credit_line_after_h1_idempotent(tmp_path):
    md = tmp_path / "SKILL.md"
    md.write_text("# Title\n\nbody text\n", encoding="utf-8")
    assert AS.add_credit_line(md, "upstream x (MIT)", "MIT") is True
    text = md.read_text(encoding="utf-8")
    assert "> Adapted from upstream x (MIT) (MIT)." in text
    lines = text.splitlines()
    assert lines[0] == "# Title"  # credit goes right after H1
    # second call does not duplicate
    assert AS.add_credit_line(md, "upstream x (MIT)", "MIT") is False
    assert text.count("> Adapted from") == 1


def test_append_notice_format_and_idempotent(tmp_path):
    notices = tmp_path / "THIRD_PARTY_NOTICES.md"
    notices.write_text("# Third-Party Notices\n", encoding="utf-8")
    assert AS.append_notice(notices, "foo", "Foo upstream", "https://x/foo", "MIT",
                            "Copyright (c) 2024 Test Author", MIT, "") is True
    text = notices.read_text(encoding="utf-8")
    assert "### foo" in text
    assert "Copyright (c) 2024 Test Author" in text
    assert "MIT License text:" in text
    # idempotent
    assert AS.append_notice(notices, "foo", "Foo upstream", "https://x/foo", "MIT",
                            "Copyright (c) 2024 Test Author", MIT, "") is False
    assert notices.read_text(encoding="utf-8").count("### foo") == 1


# --------------------------------------------------------------------------
# End-to-end + negative controls (no network, no commit/push/PR)
# --------------------------------------------------------------------------

def _fake_repo(tmp_path):
    repo = tmp_path / "repo"
    (repo / "plugins/bitranox/.claude-plugin").mkdir(parents=True)
    (repo / "plugins/bitranox/.claude-plugin/plugin.json").write_text(
        '{"name": "bitranox", "version": "1.0.0"}', encoding="utf-8")
    skills = repo / "plugins/bitranox/skills"
    skills.mkdir(parents=True)
    (repo / "plugins/bitranox/THIRD_PARTY_NOTICES.md").write_text(
        "# Third-Party Notices\n", encoding="utf-8")
    return repo, skills


def _fake_source(tmp_path, license_text=MIT, with_script=True):
    src = tmp_path / "upstream-skill"
    src.mkdir()
    (src / "SKILL.md").write_text("# Upstream Skill\n\nUse upstream-skill. See superpowers:x.\n",
                                  encoding="utf-8")
    (src / "LICENSE").write_text(license_text, encoding="utf-8")
    if with_script:
        (src / "run.py").write_text("VALUE = 1\n", encoding="utf-8")
    return src


@pytest.fixture
def record_subprocess(monkeypatch):
    calls = []

    def fake_run(cmd, *a, **k):
        calls.append(list(cmd))

        class R:
            returncode = 0
            stdout = "ok"
            stderr = ""
        return R()

    monkeypatch.setattr(AS.subprocess, "run", fake_run)
    return calls


def test_adopt_mit_happy_path(tmp_path, record_subprocess, capsys):
    repo, skills = _fake_repo(tmp_path)
    src = _fake_source(tmp_path)
    AS.main([str(src), "--dest", str(skills)])

    dest = skills / "upstream-skill"
    assert dest.is_dir()
    skill_md = (dest / "SKILL.md").read_text(encoding="utf-8")
    assert "> Adapted from upstream-skill (upstream) (MIT)." in skill_md
    assert "bitranox:x" in skill_md  # superpowers: rewritten
    assert (dest / "tests" / "conftest.py").exists()
    assert (dest / "tests" / "test_run.py").exists()
    notices = (repo / "plugins/bitranox/THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
    assert "### upstream-skill" in notices
    out = capsys.readouterr().out
    assert "LICENSE GATE: ACCEPTED (MIT" in out


def test_adopt_never_commits_or_pushes(tmp_path, record_subprocess):
    repo, skills = _fake_repo(tmp_path)
    src = _fake_source(tmp_path)
    AS.main([str(src), "--dest", str(skills)])
    flat = " ".join(" ".join(c) for c in record_subprocess)
    for forbidden in ("commit", "push", "pr", "clone", "uninstall"):
        assert forbidden not in flat, f"helper issued a forbidden subprocess: {forbidden}"


def test_adopt_gpl_blocks_and_scaffolds_nothing(tmp_path, record_subprocess, capsys):
    repo, skills = _fake_repo(tmp_path)
    src = _fake_source(tmp_path, license_text=GPL)
    assert AS.main([str(src), "--dest", str(skills)]) == 1       # the gate said no
    assert "REJECTED" in capsys.readouterr().err
    assert not (skills / "upstream-skill").exists()


def test_adopt_no_license_blocks_and_asks(tmp_path, record_subprocess, capsys):
    repo, skills = _fake_repo(tmp_path)
    src = _fake_source(tmp_path, license_text="no license here\n")
    # Remove the LICENSE file entirely so nothing is detected.
    (src / "LICENSE").unlink()
    assert AS.main([str(src), "--dest", str(skills)]) == 1
    msg = capsys.readouterr().err
    assert "NO LICENSE FOUND" in msg and "do NOT assume MIT" in msg
    assert not (skills / "upstream-skill").exists()


def test_adopt_local_path_does_no_clone(tmp_path, record_subprocess):
    repo, skills = _fake_repo(tmp_path)
    src = _fake_source(tmp_path)
    AS.main([str(src), "--dest", str(skills)])
    # The only subprocess that may run is the read-only gate; none is a clone.
    assert all("clone" not in " ".join(c) for c in record_subprocess)


# --------------------------------------------------------------------------
# Category-prefix validation (skill-taxonomy.json)
# --------------------------------------------------------------------------


def _write_taxonomy(repo):
    (repo / "plugins/bitranox/skill-taxonomy.json").write_text(
        json.dumps({"categories": {"coding": {"subs": ["python"]}}, "legacy": []}), encoding="utf-8")


def test_adopt_rejects_uncategorized_name(tmp_path, record_subprocess, capsys):
    repo, skills = _fake_repo(tmp_path)
    _write_taxonomy(repo)
    src = _fake_source(tmp_path)
    assert AS.main([str(src), "--name", "foobar", "--dest", str(skills)]) == 2
    assert "category prefix" in capsys.readouterr().err
    assert not (skills / "foobar").exists()


def test_adopt_accepts_categorized_name(tmp_path, record_subprocess):
    repo, skills = _fake_repo(tmp_path)
    _write_taxonomy(repo)
    src = _fake_source(tmp_path)
    AS.main([str(src), "--name", "coding-foobar", "--dest", str(skills)])
    assert (skills / "coding-foobar").is_dir()


def test_adopt_no_taxonomy_skips_validation(tmp_path, record_subprocess):
    repo, skills = _fake_repo(tmp_path)  # no skill-taxonomy.json
    src = _fake_source(tmp_path)
    AS.main([str(src), "--name", "foobar", "--dest", str(skills)])
    assert (skills / "foobar").is_dir()  # validation skipped, adoption proceeds


# --------------------------------------------------------------------------
# Static guard: the source carries no plugin-removal / settings operations
# --------------------------------------------------------------------------

def test_source_has_no_forbidden_operations():
    src = Path(AS.__file__).read_text(encoding="utf-8")
    for token in ("uninstall", "settings.json", "~/.claude", "pr create", "git push"):
        assert token not in src, f"adopt_skill.py must not reference {token!r}"


# --------------------------------------------------------------------------
# License gate: every declared id counts, not the first one found
# --------------------------------------------------------------------------

def test_a_gpl_manifest_beats_an_mit_spdx_header(tmp_path):
    _tree(tmp_path, {"package.json": '{"license": "GPL-3.0-only"}\n',
                     "vendor.js": "// SPDX-License-Identifier: MIT\n"})
    assert AS.find_license(tmp_path)["status"] == "reject"


def test_a_proprietary_license_file_is_not_overridden_by_an_mit_spdx_header(tmp_path):
    _tree(tmp_path, {"LICENSE": "Copyright 2024 X. All rights reserved. Proprietary.\n",
                     "x.py": "# SPDX-License-Identifier: MIT\n"})
    lic = AS.find_license(tmp_path)
    assert lic["status"] == "absent" and lic["id"] is None
    assert "LICENSE" in lic["where"]


@pytest.mark.parametrize("first, second", [("a.py", "z.py"), ("z.py", "a.py")])
def test_any_gpl_spdx_header_rejects_whatever_the_walk_order(tmp_path, first, second):
    _tree(tmp_path, {"LICENSE-placeholder.txt": "x\n",
                     first: "# SPDX-License-Identifier: MIT\n",
                     second: "# SPDX-License-Identifier: GPL-3.0-or-later\n"})
    assert AS.find_license(tmp_path)["status"] == "reject"


def test_an_mit_license_file_with_a_gpl_spdx_file_is_rejected(tmp_path):
    _tree(tmp_path, {"LICENSE": MIT, "lib/x.py": "# SPDX-License-Identifier: GPL-2.0-only\n"})
    assert AS.find_license(tmp_path)["status"] == "reject"


def test_an_unrecognised_declared_id_needs_a_human(tmp_path):
    _tree(tmp_path, {"LICENSE": MIT, "package.json": '{"license": "UNLICENSED"}\n'})
    lic = AS.find_license(tmp_path)
    assert lic["status"] == "absent" and "UNLICENSED" in lic["where"]


def test_spdx_and_manifest_alone_still_accept(tmp_path):
    _tree(tmp_path, {"package.json": '{"license": "MIT"}\n',
                     "x.py": "# SPDX-License-Identifier: MIT\n"})
    lic = AS.find_license(tmp_path)
    assert lic["status"] == "accept" and lic["id"] == "MIT"


def test_bsd4_advertising_clause_is_not_accepted_as_bsd3():
    bsd4 = BSD3 + "3. All advertising materials mentioning features or use of this software...\n"
    assert AS.classify_license_text(bsd4) is None


def test_bsd4_license_file_stops_the_gate(tmp_path):
    bsd4 = BSD3 + "3. All advertising materials mentioning features or use of this software...\n"
    _tree(tmp_path, {"LICENSE": bsd4})
    assert AS.find_license(tmp_path)["status"] == "absent"


# --------------------------------------------------------------------------
# Credit line placement: never inside front matter or a code fence
# --------------------------------------------------------------------------

def _credit(tmp_path, text):
    md = tmp_path / "SKILL.md"
    md.write_bytes(text.encode("utf-8"))
    AS.add_credit_line(md, "up (upstream)", "MIT")
    return md.read_bytes().decode("utf-8")


def test_no_h1_puts_the_credit_after_the_front_matter(tmp_path):
    out = _credit(tmp_path, "---\nname: s\ndescription: d\n---\n## Usage\nbody\n")
    assert out.startswith("---\nname: s\ndescription: d\n---\n")
    assert "---\n\n> Adapted from up (upstream) (MIT).\n" in out


def test_a_comment_inside_front_matter_is_not_the_h1(tmp_path):
    out = _credit(tmp_path, "---\n# upstream: foo\nname: s\n---\n# Title\nbody\n")
    assert out.startswith("---\n# upstream: foo\nname: s\n---\n# Title\n\n> Adapted from")


def test_a_hash_line_inside_a_code_fence_is_not_the_h1(tmp_path):
    out = _credit(tmp_path, "```bash\n# install\nmake\n```\n# Title\nbody\n")
    assert "```bash\n# install\nmake\n```\n# Title\n\n> Adapted from" in out


def test_no_front_matter_and_no_h1_prepends(tmp_path):
    out = _credit(tmp_path, "just text\n")
    assert out.startswith("> Adapted from up (upstream) (MIT).\n\njust text")


def test_crlf_skill_md_keeps_crlf(tmp_path):
    out = _credit(tmp_path, "# Title\r\n\r\nbody\r\n")
    assert out == "# Title\r\n\r\n> Adapted from up (upstream) (MIT).\r\n\r\nbody\r\n"


def test_notice_keeps_the_file_line_endings(tmp_path):
    notices = tmp_path / "THIRD_PARTY_NOTICES.md"
    notices.write_bytes(b"# Third-Party Notices\n")
    AS.append_notice(notices, "foo", "Foo", "", "MIT", "", MIT, "")
    assert b"\r\n" not in notices.read_bytes()


# --------------------------------------------------------------------------
# License gate: every manifest form, every license file, every expression
# --------------------------------------------------------------------------

GPL_TEXT_TOML = '"""GNU GENERAL PUBLIC LICENSE\nVersion 3, 29 June 2007\n"""'


@pytest.mark.parametrize("files", [
    {"pyproject.toml": '[project]\nlicense = {text = "GPL-3.0-only"}\n'},
    {"pyproject.toml": "[project]\nlicense = { text = %s }\n" % GPL_TEXT_TOML},
    {"pyproject.toml": '[project]\nlicense = {file = "COPYING.GPL"}\n', "COPYING.GPL": GPL},
    {"pyproject.toml": '[project]\nlicense = "MIT OR GPL-3.0-only"\n'},
    {"pyproject.toml": '[project]\nlicense = "Apache-2.0 AND LGPL-2.1-only"\n'},
    {"pyproject.toml": '[project]\nlicense = "(GPL-3.0-only)"\n'},
    {"pyproject.toml": '[project]\nlicense = "GPL-3.0-only WITH Classpath-exception-2.0"\n'},
    {"pyproject.toml": '[tool.poetry]\nlicense = "GPL-3.0-or-later"\n'},
    {"package.json": '{"license": {"type": "GPL-3.0", "url": "x"}}\n'},
    {"package.json": '{"licenses": [{"type": "MIT"}, {"type": "GPL-3.0"}]}\n'},
    {"x.py": "# SPDX-License-Identifier: MIT OR GPL-3.0-only\n"},
    {"x.js": "// SPDX-License-Identifier: (MIT OR GPL-2.0-only)\n"},
], ids=["toml-text-id", "toml-text-body", "toml-file", "pep639-or", "pep639-and", "pep639-paren",
        "pep639-with", "poetry", "npm-object", "npm-licenses", "spdx-or", "spdx-paren"])
def test_a_copyleft_id_in_any_declared_form_rejects_beside_an_mit_license(tmp_path, files):
    _tree(tmp_path, {"LICENSE": MIT, **files})
    lic = AS.find_license(tmp_path)
    assert lic["status"] == "reject", lic


@pytest.mark.parametrize("files", [
    {"COPYING": GPL},
    {"LICENSE-GPL": GPL},
    {"COPYING.LESSER": "GNU LESSER GENERAL PUBLIC LICENSE\nVersion 3\n"},
    {"LICENSES/GPL-3.0-only.txt": GPL},
    {"vendor/lib/LICENSE": GPL},
    {"sub/package.json": '{"license": "GPL-3.0"}\n'},
    {"tools/pyproject.toml": '[project]\nlicense = "GPL-3.0"\n'},
    {"skills/x/.claude-plugin/plugin.json": '{"license": "AGPL-3.0"}\n'},
], ids=["copying", "license-gpl", "copying-lesser", "reuse-dir", "subdir-license",
        "subdir-package-json", "subdir-pyproject", "nested-plugin-json"])
def test_every_license_file_and_manifest_counts_not_the_first(tmp_path, files):
    _tree(tmp_path, {"LICENSE": MIT, **files})
    assert AS.find_license(tmp_path)["status"] == "reject"


@pytest.mark.parametrize("files, where", [
    ({"pyproject.toml": '[project]\nlicense = {file = "missing.txt"}\n'}, "missing.txt"),
    ({"pyproject.toml": '[project]\nlicense = {file = "../outside.txt"}\n'}, "outside.txt"),
    ({"pyproject.toml": "[project]\nlicense = [1, 2]\n"}, "pyproject.toml"),
    ({"pyproject.toml": '[project\nlicense = "MIT"\n'}, "pyproject.toml"),
    ({"package.json": '{"license": "MIT",}\n'}, "package.json"),
    ({"package.json": '{"license": 7}\n'}, "package.json"),
    ({"pyproject.toml": '[project]\nlicense = {text = "Some custom terms"}\n'}, "pyproject.toml"),
    ({"x.py": "# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception\n"}, "x.py"),
    ({"COPYING": "custom terms, all rights reserved\n"}, "COPYING"),
], ids=["file-missing", "file-outside", "not-a-string", "toml-broken", "json-broken",
        "json-number", "text-unknown", "spdx-exception", "second-file-unknown"])
def test_a_declared_license_it_cannot_read_or_classify_stops_for_a_human(tmp_path, files, where):
    (tmp_path / "outside.txt").write_text(GPL, encoding="utf-8")
    tree = tmp_path / "tree"
    _tree(tree, {"LICENSE": MIT, **files})
    lic = AS.find_license(tree)
    assert lic["status"] == "absent", lic
    assert where in lic["where"]


@pytest.mark.parametrize("files, expected", [
    ({"LICENSE": MIT}, "MIT"),
    ({"pyproject.toml": '[project]\nlicense = "MIT"\n'}, "MIT"),
    ({"pyproject.toml": '[project]\nlicense = {text = "MIT"}\n'}, "MIT"),
    ({"pyproject.toml": '[project]\nlicense = {file = "LICENSE"}\n', "LICENSE": MIT}, "MIT"),
    ({"pyproject.toml": '[project]\nlicense = {text = """%s"""}\n' % MIT}, "MIT"),
    ({"pyproject.toml": '[project]\nlicense = "Apache-2.0 OR MIT"\n'}, "Apache-2.0 OR MIT"),
    ({"LICENSE": APACHE, "NOTICE": "n\n"}, "Apache-2.0"),
    ({"LICENSE.md": BSD3}, "BSD-3-Clause"),
    ({"LICENSE": BSD2, "COPYING": BSD2}, "BSD-2-Clause"),
    ({"package.json": '{"license": {"type": "ISC"}}\n'}, "ISC"),
    ({"x.c": "/* SPDX-License-Identifier: MIT */\n", "LICENSE": MIT}, "MIT"),
    ({"README.md": "<!-- SPDX-License-Identifier: MIT -->\n", "LICENSE": MIT}, "MIT"),
    ({"license.py": "def check(): pass\n", "LICENSE": MIT}, "MIT"),
    ({"license_check.sh": "echo\n", "LICENSE": MIT}, "MIT"),
], ids=["mit-file", "toml-id", "toml-text-id", "toml-file", "toml-text-body", "pep639-accepted",
        "apache", "bsd3-md", "two-same-files", "npm-object", "spdx-c-comment", "spdx-html-comment",
        "license-py-is-code", "license-sh-is-code"])
def test_plain_permissive_licenses_still_pass(tmp_path, files, expected):
    _tree(tmp_path, files)
    lic = AS.find_license(tmp_path)
    assert lic["status"] == "accept" and lic["id"] == expected, lic


# --------------------------------------------------------------------------
# A license the gate could not READ is "could not run" (exit 2), never the gate's "no" (exit 1):
# the source was not judged. It still writes nothing.
# --------------------------------------------------------------------------

def _dangling_link(at, target):
    """A dangling link is listed as a file and raises OSError on read. Creating one needs a
    privilege on Windows, so a test that needs it is skipped where it cannot be built."""
    try:
        os.symlink(target, at)
    except (OSError, NotImplementedError):
        pytest.skip("cannot create a symlink here")


def test_a_pyproject_license_table_is_read_and_adopted(tmp_path, record_subprocess):
    repo, skills = _fake_repo(tmp_path)
    src = _fake_source(tmp_path)
    (src / "pyproject.toml").write_text('[project]\nlicense = {text = "MIT"}\n',
                                        encoding="utf-8", newline="")
    assert AS.main([str(src), "--dest", str(skills)]) == 0


def test_an_unreadable_license_file_is_unreadable_not_absent(tmp_path):
    # Asked of the gate directly: a local-path source is copied before the gate runs, and that
    # copy already fails (exit 2) on a dangling link; a cloned tree reaches the gate with it.
    _tree(tmp_path, {"LICENSE": MIT})
    _dangling_link(tmp_path / "COPYING", tmp_path / "gone.txt")
    lic = AS.find_license(tmp_path)
    assert lic["status"] == "unreadable" and "COPYING" in lic["where"]
    with pytest.raises(AS.AdoptError, match="CANNOT READ"):   # main maps AdoptError to exit 2
        AS._gate(lic)


def test_a_copyleft_verdict_still_wins_over_an_unreadable_file(tmp_path):
    """A REJECT is a definite 'no' whatever else could not be read, so it stays exit 1."""
    _tree(tmp_path, {"LICENSE": GPL})
    _dangling_link(tmp_path / "COPYING", tmp_path / "gone.txt")
    assert AS.find_license(tmp_path)["status"] == "reject"


def test_an_unrecognised_license_still_wins_over_an_unread_one(tmp_path):
    """Something the gate READ and cannot vouch for is already its 'no' (1); a file it could not
    read beside it cannot turn that into an accept, so the verdict stays 'absent'."""
    _tree(tmp_path, {"LICENSE": "some random text\n"})
    _dangling_link(tmp_path / "COPYING", tmp_path / "gone.txt")
    assert AS.find_license(tmp_path)["status"] == "absent"


def test_two_different_permissive_license_files_are_both_credited(tmp_path):
    _tree(tmp_path, {"LICENSE-MIT": MIT, "LICENSE-APACHE": APACHE})
    lic = AS.find_license(tmp_path)
    assert lic["status"] == "accept" and lic["id"] == "Apache-2.0 AND MIT"
    assert "Permission is hereby granted" in lic["text"] and "Apache License" in lic["text"]


# --------------------------------------------------------------------------
# License scope: what ships (the skill's subtree) plus what governs it (the license files and
# manifests of each ancestor dir up to the source root) - never a sibling plugin's files
# --------------------------------------------------------------------------

PROPRIETARY = "Copyright (c) 2026 X. All rights reserved. Proprietary; no license is granted.\n"


def _monorepo(tmp_path, extra):
    """A source repo with an Apache root LICENSE and the skill under plugins/a."""
    return _tree(tmp_path / "mono", {"LICENSE": APACHE, "plugins/a/SKILL.md": "# A\n\nbody\n",
                                     "plugins/a/LICENSE": APACHE, **extra})


def _adopt_subdir(tmp_path, src, subdir="plugins/a"):
    repo, skills = _fake_repo(tmp_path)
    rc = AS.main([str(src), "--subdir", subdir, "--name", "coding-scoped", "--dest", str(skills)])
    return rc, skills / "coding-scoped"


@pytest.mark.parametrize("extra", [
    {"plugins/b/LICENSE": PROPRIETARY},
    {"plugins/b/LICENSE": GPL},
    {"plugins/b/x.py": "# SPDX-License-Identifier: GPL-3.0-only\n"},
    {"plugins/b/package.json": '{"license": "MIT",}\n'},
    {"plugins/b/pyproject.toml": '[project]\nlicense = "LicenseRef-Custom"\n'},
    {"docs/LICENSE": GPL},
    {"plugins/b/deep/COPYING": GPL},
], ids=["sibling-proprietary", "sibling-gpl", "sibling-spdx-gpl", "sibling-broken-json",
        "sibling-unknown-id", "root-other-subtree", "sibling-deep"])
def test_a_sibling_plugin_does_not_decide_the_verdict(tmp_path, record_subprocess, capsys, extra):
    rc, dest = _adopt_subdir(tmp_path, _monorepo(tmp_path, extra))
    out = capsys.readouterr()
    assert rc == 0, out.err
    assert "LICENSE GATE: ACCEPTED (Apache-2.0" in out.out
    assert (dest / "SKILL.md").is_file()


@pytest.mark.parametrize("extra, status", [
    ({"plugins/a/vendor/LICENSE": GPL}, "reject"),
    ({"plugins/a/x.py": "# SPDX-License-Identifier: GPL-3.0-only\n"}, "reject"),
    ({"plugins/COPYING": GPL}, "reject"),
    ({"COPYING": GPL}, "reject"),
    ({"LICENSES/GPL-3.0-only.txt": GPL}, "reject"),
    ({"plugins/package.json": '{"license": "GPL-3.0"}\n'}, "reject"),
    ({"pyproject.toml": '[project]\nlicense = {text = "GPL-3.0-only"}\n'}, "reject"),
    ({"plugins/package.json": '{"license": "MIT",}\n'}, "absent"),
    ({"plugins/a/package.json": '{"license": "MIT",}\n'}, "absent"),
    ({"plugins/a/sub/pyproject.toml": "[project\n"}, "absent"),
    ({"plugins/NOTES.md": "# SPDX-License-Identifier: GPL-3.0-only\n"}, "accept"),
], ids=["own-subtree-license", "own-subtree-spdx", "ancestor-copying", "root-copying",
        "root-reuse-dir", "ancestor-manifest", "root-pyproject-table", "ancestor-broken-json",
        "own-broken-json", "own-nested-broken-toml", "ancestor-prose-not-a-license-file"])
def test_the_skill_subtree_and_its_ancestors_still_decide(tmp_path, extra, status):
    tree = _monorepo(tmp_path, extra)
    assert AS.find_license(tree, tree / "plugins" / "a")["status"] == status


def test_the_whole_tree_is_the_scope_when_the_skill_sits_at_the_root(tmp_path):
    tree = _tree(tmp_path / "t", {"LICENSE": MIT, "SKILL.md": "# S\n", "deep/er/COPYING": GPL})
    assert AS.find_license(tree, tree)["status"] == "reject"
    assert AS.find_license(tree)["status"] == "reject"


def test_a_dotdot_spelling_of_the_skill_dir_climbs_the_real_chain(tmp_path):
    tree = _monorepo(tmp_path, {"plugins/b/LICENSE": GPL})
    lic = AS.find_license(tree, tree / "plugins" / "b" / ".." / "a")
    assert lic["status"] == "accept" and lic["id"] == "Apache-2.0"


def test_a_skill_dir_outside_the_source_stops_the_gate(tmp_path):
    tree = _monorepo(tmp_path, {})
    elsewhere = _tree(tmp_path / "elsewhere", {"SKILL.md": "# E\n", "LICENSE": MIT})
    lic = AS.find_license(tree, elsewhere)
    assert lic["status"] == "absent" and "outside the source" in lic["where"]


def test_a_notice_in_the_skill_or_an_ancestor_is_captured(tmp_path):
    tree = _monorepo(tmp_path, {"plugins/a/NOTICE": "Skill A notice\n",
                                "plugins/b/NOTICE": "Sibling notice\n"})
    lic = AS.find_license(tree, tree / "plugins" / "a")
    assert "Skill A notice" in lic["notice"] and "Sibling notice" not in lic["notice"]


# --------------------------------------------------------------------------
# Symlinks: copytree(symlinks=False) ships a link's TARGET, so the gate must have read it
# --------------------------------------------------------------------------

def _symlink(link, target, is_dir=False):
    try:
        os.symlink(target, link, target_is_directory=is_dir)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"cannot create a symlink here: {exc}")


def test_a_symlinked_dir_in_the_skill_stops_the_gate(tmp_path):
    tree = _monorepo(tmp_path, {"plugins/a/real/tool.md": "x\n"})
    _symlink(tree / "plugins" / "a" / "linked", tree / "plugins" / "a" / "real", is_dir=True)
    lic = AS.find_license(tree, tree / "plugins" / "a")
    assert lic["status"] == "absent" and "symlink" in lic["where"]


def test_a_symlinked_file_pointing_out_of_the_skill_stops_the_gate(tmp_path):
    tree = _monorepo(tmp_path, {"plugins/b/secret.md": "sibling content\n"})
    _symlink(tree / "plugins" / "a" / "borrowed.md", tree / "plugins" / "b" / "secret.md")
    lic = AS.find_license(tree, tree / "plugins" / "a")
    assert lic["status"] == "absent" and "symlink" in lic["where"]


def test_a_symlinked_file_inside_the_skill_is_fine(tmp_path):
    tree = _monorepo(tmp_path, {"plugins/a/real.md": "x\n"})
    _symlink(tree / "plugins" / "a" / "alias.md", tree / "plugins" / "a" / "real.md")
    lic = AS.find_license(tree, tree / "plugins" / "a")
    assert lic["status"] == "accept" and lic["id"] == "Apache-2.0"


@pytest.mark.skipif(os.name == "nt", reason="git symlinks need core.symlinks and privilege")
def test_a_cloned_skill_with_a_symlinked_dir_is_not_adopted(tmp_path, capsys):
    # A clone keeps the link; copytree would then copy whatever it points at - here a GPL
    # tree outside the repo that no scan ever read - into the marketplace.
    if not AS.shutil.which("git"):
        pytest.skip("git not installed")
    outside = _tree(tmp_path / "outside", {"COPYING": GPL,
                                           "lib.py": "# SPDX-License-Identifier: GPL-3.0-only\n"})
    work = _root_skill(tmp_path / "w", "linkskill")
    _symlink(work / "ext", outside, is_dir=True)
    env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t",
               GIT_COMMITTER_EMAIL="t@t", GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
    for cmd in (["git", "init", "-q"], ["git", "add", "-A"], ["git", "commit", "-q", "-m", "x"]):
        subprocess.run(cmd, cwd=str(work), check=True, env=env, capture_output=True)
    repo, skills = _fake_repo(tmp_path)
    rc = AS.main([work.as_uri(), "--name", "coding-linked", "--dest", str(skills)])
    err = capsys.readouterr().err
    assert rc == 1, err
    assert "symlink" in err
    assert not (skills / "coding-linked").exists()


# --------------------------------------------------------------------------
# A UTF-8 BOM before the front matter
# --------------------------------------------------------------------------

BOM = "\ufeff"


@pytest.mark.parametrize("eol", ["\n", "\r\n"], ids=["lf", "crlf"])
def test_a_bom_before_the_front_matter_keeps_the_credit_below_it(tmp_path, eol):
    text = BOM + eol.join(["---", "name: up", "description: d", "---", "## Usage", "body", ""])
    out = _credit(tmp_path, text)
    assert out.startswith(eol.join(["---", "name: up", "description: d", "---", ""]))
    assert eol.join(["---", "", "> Adapted from up (upstream) (MIT).", ""]) in out
    assert BOM not in out


@pytest.mark.parametrize("eol", ["\n", "\r\n"], ids=["lf", "crlf"])
def test_a_bom_skill_md_gets_its_name_rewritten_end_to_end(tmp_path, record_subprocess, eol):
    repo, skills = _fake_repo(tmp_path)
    src = tmp_path / "bomskill"
    src.mkdir()
    (src / "SKILL.md").write_bytes((BOM + eol.join(
        ["---", "name: upbom", "description: d", "---", "## Usage", "Run bitranox:upbom.", ""])
    ).encode("utf-8"))
    (src / "LICENSE").write_text(MIT, encoding="utf-8")
    assert AS.main([str(src), "--name", "coding-newbom", "--dest", str(skills)]) == 0
    out = (skills / "coding-newbom" / "SKILL.md").read_bytes().decode("utf-8")
    assert out.startswith(eol.join(["---", "name: coding-newbom", "description: d", "---", ""]))
    assert "bitranox:coding-newbom" in out and "name: upbom" not in out
    assert BOM not in out
    assert out.count("> Adapted from") == 1


def test_a_bom_skill_md_that_already_carries_a_credit_still_loses_the_bom(tmp_path,
                                                                           record_subprocess):
    # add_credit_line writes nothing here (a credit is present), so the BOM must go on the
    # rewrite pass or it stays in front of the front matter.
    repo, skills = _fake_repo(tmp_path)
    src = tmp_path / "bomcredit"
    src.mkdir()
    (src / "SKILL.md").write_bytes((BOM + "---\nname: upc\n---\n# T\n\n> Adapted from x (MIT).\n")
                                   .encode("utf-8"))
    (src / "LICENSE").write_text(MIT, encoding="utf-8")
    assert AS.main([str(src), "--name", "coding-bomcredit", "--dest", str(skills)]) == 0
    out = (skills / "coding-bomcredit" / "SKILL.md").read_bytes().decode("utf-8")
    assert out.startswith("---\nname: coding-bomcredit\n---\n")


def test_rewrite_identity_sees_front_matter_behind_a_bom():
    out, n = AS.rewrite_identity(BOM + "---\nname: up\n---\n# up\n", "up", "coding-x")
    assert n == 2 and "name: coding-x" in out and "# coding-x" in out


def test_frontmatter_name_reads_through_a_bom(tmp_path):
    md = tmp_path / "SKILL.md"
    md.write_bytes((BOM + "---\r\nname: up\r\n---\r\n").encode("utf-8"))
    assert AS.frontmatter_name(md) == "up"


# --------------------------------------------------------------------------
# Test scaffold must collect for a scripts/ subdir or a hyphenated name
# --------------------------------------------------------------------------

@pytest.mark.parametrize("rel", ["tool.py", "scripts/tool.py", "scripts/do-thing.py"])
def test_the_scaffolded_stub_collects_and_passes(tmp_path, rel):
    skill = _tree(tmp_path / "skill", {"SKILL.md": "# S\n", rel: "VALUE = 1\n"})
    stub = AS.scaffold_tests(skill, AS.ships_scripts(skill))
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
                        str(stub.parent)], capture_output=True, text=True, cwd=str(tmp_path))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "1 passed" in r.stdout


# --------------------------------------------------------------------------
# End to end: a SKILL.md at the source root, .git, marker, taxonomy, report
# --------------------------------------------------------------------------

def _root_skill(tmp_path, name="up2"):
    """A skill whose SKILL.md sits at the source ROOT, next to a src/ dir it references."""
    src = tmp_path / name
    (src / "src").mkdir(parents=True)
    (src / "src" / "main.py").write_text("X = 1\n", encoding="utf-8")
    (src / "SKILL.md").write_text(
        "---\nname: %s\ndescription: Use when running %s.\n---\n# %s\n\n"
        "Run %s. Layout: src/ holds the code; see src/main.py.\n" % (name, name, name, name),
        encoding="utf-8")
    (src / "LICENSE").write_text(MIT, encoding="utf-8")
    return src


def test_a_root_level_skill_md_renames_the_skill_and_leaves_src_alone(tmp_path, record_subprocess):
    repo, skills = _fake_repo(tmp_path)
    src = _root_skill(tmp_path)
    assert AS.main([str(src), "--name", "coding-newname", "--dest", str(skills)]) == 0
    text = (skills / "coding-newname" / "SKILL.md").read_text(encoding="utf-8")
    assert "name: coding-newname" in text and "name: up2" not in text
    assert "Run up2." in text        # prose: reported for review, never rewritten
    assert "src/ holds the code; see src/main.py" in text


def test_a_source_git_dir_is_not_copied(tmp_path, record_subprocess):
    repo, skills = _fake_repo(tmp_path)
    src = _root_skill(tmp_path)
    (src / ".git").mkdir()
    (src / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    (src / "__pycache__").mkdir()
    AS.main([str(src), "--name", "coding-newname", "--dest", str(skills)])
    dest = skills / "coding-newname"
    assert not (dest / ".git").exists() and not (dest / "__pycache__").exists()
    assert (dest / "SKILL.md").is_file()


def test_no_marketplace_marker_stops_before_copying_anything(tmp_path, capsys):
    skills = tmp_path / "nomarker" / "skills"
    skills.mkdir(parents=True)
    src = _fake_source(tmp_path)
    assert AS.main([str(src), "--name", "coding-nm", "--dest", str(skills)]) == 2
    assert "not inside a marketplace checkout" in capsys.readouterr().err
    assert not (skills / "coding-nm").exists()


def test_a_malformed_taxonomy_stops_instead_of_skipping_the_rule(tmp_path, record_subprocess,
                                                                 capsys):
    repo, skills = _fake_repo(tmp_path)
    (repo / "plugins/bitranox/skill-taxonomy.json").write_text(
        '{"categories": {"coding": {}},}', encoding="utf-8")
    src = _fake_source(tmp_path)
    assert AS.main([str(src), "--name", "foobar", "--dest", str(skills)]) == 2
    assert "skill-taxonomy.json" in capsys.readouterr().err
    assert not (skills / "foobar").exists()


def test_follow_up_touches_the_domains_list_only_for_a_new_category(tmp_path, record_subprocess,
                                                                   capsys):
    repo, skills = _fake_repo(tmp_path)
    AS.main([str(_fake_source(tmp_path)), "--name", "coding-foo", "--dest", str(skills)])
    out = capsys.readouterr().out
    assert "Add `coding-foo` to the domains list" not in out
    assert "only if" in out and "`coding`" in out


def test_report_says_skipped_when_this_sources_credit_line_was_already_there(
        tmp_path, record_subprocess, capsys):
    repo, skills = _fake_repo(tmp_path)
    src = _fake_source(tmp_path)
    (src / "SKILL.md").write_text(
        "# Up\n\n> Adapted from upstream-skill (upstream) (MIT).\n\nbody\n", encoding="utf-8")
    AS.main([str(src), "--name", "coding-up", "--dest", str(skills)])
    out = capsys.readouterr().out
    assert "credit line SKIPPED (already present)" in out
    assert (skills / "coding-up" / "SKILL.md").read_text(encoding="utf-8").count(
        "> Adapted from ") == 1


def test_a_credit_line_for_a_different_upstream_does_not_stand_in_for_this_one(
        tmp_path, record_subprocess, capsys):
    # the source is itself adapted from obra/superpowers; what we adopt from is upstream-skill,
    # and that is the source the credit must name
    repo, skills = _fake_repo(tmp_path)
    src = _fake_source(tmp_path)
    (src / "SKILL.md").write_text("# Up\n\n> Adapted from obra/superpowers (MIT).\n\nbody\n",
                                  encoding="utf-8")
    AS.main([str(src), "--name", "coding-up", "--dest", str(skills)])
    out = capsys.readouterr().out
    assert "credit line written" in out
    text = (skills / "coding-up" / "SKILL.md").read_text(encoding="utf-8")
    assert "> Adapted from upstream-skill (upstream) (MIT)." in text
    assert "> Adapted from obra/superpowers (MIT)." in text


def test_report_says_skipped_when_the_notice_entry_already_existed(tmp_path, record_subprocess,
                                                                  capsys):
    repo, skills = _fake_repo(tmp_path)
    notices = repo / "plugins/bitranox/THIRD_PARTY_NOTICES.md"
    notices.write_text("# Third-Party Notices\n\n---\n\n### coding-up\n\n"
                       "- Source: upstream-skill (upstream)\n- License: MIT\n", encoding="utf-8")
    AS.main([str(_fake_source(tmp_path)), "--name", "coding-up", "--dest", str(skills)])
    assert "notice entry SKIPPED (already present)" in capsys.readouterr().out


def test_the_only_subprocess_is_the_read_only_gate(tmp_path, record_subprocess):
    repo, skills = _fake_repo(tmp_path)
    gate = repo / "plugins" / "bitranox" / "hooks" / "repo-gate.py"
    gate.parent.mkdir(parents=True)
    gate.write_text("print('gate')\n", encoding="utf-8")
    AS.main([str(_fake_source(tmp_path)), "--dest", str(skills)])
    assert record_subprocess == [[sys.executable, str(gate), "--ci"]]


def test_the_license_gate_stop_exits_one_and_an_error_exits_two(tmp_path, capsys):
    repo, skills = _fake_repo(tmp_path)
    src = _fake_source(tmp_path)
    (src / "LICENSE").unlink()
    assert AS.main([str(src), "--dest", str(skills)]) == 1
    assert "NO LICENSE FOUND" in capsys.readouterr().err
    assert AS.main([str(tmp_path / "missing"), "--dest", str(skills)]) == 2
    assert "does not exist" in capsys.readouterr().err


# --------------------------------------------------------------------------
# Fetch: URL clone, clone failure, missing git, --subdir, several skills
# --------------------------------------------------------------------------

def _bare_repo(tmp_path):
    """A local bare git repo holding one skill at its root, reachable as a file:// URL."""
    if not AS.shutil.which("git"):
        pytest.skip("git not installed")
    work = _root_skill(tmp_path / "w", "coolskill")
    env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t",
               GIT_COMMITTER_EMAIL="t@t", GIT_CONFIG_GLOBAL=os.devnull,
               GIT_CONFIG_NOSYSTEM="1")
    for cmd in (["git", "init", "-q"], ["git", "add", "-A"], ["git", "commit", "-q", "-m", "x"]):
        subprocess.run(cmd, cwd=str(work), check=True, env=env, capture_output=True)
    bare = tmp_path / "coolskill.git"
    subprocess.run(["git", "clone", "-q", "--bare", str(work), str(bare)], check=True, env=env,
                   capture_output=True)
    return bare.as_uri()


def test_a_file_url_is_cloned_and_its_git_dir_is_not_copied(tmp_path):
    url = _bare_repo(tmp_path)
    repo, skills = _fake_repo(tmp_path)
    assert AS.main([url, "--name", "coding-cool", "--dest", str(skills)]) == 0
    dest = skills / "coding-cool"
    assert (dest / "SKILL.md").is_file() and not (dest / ".git").exists()
    assert "name: coding-cool" in (dest / "SKILL.md").read_text(encoding="utf-8")


def test_a_failing_clone_exits_two_with_the_git_error(tmp_path, capsys):
    if not AS.shutil.which("git"):
        pytest.skip("git not installed")
    repo, skills = _fake_repo(tmp_path)
    url = (tmp_path / "nope.git").as_uri()
    assert AS.main([url, "--dest", str(skills)]) == 2
    assert "git clone failed" in capsys.readouterr().err


def test_a_url_without_git_on_path_exits_two(tmp_path, monkeypatch, capsys):
    repo, skills = _fake_repo(tmp_path)
    empty = tmp_path / "emptybin"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))
    assert AS.main(["https://example.invalid/x.git", "--dest", str(skills)]) == 2
    assert "git not found" in capsys.readouterr().err


def test_subdir_picks_one_skill_end_to_end(tmp_path, record_subprocess):
    repo, skills = _fake_repo(tmp_path)
    src = tmp_path / "multi"
    for name in ("alpha", "beta"):
        _tree(src / "skills" / name, {"SKILL.md": "---\nname: %s\n---\n# %s\n" % (name, name)})
    (src / "LICENSE").write_text(MIT, encoding="utf-8")
    assert AS.main([str(src), "--subdir", "skills/beta", "--name", "coding-beta",
                    "--dest", str(skills)]) == 0
    assert "name: coding-beta" in (skills / "coding-beta" / "SKILL.md").read_text(encoding="utf-8")


def test_several_skills_without_subdir_exits_two_and_lists_them(tmp_path, capsys):
    repo, skills = _fake_repo(tmp_path)
    src = tmp_path / "multi"
    for name in ("alpha", "beta"):
        _tree(src / "skills" / name, {"SKILL.md": "# %s\n" % name})
    (src / "LICENSE").write_text(MIT, encoding="utf-8")
    assert AS.main([str(src), "--dest", str(skills)]) == 2
    err = capsys.readouterr().err
    assert "multiple skills found" in err and "alpha" in err and "beta" in err


def test_a_pasted_skill_md_has_no_license_so_the_gate_stops(tmp_path, capsys):
    repo, skills = _fake_repo(tmp_path)
    pasted = _tree(tmp_path / "paste", {"SKILL.md": "# Pasted\n"}) / "SKILL.md"
    assert AS.main([str(pasted), "--name", "coding-pasted", "--dest", str(skills)]) == 1
    assert "NO LICENSE FOUND" in capsys.readouterr().err


def test_a_source_without_any_skill_md_exits_two(tmp_path, capsys):
    repo, skills = _fake_repo(tmp_path)
    src = _tree(tmp_path / "empty", {"LICENSE": MIT})
    assert AS.main([str(src), "--dest", str(skills)]) == 2
    assert "no SKILL.md found" in capsys.readouterr().err


def test_upstream_name_falls_back_to_the_source_not_the_temp_dir(tmp_path):
    root = _tree(tmp_path / "up3", {"SKILL.md": "# Up3\n\nRun up3.\n", "LICENSE": MIT})
    args = AS.parse_args([str(root)])
    tree, skill = AS.fetch(args.source, args.subdir, tmp_path / "work")
    assert skill.name == "src"                                  # the temp copy's own name
    assert AS.upstream_name(args, tree, skill) == "up3"
    nested = _tree(tmp_path / "multi" / "skills" / "beta", {"SKILL.md": "# b\n"}).parent.parent
    args = AS.parse_args([str(nested), "--subdir", "skills/beta"])
    tree, skill = AS.fetch(args.source, args.subdir, tmp_path / "work2")
    assert AS.upstream_name(args, tree, skill) == "beta"


def test_cp1252_stdout_does_not_crash_the_report(tmp_path):
    repo, skills = _fake_repo(tmp_path / "日本")        # the report prints this path
    src = _fake_source(tmp_path)
    (src / "SKILL.md").write_text("# Up\n\n日本語 body\n", encoding="utf-8")
    (src / "LICENSE").write_text(MIT.replace("Test Author", "日本 Author"),
                                 encoding="utf-8")
    env = dict(os.environ, PYTHONIOENCODING="cp1252")
    env.pop("PYTHONUTF8", None)
    r = subprocess.run([sys.executable, AS.__file__, str(src), "--name", "coding-up",
                        "--dest", str(skills)], capture_output=True, env=env)
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")
    assert b"LICENSE GATE: ACCEPTED" in r.stdout


# --------------------------------------------------------------------------
# A failed adoption leaves nothing behind; --subdir stays in the source; BOMs; SEE LICENSE IN
# --------------------------------------------------------------------------

def test_a_failure_after_the_copy_leaves_nothing_that_blocks_a_retry(tmp_path, record_subprocess,
                                                                     capsys):
    repo, skills = _fake_repo(tmp_path)
    notices = repo / "plugins/bitranox/THIRD_PARTY_NOTICES.md"
    before = notices.read_bytes()
    src = _fake_source(tmp_path)
    # a FILE named tests beside a shipped script: the test scaffold is the last step and it
    # fails there, after the copy, the credit line and the notice entry were all written
    (src / "tests").write_text("not a dir\n", encoding="utf-8")
    assert AS.main([str(src), "--name", "coding-up", "--dest", str(skills)]) == 2
    capsys.readouterr()
    assert not (skills / "coding-up").exists()
    assert notices.read_bytes() == before
    (src / "tests").unlink()
    assert AS.main([str(src), "--name", "coding-up", "--dest", str(skills)]) == 0
    assert "destination already exists" not in capsys.readouterr().err


def test_a_destination_that_already_existed_is_never_removed(tmp_path, record_subprocess):
    repo, skills = _fake_repo(tmp_path)
    (skills / "coding-up").mkdir()
    (skills / "coding-up" / "SKILL.md").write_text("# mine\n", encoding="utf-8")
    assert AS.main([str(_fake_source(tmp_path)), "--name", "coding-up",
                    "--dest", str(skills)]) == 2
    assert (skills / "coding-up" / "SKILL.md").read_text(encoding="utf-8") == "# mine\n"


@pytest.mark.parametrize("subdir", ["..", "../..", "skills/../..", "ABS"])
def test_a_subdir_pointing_outside_the_source_is_refused_up_front(tmp_path, record_subprocess,
                                                                  capsys, subdir):
    repo, skills = _fake_repo(tmp_path)
    src = _fake_source(tmp_path)
    if subdir == "ABS":
        subdir = str(_tree(tmp_path / "elsewhere", {"SKILL.md": "# E\n", "LICENSE": MIT}))
    rc = AS.main([str(src), "--subdir", subdir, "--name", "coding-up", "--dest", str(skills)])
    assert rc == 2
    # the refusal itself, not "multiple skills found; use --subdir", which a walk of whatever
    # directory the subdir escaped to can also print
    assert "--subdir points outside the source" in capsys.readouterr().err
    assert not (skills / "coding-up").exists()


def test_a_subdir_with_dotdot_that_stays_inside_still_works(tmp_path, record_subprocess):
    repo, skills = _fake_repo(tmp_path)
    src = _tree(tmp_path / "multi", {"LICENSE": MIT, "skills/a/SKILL.md": "# A\n\nbody\n",
                                     "skills/b/SKILL.md": "# B\n\nbody\n"})
    assert AS.main([str(src), "--subdir", "skills/b/../a", "--name", "coding-a",
                    "--dest", str(skills)]) == 0
    assert (skills / "coding-a" / "SKILL.md").read_text(encoding="utf-8").startswith("# A")


def test_a_bom_is_dropped_from_every_adopted_text_file(tmp_path, record_subprocess):
    repo, skills = _fake_repo(tmp_path)
    src = _fake_source(tmp_path)
    bom = b"\xef\xbb\xbf"
    (src / "run.py").write_bytes(bom + b"VALUE = 1\n")
    (src / "notes.md").write_bytes(bom + b"# Notes\r\n\r\nplain\r\n")
    (src / "go.sh").write_bytes(bom + b"#!/bin/sh\necho hi\n")
    (src / "blob.bin").write_bytes(bom + b"\xff\xfe binary")
    assert AS.main([str(src), "--name", "coding-up", "--dest", str(skills)]) == 0
    dest = skills / "coding-up"
    assert (dest / "run.py").read_bytes() == b"VALUE = 1\n"
    assert (dest / "notes.md").read_bytes() == b"# Notes\r\n\r\nplain\r\n"   # line ends kept
    assert (dest / "go.sh").read_bytes() == b"#!/bin/sh\necho hi\n"
    assert (dest / "blob.bin").read_bytes() == bom + b"\xff\xfe binary"   # not text: untouched


@pytest.mark.parametrize("named, text, status, lic_id", [
    ("LICENSE.txt", MIT, "accept", "MIT"),
    ("TERMS", MIT, "accept", "MIT"),
    ("TERMS", GPL, "reject", None),
    ("TERMS", "Proprietary. All rights reserved.\n", "absent", None),
    ("MISSING", None, "absent", None),
    ("../../outside.txt", None, "absent", None),
], ids=["license-file", "other-name-mit", "other-name-gpl", "unrecognised", "missing",
        "outside-the-source"])
def test_npm_see_license_in_reads_the_named_file(tmp_path, named, text, status, lic_id):
    files = {"skill/SKILL.md": "# S\n",
             "skill/package.json": json.dumps({"license": f"SEE LICENSE IN {named}"})}
    if text is not None:
        files[f"skill/{named}"] = text
    tree = _tree(tmp_path / "src", files)
    (tmp_path / "outside.txt").write_text(MIT, encoding="utf-8")
    lic = AS.find_license(tree, tree / "skill")
    assert (lic["status"], lic["id"]) == (status, lic_id), lic["where"]


# ---- a notice entry under the same heading is ours only when it credits the same source ----
def test_a_notice_entry_crediting_another_source_is_never_taken_for_ours(tmp_path, record_subprocess,
                                                                          capsys):
    """Skipping on the name alone left the new skill credited to whatever an older entry of that
    name says: another upstream, another licence. The adoption refuses and undoes itself."""
    repo, skills = _fake_repo(tmp_path)
    notices = repo / "plugins/bitranox/THIRD_PARTY_NOTICES.md"
    before = ("# Third-Party Notices\n\n---\n\n### coding-up\n\n"
              "- Source: someone-else/other-skill (upstream)\n- License: Apache-2.0\n")
    notices.write_text(before, encoding="utf-8")
    rc = AS.main([str(_fake_source(tmp_path)), "--name", "coding-up", "--dest", str(skills)])
    err = capsys.readouterr().err
    assert rc == 2
    assert "someone-else/other-skill (upstream)" in err and "upstream-skill (upstream)" in err
    assert notices.read_text(encoding="utf-8") == before
    assert not (skills / "coding-up").exists()


def test_a_deeper_heading_with_the_name_is_not_a_notice_entry(tmp_path):
    """Only a `### <name>` line opens an entry; a `#### <name>` inside another entry does not."""
    notices = tmp_path / "THIRD_PARTY_NOTICES.md"
    notices.write_text("# Third-Party Notices\n\n---\n\n### other\n\n#### foo\n", encoding="utf-8")
    assert AS.append_notice(notices, "foo", "Foo upstream", "", "MIT", "", MIT, "") is True
    assert "\n### foo\n" in notices.read_text(encoding="utf-8")


def test_the_same_source_with_a_url_is_still_the_same_entry(tmp_path):
    notices = tmp_path / "THIRD_PARTY_NOTICES.md"
    notices.write_text("# Third-Party Notices\n", encoding="utf-8")
    args = (notices, "foo", "Foo upstream", "https://x/foo", "MIT", "", MIT, "")
    assert AS.append_notice(*args) is True
    assert AS.append_notice(*args) is False


# ---- a SKILL.md that is not UTF-8 is refused before anything is copied ----
def test_a_non_utf8_skill_md_is_refused_up_front_naming_the_file(tmp_path, record_subprocess,
                                                                  capsys):
    repo, skills = _fake_repo(tmp_path)
    src = _fake_source(tmp_path)
    (src / "SKILL.md").write_bytes("# Upstream Skill\n\nCafé au lait.\n".encode("latin-1"))
    notices = repo / "plugins/bitranox/THIRD_PARTY_NOTICES.md"
    before = notices.read_bytes()
    rc = AS.main([str(src), "--name", "coding-up", "--dest", str(skills)])
    err = capsys.readouterr().err
    assert rc == 2
    assert "SKILL.md" in err and "not UTF-8" in err and "byte 21" in err
    assert not (skills / "coding-up").exists()
    assert notices.read_bytes() == before


def _rglob_oracle_tree(root: Path) -> None:
    """Files and directories whose NAMES match, at several depths, a dotted dir, a directory
    named like a file pattern, a file named like a directory, and (where the OS lets us) a
    symlinked dir."""
    (root / "a" / "tests" / "deep").mkdir(parents=True)
    for rel in ("top.py", "a/x.py", "a/note.md", "a/tests/deep/y.py", ".hidden/h.py", "tests"):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text("", encoding="utf-8")
    (root / "pkg.py").mkdir()
    outside = root.parent / (root.name + "-outside")
    outside.mkdir()
    (outside / "o.py").write_text("", encoding="utf-8")
    try:
        (root / "link").symlink_to(outside, target_is_directory=True)
    except OSError:
        pass  # Windows without the symlink privilege: the rest of the tree still compares


@pytest.mark.parametrize("pattern", ["*.py", "*", "tests", "*.md"])
def test_the_junction_free_rglob_yields_exactly_what_rglob_yields(tmp_path: Path, pattern: str):
    """The walk replaced Path.rglob only to stop entering Windows junctions; on a tree with none,
    it must return the same set of paths rglob does - directories and files alike."""
    root = tmp_path / "tree"
    root.mkdir()
    _rglob_oracle_tree(root)
    assert sorted(AS._rglob_no_junction(root, pattern)) == sorted(root.rglob(pattern))


def _license_glob_tree(root: Path) -> None:
    """License files at several depths, a dotted dir, a dotted file, a symlinked dir and a symlinked
    file (the links only where the OS lets us create them)."""
    for rel in ("LICENSE", "LICENSES/MIT.txt", "LICENSES/sub/BSD.txt", ".hid/LICENSE.md",
                "a/b/LICENSE-X", "a/x.txt", "a/b/c/y.txt", "LICENSES/.dot"):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text("", encoding="utf-8")
    outside = root.parent / (root.name + "-outside")
    outside.mkdir()
    (outside / "LICENSE").write_text("", encoding="utf-8")
    try:
        (root / "a" / "link").symlink_to(outside, target_is_directory=True)
        (root / "flink").symlink_to(root / "LICENSE")
    except OSError:
        pass  # Windows without the symlink privilege: the rest of the tree still compares


@pytest.mark.parametrize("pattern", [
    "LICENSES/**", "**/LICENSE*", "**", "**/", "a/**/*.txt", "LICENSE*", "**/*.txt",
    "LICENSES/**/*.txt", ".hid/**", "a/**/", "a/**", "nosuch/**", "**/b/**", "**/link", "**/flink",
    "a/**/b", "**/*"])
def test_the_junction_free_glob_matches_exactly_what_path_glob_matches(tmp_path: Path, pattern: str):
    """A license-files pattern with ** was globbed with Path.glob, which enters a Windows junction;
    on a tree with none, the walk that replaced it must return the same paths, the directory a
    trailing ** starts from, hidden names and symlinks included."""
    root = tmp_path / "tree"
    root.mkdir()
    _license_glob_tree(root)
    assert sorted(AS._glob_no_junction(root, pattern)) == sorted(root.glob(pattern))
