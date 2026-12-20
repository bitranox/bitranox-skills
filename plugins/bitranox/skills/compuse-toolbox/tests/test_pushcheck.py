"""Tests for pushcheck.py - would this push publish something private?

The tool exists because the check was twice run AFTER the push instead of before, and came
back clean both times, which is luck rather than method. Publishing is the irreversible
direction: a value pushed to a public repo stays in public history even after the file is
fixed, because scrubbing it needs a force-push.

Two properties matter more than the pattern list and are what most of these tests pin:

- Visibility is resolved from the REMOTE, never from the directory name. Measured 2026-09-01:
  the folder `public/KI/RESEARCH` holds a PRIVATE repo. A name-based guess is wrong in both
  directions - it also calls a public repo private and waves the scan through.
- Every non-answer fails CLOSED. Unknown visibility, an unreadable range and an EMPTY range are
  all refusals, not passes. A gate that reports "nothing found" after examining nothing is the
  failure this whole file guards against.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import pushcheck as PC
import redaction_scan as RS

TOOL = Path(__file__).resolve().parents[1] / "scripts" / "pushcheck.py"


# ---- remote parsing: the visibility question starts here ----------------------------------

@pytest.mark.parametrize("url, expected", [
    ("git@github.com:bitranox/skills.git", ("github.com", "bitranox", "skills")),
    ("https://github.com/bitranox/skills.git", ("github.com", "bitranox", "skills")),
    ("https://github.com/bitranox/skills", ("github.com", "bitranox", "skills")),
    ("ssh://git@github.com/owner/repo.git", ("github.com", "owner", "repo")),
    ("git@gitea.example.test:team/thing.git", ("gitea.example.test", "team", "thing")),
])
def test_parse_remote_reads_owner_and_repo_from_the_url(url, expected):
    assert PC.parse_remote(url) == expected


def test_parse_remote_returns_none_for_something_that_names_no_repo():
    """A local path remote has no owner/repo, so visibility cannot be resolved from it - and
    that must surface as unknown rather than as a parse that quietly invents a name."""
    assert PC.parse_remote("/srv/git/bare.git") is None
    assert PC.parse_remote("") is None


# ---- the scan: what counts as private ------------------------------------------------------

def test_a_posix_home_path_is_found():
    hits = PC.scan_text("see /home/alice/notes.md for the rest", "f.py")
    assert [h.kind for h in hits] == ["abs_path"]
    assert hits[0].line == 1


def test_a_windows_user_path_is_found():
    hits = PC.scan_text(r"copy C:\Users\alice\thing.txt over", "f.py")
    assert [h.kind for h in hits] == ["abs_path"]


def test_an_rfc1918_address_is_found_and_a_documentation_address_is_not():
    """RFC5737 ranges exist to be written down. Flagging them trains the reader to skip the
    report, which is how a real finding gets waved through."""
    assert [h.kind for h in PC.scan_text("host 192.168.1.10", "f")] == ["private_ip"]
    assert PC.scan_text("host 192.0.2.10 and 198.51.100.4 and 203.0.113.9", "f") == []


def test_tailscales_magicdns_resolver_is_not_a_finding_but_a_tailnet_node_is():
    """100.100.100.100 is the same on every tailnet and names no machine; a node's own CGNAT
    address does."""
    assert PC.scan_text("nameserver 100.100.100.100", "resolv.conf") == []
    assert [h.kind for h in PC.scan_text("ssh 100.101.7.12", "f")] == ["private_ip"]
    assert [h.kind for h in PC.scan_text("dns 100.100.100.101", "f")] == ["private_ip"]


def test_a_loopback_and_an_unspecified_address_are_not_findings():
    assert PC.scan_text("bind 127.0.0.1 and 0.0.0.0", "f") == []


def test_an_example_domain_is_not_a_finding_but_an_internal_host_is():
    assert PC.scan_text("ssh admin@box.example.com", "f") == []
    hits = PC.scan_text("ssh admin@vm-build-07.internal", "f")
    assert [h.kind for h in hits] == ["hostname"]


@pytest.mark.parametrize("code", [
    "root = Path.home() / '.config'",
    "value = self.local",
    "cfg = settings.home",
    "obj.corp = 1",
])
def test_attribute_access_is_not_mistaken_for_an_internal_hostname(code):
    """Found by running the tool on this very repo: `Path.home()` was reported as a hostname,
    because `home` is an internal TLD and attribute access is shaped exactly like a domain.

    A false positive here is not cosmetic. This gate's whole value is that its report gets read,
    and a report full of `Path.home` teaches the reader to skim - which is how the one real
    finding gets waved through. A host is required to LOOK like one: a digit or hyphen in its
    first label, or three or more labels.
    """
    assert PC.scan_text(code, "f.py") == []


def test_a_host_shaped_internal_name_is_still_found():
    """The control for the test above: the narrowing must not silence real hostnames."""
    assert [h.text_excerpt for h in PC.scan_text("ssh vm-build-07.internal", "f")] \
        == ["vm-build-07.internal"]
    assert [h.text_excerpt for h in PC.scan_text("ssh box.eu-west.corp", "f")] \
        == ["box.eu-west.corp"]


@pytest.mark.parametrize("text", [
    "put it in `.security-denylist.local` at the repo root",
    "cp .env.local /opt/app/",
    "ls ~/.cache-dir.lan",
    'path = ".build-01.internal"',
])
def test_a_dotfile_name_is_not_mistaken_for_an_internal_hostname(text):
    """A host name never starts with a dot, so a match right after a dot that no label
    precedes is a dotfile name. This tool's own docs name `.security-denylist.local`."""
    assert PC.scan_text(text, "f.md") == []


@pytest.mark.parametrize(("text", "host"), [
    ("cert for *.build-01.internal", "build-01.internal"),
    ("see .x vm-build-07.internal", "vm-build-07.internal"),
    ("node.vm-build-07.internal", "node.vm-build-07.internal"),
    ("srv_.vm-build-07.internal", "vm-build-07.internal"),
    ("a..vm-build-07.internal", "vm-build-07.internal"),
    ("x\u00e9.vm-build-07.internal", "vm-build-07.internal"),
])
def test_a_host_after_a_dot_is_still_found_where_it_is_not_a_dotfile(text, host):
    """The control: a wildcard names the internal domain, and a dot elsewhere in the line or
    inside a longer host changes nothing."""
    assert [h.text_excerpt for h in PC.scan_text(text, "f")] == [host]


def test_a_configured_secret_term_is_found_case_insensitively():
    """The denylist carries the operator's own hostnames and usernames. It is supplied at call
    time and never shipped, so this tool can be public while the terms stay private."""
    hits = PC.scan_text("deploy to PX-Main tonight", "f", denylist=["px-main"])
    assert [h.kind for h in hits] == ["denylist"]


def test_the_scan_reports_the_line_number_so_a_finding_can_be_opened():
    hits = PC.scan_text("clean\nclean\n/home/bob/x\n", "f.py")
    assert hits[0].line == 3


def test_only_added_lines_are_scanned_not_removed_ones():
    """A diff line starting with '-' is content LEAVING the repo. Flagging it makes a cleanup
    commit unpushable, which is precisely backwards.

    The two lines carry DIFFERENT usernames on purpose. With the same name on both, the excerpts
    are identical and the assertion cannot tell which line matched - it would pass whether or not
    removed lines were scanned.
    """
    diff = ("+++ b/a.py\n"
            "@@ -1,2 +1,2 @@\n"
            "+/home/added-user/x\n"
            "-/home/removed-user/x\n")
    assert [h.text_excerpt for h in PC.scan_diff(diff)] == ["/home/added-user"]


# ---- the verdict: fail closed ---------------------------------------------------------------

def test_findings_on_a_public_repo_are_a_refusal():
    v = PC.decide(visibility="public", findings=[PC.Finding("abs_path", "f", 1, "/home/a")],
                  examined_lines=10)
    assert not v.ok and v.exit_code == 1


def test_findings_on_a_private_repo_are_reported_but_do_not_refuse():
    """A private repo is where this content legitimately lives. Refusing there would make the
    gate something to switch off, and a gate that is off protects the public repo not at all."""
    v = PC.decide(visibility="private", findings=[PC.Finding("abs_path", "f", 1, "/home/a")],
                  examined_lines=10)
    assert v.ok and v.exit_code == 0
    assert v.findings


def test_unknown_visibility_refuses_even_with_no_findings():
    """The whole point is that the directory name cannot answer this. If the remote could not
    answer either, the honest result is 'I do not know', and not knowing must not read as safe."""
    v = PC.decide(visibility=None, findings=[], examined_lines=10)
    assert not v.ok and v.exit_code == 2
    assert "visibility" in v.reason.lower()


def test_an_empty_range_refuses_instead_of_reporting_a_clean_scan():
    """Zero examined lines is a broken instrument, not a clean bill of health - a gate must say
    how much it examined and treat zero as a refusal."""
    v = PC.decide(visibility="public", findings=[], examined_lines=0)
    assert not v.ok and v.exit_code == 2
    assert "nothing" in v.reason.lower() or "empty" in v.reason.lower()


def test_a_clean_public_range_passes_and_says_how_much_it_read():
    v = PC.decide(visibility="public", findings=[], examined_lines=42)
    assert v.ok and v.exit_code == 0
    assert v.examined_lines == 42


# ---- CLI: measured by running it ------------------------------------------------------------

def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True)


def _repo(tmp_path: Path, remote: str = "git@github.com:owner/repo.git") -> Path:
    repo = tmp_path / "r"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "config", "user.email", "t@example.test")
    _git(repo, "config", "user.name", "t")
    (repo / "seed.txt").write_text("seed\n", encoding="utf-8")
    _git(repo, "add", "seed.txt")
    _git(repo, "commit", "-qm", "seed")
    _git(repo, "remote", "add", "origin", remote)
    return repo


def run_cli(args, cwd, home=None):
    # A scratch home, so the machine's own denylist (read by default) never reaches a test.
    home = Path(home) if home is not None else Path(cwd) / "home"
    env = {**os.environ, "HOME": str(home), "USERPROFILE": str(home)}
    return subprocess.run([sys.executable, str(TOOL), *args], capture_output=True, text=True,
                          encoding="utf-8", check=False, cwd=str(cwd), env=env)


def test_cli_refuses_a_public_repo_whose_range_carries_a_home_path(tmp_path):
    repo = _repo(tmp_path)
    (repo / "doc.md").write_text("run it from /home/alice/project\n", encoding="utf-8")
    _git(repo, "add", "doc.md")
    _git(repo, "commit", "-qm", "add doc")
    r = run_cli(["--repo", str(repo), "--range", "HEAD~1..HEAD", "--visibility", "public",
                 "--json"], tmp_path)
    assert r.returncode == 1, r.stdout + r.stderr
    env = json.loads(r.stdout)
    # ok means "ran without error"; the verdict itself is data.safe (and the exit code).
    assert env["ok"] is True and env["data"]["safe"] is False
    assert env["data"]["findings"][0]["kind"] == "abs_path"
    assert env["data"]["examined_lines"] >= 1


def test_cli_passes_a_clean_public_range_and_reports_what_it_read(tmp_path):
    repo = _repo(tmp_path)
    (repo / "doc.md").write_text("nothing private here\n", encoding="utf-8")
    _git(repo, "add", "doc.md")
    _git(repo, "commit", "-qm", "add doc")
    r = run_cli(["--repo", str(repo), "--range", "HEAD~1..HEAD", "--visibility", "public",
                 "--json"], tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    env = json.loads(r.stdout)
    assert env["ok"] is True and env["data"]["examined_lines"] >= 1
    assert env["data"]["safe"] is True


def test_cli_exits_2_on_an_empty_range_rather_than_reporting_clean(tmp_path):
    repo = _repo(tmp_path)
    r = run_cli(["--repo", str(repo), "--range", "HEAD..HEAD", "--visibility", "public",
                 "--json"], tmp_path)
    assert r.returncode == 2
    assert json.loads(r.stdout)["ok"] is False


def test_cli_emits_json_on_the_error_path_too(tmp_path):
    """--json must survive the failure path, or a caller parsing stdout gets a traceback."""
    r = run_cli(["--repo", str(tmp_path / "nope"), "--json"], tmp_path)
    assert r.returncode == 2
    assert "Traceback" not in r.stderr
    assert json.loads(r.stdout)["ok"] is False


def test_paths_can_be_excluded_so_a_scanner_does_not_block_on_its_own_fixtures(tmp_path):
    """Found by running this tool on its own push: all 16 findings were the fixture strings in
    this very file, which the tool must detect by construction.

    Every project with security fixtures has that shape. Without an exclusion the tool refuses
    such a repo's every push, and a gate that has to be bypassed routinely is one that gets
    bypassed when it matters - the failure it exists to prevent, arriving by a different route.
    """
    repo = _repo(tmp_path)
    (repo / "fixtures.py").write_text("SAMPLE = '/home/alice/x'\n", encoding="utf-8")
    (repo / "real.md").write_text("nothing private\n", encoding="utf-8")
    _git(repo, "add", "fixtures.py", "real.md")
    _git(repo, "commit", "-qm", "add both")
    args = ["--repo", str(repo), "--range", "HEAD~1..HEAD", "--visibility", "public", "--json"]
    assert run_cli(args, tmp_path).returncode == 1                      # control: it fires
    r = run_cli([*args, "--exclude", "fixtures.py"], tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    # Control: the exclusion is scoped, not a global off switch.
    assert json.loads(r.stdout)["data"]["examined_lines"] >= 1


def test_an_exclusion_that_matches_nothing_is_reported_not_silently_ignored(tmp_path):
    """A typo'd exclusion that silently matches nothing leaves the caller believing a path is
    covered by it, which is the quiet direction."""
    repo = _repo(tmp_path)
    (repo / "doc.md").write_text("/home/alice/x\n", encoding="utf-8")
    _git(repo, "add", "doc.md")
    _git(repo, "commit", "-qm", "add doc")
    r = run_cli(["--repo", str(repo), "--range", "HEAD~1..HEAD", "--visibility", "public",
                 "--json", "--exclude", "no/such/path.py"], tmp_path)
    assert r.returncode == 1
    assert json.loads(r.stdout)["data"]["unused_exclusions"] == ["no/such/path.py"]


# ---- the range is pushed commit by commit, not as one endpoint diff ------------------------

def _commit_file(repo: Path, name: str, text: str, msg: str) -> None:
    target = repo / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    _git(repo, "add", "--", name)
    _git(repo, "commit", "-qm", msg)


def test_a_leak_added_then_removed_inside_the_range_is_still_refused(tmp_path):
    """Every commit in the range is published, not only the tip's tree. A value added in one
    commit and removed in the next is absent from the endpoint diff but present in public history,
    and scrubbing it from there needs the force-push this gate exists to avoid."""
    repo = _repo(tmp_path)
    _commit_file(repo, "doc.md", "run it from /home/alice/project\n", "leak")
    _commit_file(repo, "doc.md", "run it from the project dir\n", "fix")
    r = run_cli(["--repo", str(repo), "--range", "HEAD~2..HEAD", "--visibility", "public",
                 "--json"], tmp_path)
    assert r.returncode == 1, r.stdout + r.stderr
    kinds = [f["kind"] for f in json.loads(r.stdout)["data"]["findings"]]
    assert "abs_path" in kinds


def test_a_range_that_never_carried_the_leak_still_passes(tmp_path):
    """Control for the test above: scanning every commit must not invent a finding."""
    repo = _repo(tmp_path)
    _commit_file(repo, "doc.md", "run it from the project dir\n", "one")
    _commit_file(repo, "doc.md", "run it from the build dir\n", "two")
    r = run_cli(["--repo", str(repo), "--range", "HEAD~2..HEAD", "--visibility", "public",
                 "--json"], tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr


def test_a_symmetric_range_scans_only_the_side_being_pushed(tmp_path):
    """`A...B` means "what B adds since it forked from A" to `git diff`, but "both sides" to
    `git log`. A leak on the UPSTREAM side is already there and is not what this push publishes,
    so it must not refuse the push."""
    repo = _repo(tmp_path)
    _git(repo, "checkout", "-qb", "up")
    _commit_file(repo, "up.md", "run it from /home/alice/project\n", "upstream leak")
    _git(repo, "checkout", "-q", "main")
    _commit_file(repo, "doc.md", "nothing private here\n", "local")
    r = run_cli(["--repo", str(repo), "--range", "up...main", "--visibility", "public",
                 "--json"], tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    assert json.loads(r.stdout)["data"]["examined_lines"] == 1


def test_a_symmetric_range_still_refuses_a_leak_on_the_pushed_side(tmp_path):
    """Control for the test above: the fix narrows the scan to one side, not to nothing."""
    repo = _repo(tmp_path)
    _git(repo, "checkout", "-qb", "up")
    _commit_file(repo, "up.md", "nothing private here\n", "upstream")
    _git(repo, "checkout", "-q", "main")
    _commit_file(repo, "doc.md", "run it from /home/alice/project\n", "local leak")
    r = run_cli(["--repo", str(repo), "--range", "up...main", "--visibility", "public",
                 "--json"], tmp_path)
    assert r.returncode == 1, r.stdout + r.stderr


def test_a_range_that_only_removes_a_leak_is_pushable(tmp_path):
    """A cleanup commit adds nothing, so zero ADDED lines is its correct count, not a sign that
    the range was empty. Refusing it would make the leak unfixable through this gate."""
    repo = _repo(tmp_path, remote="git@github.com:owner/repo.git")
    _commit_file(repo, "doc.md", "run it from /home/alice/project\nkeep\n", "leak")
    _commit_file(repo, "doc.md", "keep\n", "remove the leak")
    r = run_cli(["--repo", str(repo), "--range", "HEAD~1..HEAD", "--visibility", "public",
                 "--json"], tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    env = json.loads(r.stdout)
    assert env["ok"] is True
    assert "removes 1 line" in env["data"]["reason"], env["data"]["reason"]


def test_a_removal_beside_an_unscanned_binary_addition_is_not_called_safe(tmp_path):
    """Zero added TEXT lines is safe only when the range adds nothing else. A binary file is
    never scanned, so a cleanup that also adds one must stay a refusal, not a clean pass."""
    repo = _repo(tmp_path)
    _commit_file(repo, "doc.md", "a\nb\n", "base")
    (repo / "doc.md").write_text("a\n", encoding="utf-8")
    (repo / "blob.bin").write_bytes(b"\x00\x01/home/alice/secret\x00")
    _git(repo, "add", "doc.md", "blob.bin")
    _git(repo, "commit", "-qm", "remove a line, add a binary")
    r = run_cli(["--repo", str(repo), "--range", "HEAD~1..HEAD", "--visibility", "public",
                 "--json"], tmp_path)
    assert r.returncode == 2, r.stdout + r.stderr


def test_a_removal_only_range_still_needs_a_known_visibility():
    v = PC.decide(visibility=None, findings=[], examined_lines=0, removed_lines=3)
    assert not v.ok and v.exit_code == 2


def test_a_range_with_neither_added_nor_removed_lines_still_refuses():
    v = PC.decide(visibility="public", findings=[], examined_lines=0, removed_lines=0)
    assert not v.ok and v.exit_code == 2


# ---- the diff parser: headers only where a header can be -----------------------------------

def test_an_added_line_that_begins_with_two_plus_signs_is_scanned():
    """`++ see /home/alice` added to a file shows in the diff as `+++ see /home/alice`, which a
    parser keyed on the prefix alone reads as a file header - never scanned, never counted."""
    diff = ("diff --git a/plus2.md b/plus2.md\n"
            "--- a/plus2.md\n"
            "+++ b/plus2.md\n"
            "@@ -1,0 +2 @@\n"
            "+++ see /home/alice/project\n")
    hits = PC.scan_diff(diff)
    assert [(h.file, h.line, h.text_excerpt) for h in hits] == [("plus2.md", 2, "/home/alice")]
    assert PC.added_line_count(diff) == 1


def test_a_removed_line_that_begins_with_two_minus_signs_is_not_a_header():
    """The mirror image: `-- x` removed reads `--- x`. It must not reset the file attribution."""
    diff = ("diff --git a/a.md b/a.md\n"
            "--- a/a.md\n"
            "+++ b/a.md\n"
            "@@ -1 +1 @@\n"
            "--- old text\n"
            "+/home/alice/x\n")
    assert [(h.file, h.line) for h in PC.scan_diff(diff)] == [("a.md", 1)]


def test_a_line_separator_inside_an_added_line_does_not_hide_its_tail():
    """`splitlines()` also splits on form feed and U+2028. Inside an added line that turns the
    tail into a fake context line, which is never scanned."""
    for sep in ("\f", "\u2028", "\x1c"):
        diff = ("--- a/a.md\n+++ b/a.md\n@@ -0,0 +1 @@\n"
                f"+harmless{sep}/home/alice/x\n")
        assert [h.text_excerpt for h in PC.scan_diff(diff)] == ["/home/alice"], repr(sep)
        assert PC.added_line_count(diff) == 1


def test_a_quoted_header_path_is_unquoted():
    """git C-quotes a path carrying a quote, a backslash or a control character, even with
    core.quotePath=false. The finding must name the real file so --exclude can match it."""
    diff = ('diff --git "a/we\\"ird.md" "b/we\\"ird.md"\n'
            '--- "a/we\\"ird.md"\n'
            '+++ "b/we\\"ird.md"\n'
            "@@ -0,0 +1 @@\n"
            "+/home/alice/x\n")
    assert [h.file for h in PC.scan_diff(diff)] == ['we"ird.md']


def test_an_octal_quoted_utf8_header_path_is_decoded():
    diff = ('+++ "b/donn\\303\\251es/f.md"\n'
            "@@ -0,0 +1 @@\n"
            "+/home/alice/x\n")
    assert [h.file for h in PC.scan_diff(diff)] == ["donn\u00e9es/f.md"]


def test_a_non_ascii_path_is_reported_by_its_real_name_and_can_be_excluded(tmp_path):
    repo = _repo(tmp_path)
    _commit_file(repo, "donn\u00e9es/fixture.md", "/home/alice/x\n", "fixture")
    args = ["--repo", str(repo), "--range", "HEAD~1..HEAD", "--visibility", "public", "--json"]
    r = run_cli(args, tmp_path)
    assert r.returncode == 1, r.stdout + r.stderr
    assert json.loads(r.stdout)["data"]["findings"][0]["file"] == "donn\u00e9es/fixture.md"
    r = run_cli([*args, "--exclude", "donn\u00e9es/*"], tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    assert json.loads(r.stdout)["data"]["unused_exclusions"] == []


# ---- Windows user paths in the spellings they are actually written in --------------------

@pytest.mark.parametrize("text", [
    r'{"root": "C:\\Users\\alice\\proj"}',          # JSON-escaped
    r"c:\users\alice\proj",                           # lowercase
    r"D:\USERS\alice\proj",
    "c:/users/alice/proj",                            # forward slashes, lowercase
    "D:/USERS/alice/proj",
])
def test_a_windows_user_path_is_found_in_every_spelling(text):
    hits = PC.scan_text(text, "cfg.json")
    assert [h.kind for h in hits] == ["abs_path"], text
    assert hits[0].text_excerpt.lower().endswith("alice")


def test_a_placeholder_windows_user_is_still_not_a_finding():
    assert PC.scan_text(r'"C:\\Users\\user\\proj"', "f") == []


# ---- the denylist file: read it the way editors write it -----------------------------------

def _deny_repo(tmp_path: Path) -> Path:
    repo = _repo(tmp_path)
    _commit_file(repo, "deploy.md", "deploy to px-main tonight\n", "deploy")
    return repo


def test_a_bom_denylist_keeps_its_first_term(tmp_path):
    """Notepad and PowerShell 5 write a UTF-8 BOM. Read as plain utf-8 the BOM glues onto the
    first term, which then matches nothing - and the public push passes."""
    repo = _deny_repo(tmp_path)
    deny = tmp_path / "deny.txt"
    deny.write_bytes(b"\xef\xbb\xbfpx-main\r\n")
    r = run_cli(["--repo", str(repo), "--range", "HEAD~1..HEAD", "--visibility", "public",
                 "--denylist-file", str(deny), "--json"], tmp_path)
    assert r.returncode == 1, r.stdout + r.stderr
    assert [f["kind"] for f in json.loads(r.stdout)["data"]["findings"]] == ["denylist"]


def test_a_denylist_without_a_bom_still_works(tmp_path):
    repo = _deny_repo(tmp_path)
    deny = tmp_path / "deny.txt"
    deny.write_bytes(b"px-main\n")
    r = run_cli(["--repo", str(repo), "--range", "HEAD~1..HEAD", "--visibility", "public",
                 "--denylist-file", str(deny)], tmp_path)
    assert r.returncode == 1, r.stdout + r.stderr
    assert "denylist" in r.stdout


def _acme_repo(tmp_path: Path) -> Path:
    repo = _repo(tmp_path)
    _commit_file(repo, "deploy.md", "deploy to acme-db01 tonight\n", "deploy")
    return repo


def _home_list(tmp_path: Path, text: str) -> Path:
    deny = tmp_path / "home" / ".config" / "bitranox" / "security-denylist.txt"
    deny.parent.mkdir(parents=True)
    deny.write_text(text, encoding="utf-8")
    return deny


def test_the_home_denylist_is_read_without_the_flag_and_named(tmp_path):
    repo = _acme_repo(tmp_path)
    deny = _home_list(tmp_path, "# private names\nacme-db01\n")
    r = run_cli(["--repo", str(repo), "--range", "HEAD~1..HEAD", "--visibility", "public"], tmp_path)
    assert r.returncode == 1, r.stdout + r.stderr
    assert f"denylist    {deny} (1 term)" in r.stdout.splitlines()


def test_the_repo_local_denylist_comes_before_the_home_one(tmp_path):
    repo = _acme_repo(tmp_path)
    _home_list(tmp_path, "other-name\n")
    local = repo / ".security-denylist.local"
    local.write_text("acme-db01\n", encoding="utf-8")
    r = run_cli(["--repo", str(repo), "--range", "HEAD~1..HEAD", "--visibility", "public",
                 "--json"], tmp_path)
    assert r.returncode == 1, r.stdout + r.stderr
    data = json.loads(r.stdout)["data"]
    assert data["denylist"] == str(local)
    assert [f["kind"] for f in data["findings"]] == ["denylist"]


def test_an_explicit_denylist_file_beats_the_default(tmp_path):
    repo = _acme_repo(tmp_path)
    _home_list(tmp_path, "acme-db01\n")
    other = tmp_path / "other.txt"
    other.write_text("not-in-the-range\n", encoding="utf-8")
    r = run_cli(["--repo", str(repo), "--range", "HEAD~1..HEAD", "--visibility", "public",
                 "--denylist-file", str(other)], tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    assert f"denylist    {other} (1 term)" in r.stdout.splitlines()


def test_with_no_denylist_anywhere_the_report_says_so(tmp_path):
    repo = _acme_repo(tmp_path)
    r = run_cli(["--repo", str(repo), "--range", "HEAD~1..HEAD", "--visibility", "public",
                 "--json"], tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    assert json.loads(r.stdout)["data"]["denylist"] is None
    r = run_cli(["--repo", str(repo), "--range", "HEAD~1..HEAD", "--visibility", "public"], tmp_path)
    assert any(line.startswith("denylist    none") for line in r.stdout.splitlines())


def test_a_non_utf8_denylist_is_a_typed_refusal_not_a_traceback(tmp_path):
    """Exit 1 means "a leak"; a crash must not borrow it, and --json must still emit."""
    repo = _deny_repo(tmp_path)
    deny = tmp_path / "deny.txt"
    deny.write_bytes(b"px-m\xe4in\n")
    r = run_cli(["--repo", str(repo), "--range", "HEAD~1..HEAD", "--visibility", "public",
                 "--denylist-file", str(deny), "--json"], tmp_path)
    assert r.returncode == 2, r.stdout + r.stderr
    assert "Traceback" not in r.stderr
    env = json.loads(r.stdout)
    assert env["ok"] is False and "denylist" in env["data"]["reason"]
    assert "px-m" not in r.stdout + r.stderr, "the term itself must never be echoed"


# ---- the denylist file is a redaction list: comments, and `name==>replacement` rules --------

def _check_with_list(tmp_path: Path, list_bytes: bytes, name: str, text: str,
                     msg: str = "add") -> subprocess.CompletedProcess:
    repo = _repo(tmp_path)
    _commit_file(repo, name, text, msg)
    deny = tmp_path / "deny.txt"
    deny.write_bytes(list_bytes)
    return run_cli(["--repo", str(repo), "--range", "HEAD~1..HEAD", "--visibility", "public",
                    "--denylist-file", str(deny), "--json"], tmp_path)


def test_a_comment_line_in_the_denylist_is_not_a_term(tmp_path):
    """A bare `#` line read as a term matches every `#` in the push, burying a real finding
    under noise. Blank lines and lines whose first non-blank character is `#` are comments."""
    r = _check_with_list(tmp_path, b"# private names\n#\n   # indented note\n\nzorbleton\n",
                         "tool.py", "# a heading\nx = 1  # a trailing comment\n")
    assert r.returncode == 0, r.stdout + r.stderr
    env = json.loads(r.stdout)
    assert env["data"]["safe"] is True and env["data"]["findings"] == []


def test_a_rule_with_a_replacement_finds_the_name_before_the_separator(tmp_path):
    """`zorbleton==>Site1` searched whole matches nothing, so the private name it exists to
    catch passes the gate silently. The term is the text before the first `==>`, stripped."""
    r = _check_with_list(tmp_path, b"zorbleton==>Site1\n", "deploy.md",
                         "deploy to zorbleton tonight\n")
    assert r.returncode == 1, r.stdout + r.stderr
    assert [f["kind"] for f in json.loads(r.stdout)["data"]["findings"]] == ["denylist"]


def test_a_rule_term_is_matched_case_insensitively_with_its_padding_stripped(tmp_path):
    r = _check_with_list(tmp_path, b"  ZorbleTon  ==> Site1\n", "deploy.md",
                         "DEPLOY TO ZORBLETON TONIGHT\n")
    assert r.returncode == 1, r.stdout + r.stderr
    assert [f["kind"] for f in json.loads(r.stdout)["data"]["findings"]] == ["denylist"]


def test_a_rule_term_is_found_in_a_commit_message_too(tmp_path):
    r = _check_with_list(tmp_path, b"zorbleton==>Site1\n", "notes.md", "nothing here\n",
                         msg="move the job to zorbleton")
    assert r.returncode == 1, r.stdout + r.stderr
    files = [f["file"] for f in json.loads(r.stdout)["data"]["findings"]]
    assert len(files) == 1 and files[0].endswith(" message")


def test_the_replacement_text_is_not_searched(tmp_path):
    """Control: the right-hand side is what the name is REPLACED with, so it is public."""
    r = _check_with_list(tmp_path, b"zorbleton==>Site1\n", "doc.md", "only Site1 appears\n")
    assert r.returncode == 0, r.stdout + r.stderr


def test_a_hash_inside_a_rule_is_part_of_the_term(tmp_path):
    """Only a line STARTING with `#` is a comment; a term may hold one."""
    r = _check_with_list(tmp_path, b"build#7quix\n", "doc.md", "see build#7quix\n")
    assert r.returncode == 1, r.stdout + r.stderr


@pytest.mark.parametrize("list_bytes", [b"", b"\n\n", b"# nothing listed yet\n#\n",
                                        b"==>Site1\n   ==>Site2\n"],
                         ids=["empty", "blank", "comments", "empty-rules"])
def test_a_denylist_that_parses_to_zero_terms_is_refused(tmp_path, list_bytes):
    """A --denylist-file that yields no term checked nothing, and a gate that examined zero
    things refuses rather than report clean: the likeliest cause is a list whose every rule
    was commented out, or the wrong file."""
    r = _check_with_list(tmp_path, list_bytes, "doc.md", "plain words only\n")
    assert r.returncode == 2, r.stdout + r.stderr
    env = json.loads(r.stdout)
    assert env["ok"] is False and "zero" in env["data"]["reason"]


def test_pushcheck_and_redaction_scan_share_one_list_parser():
    """Two parsers of one format drift apart; the two jigs read the same lists."""
    assert RS.parse_rules is PC.parse_rules
    assert RS.Rule is PC.Rule
    assert RS.fold_case is PC.fold_case


def test_a_term_matches_by_casefold_not_lower():
    """`lower()` leaves the German sharp s alone, so a term spelled `Strasse` misses an added
    `STRASSE` written with it; `casefold()` maps it to `ss`. Missing a private name is the
    dangerous direction, so the wider match wins, the same one redaction_scan uses."""
    hits = PC.scan_text("meet at STRA\u00dfE 5", "f", denylist=["Strasse"])
    assert [h.kind for h in hits] == ["denylist"]


def test_a_rule_digest_folds_case_the_way_the_rule_matches():
    """The digest names a pattern in reports without showing it, and it promises to fold case
    as the match does: two spellings that match the same lines must not get two names, or a
    report reads as two rules where the list holds one term."""
    sharp, upper, plain = (PC.Rule(1, 1, p).digest for p in ("Straße", "STRASSE", "Strasse"))
    assert sharp == upper == plain
    assert PC.Rule(1, 1, "Strasse").digest != PC.Rule(1, 1, "Strase").digest


def test_a_sharp_s_spelling_in_the_push_is_found_by_a_rule_from_the_file(tmp_path):
    r = _check_with_list(tmp_path, b"Strasse==>Road1\n", "doc.md", "meet at STRA\u00dfE 5\n")
    assert r.returncode == 1, r.stdout + r.stderr
    assert [f["kind"] for f in json.loads(r.stdout)["data"]["findings"]] == ["denylist"]


# ---- running it the way the skill documents it ---------------------------------------------

def test_it_runs_from_a_subdirectory_of_the_repo(tmp_path):
    repo = _repo(tmp_path)
    _commit_file(repo, "sub/doc.md", "/home/alice/x\n", "doc")
    r = run_cli(["--range", "HEAD~1..HEAD", "--visibility", "public", "--json"], repo / "sub")
    assert r.returncode == 1, r.stdout + r.stderr


def test_a_directory_outside_any_repo_is_refused(tmp_path):
    lone = tmp_path / "lone"
    lone.mkdir()
    r = run_cli(["--visibility", "public", "--range", "HEAD~1..HEAD", "--json"], lone)
    assert r.returncode == 2
    assert "not a git repository" in json.loads(r.stdout)["data"]["reason"]


def test_the_plain_text_report_names_the_verdict_and_the_finding(tmp_path):
    repo = _repo(tmp_path)
    _commit_file(repo, "doc.md", "/home/alice/x\n", "doc")
    r = run_cli(["--repo", str(repo), "--range", "HEAD~1..HEAD", "--visibility", "public"],
                tmp_path)
    assert r.returncode == 1
    assert r.stdout.startswith("REFUSED: ")
    assert "examined    1 added line(s)" in r.stdout
    assert "abs_path" in r.stdout and "doc.md:1" in r.stdout


def test_a_non_cp1252_finding_does_not_crash_a_cp1252_console(tmp_path):
    """A Windows console or redirect defaults to cp1252. Printing an arrow or CJK text from a
    finding must not turn a verdict into a traceback with exit 1 ("leak")."""
    repo = _repo(tmp_path)
    _commit_file(repo, "deploy.md", "px-main \u2192 \u6771\u4eac\n", "deploy")
    deny = tmp_path / "deny.txt"
    deny.write_bytes(b"px-main\n")
    r = subprocess.run([sys.executable, str(TOOL), "--repo", str(repo), "--range", "HEAD~1..HEAD",
                        "--visibility", "private", "--denylist-file", str(deny)],
                       capture_output=True, check=False, cwd=str(tmp_path),
                       env={**os.environ, "PYTHONIOENCODING": "cp1252"})
    assert r.returncode == 0, (r.stdout, r.stderr)
    assert b"Traceback" not in r.stderr
    assert r.stdout.startswith(b"SAFE TO PUSH")


# ---- the defaults the skill documents: gh lookup and the @{u} range -------------------------

def _fake_gh(tmp_path: Path, payload: str, rc: int = 0) -> Path:
    if sys.platform == "win32":
        gh = tmp_path / "gh.cmd"
        gh.write_text(f"@echo {payload}\r\n@exit /b {rc}\r\n", encoding="ascii")
    else:
        gh = tmp_path / "gh"
        gh.write_text(f"#!/bin/sh\nprintf '%s\\n' '{payload}'\nexit {rc}\n", encoding="ascii")
        gh.chmod(0o755)
    return gh


@pytest.mark.parametrize("payload, rc, expected_rc, expected_vis", [
    ('{"visibility":"PUBLIC"}', 0, 1, "public"),
    ('{"visibility":"PRIVATE"}', 0, 0, "private"),
    ("not json", 0, 2, None),
    ('{"visibility":"PUBLIC"}', 1, 2, None),
])
def test_visibility_comes_from_gh_when_not_stated(tmp_path, payload, rc, expected_rc,
                                                   expected_vis):
    repo = _repo(tmp_path)
    _commit_file(repo, "doc.md", "/home/alice/x\n", "doc")
    gh = _fake_gh(tmp_path, payload, rc)
    r = run_cli(["--repo", str(repo), "--range", "HEAD~1..HEAD", "--gh", str(gh), "--json"],
                tmp_path)
    assert r.returncode == expected_rc, r.stdout + r.stderr
    assert json.loads(r.stdout)["data"]["visibility"] == expected_vis


def test_a_non_github_remote_is_unknown_visibility(tmp_path):
    repo = _repo(tmp_path, remote="git@gitea.example.test:team/thing.git")
    _commit_file(repo, "doc.md", "clean\n", "doc")
    gh = _fake_gh(tmp_path, '{"visibility":"PUBLIC"}')
    r = run_cli(["--repo", str(repo), "--range", "HEAD~1..HEAD", "--gh", str(gh), "--json"],
                tmp_path)
    assert r.returncode == 2
    assert "visibility" in json.loads(r.stdout)["data"]["reason"]


def test_with_no_upstream_the_default_range_is_refused(tmp_path):
    repo = _repo(tmp_path)
    r = run_cli(["--repo", str(repo), "--visibility", "public", "--json"], tmp_path)
    assert r.returncode == 2
    assert "upstream" in json.loads(r.stdout)["data"]["reason"]


def test_with_an_upstream_the_default_range_is_the_unpushed_commits(tmp_path):
    repo = _repo(tmp_path)
    _git(repo, "branch", "base")
    _git(repo, "branch", "--set-upstream-to=base")
    _commit_file(repo, "doc.md", "/home/alice/x\n", "doc")
    r = run_cli(["--repo", str(repo), "--visibility", "public", "--json"], tmp_path)
    assert r.returncode == 1, r.stdout + r.stderr
    assert json.loads(r.stdout)["data"]["examined_lines"] == 1


# ---- commit messages and binary files (rank 181, L3a) ----------------------------------------

def _scan(repo: Path, tmp_path: Path, rev_range: str = "HEAD~1..HEAD"):
    r = run_cli(["--repo", str(repo), "--range", rev_range, "--visibility", "public", "--json"],
                tmp_path)
    return r.returncode, json.loads(r.stdout), r


def test_a_private_value_in_a_commit_MESSAGE_is_refused(tmp_path):
    """A push publishes each commit's message as surely as its diff. Scanning only the diff
    passed a public push whose message named a local home path."""
    repo = _repo(tmp_path)
    _commit_file(repo, "doc.md", "nothing private here\n", "port the fix from /home/alice/project")
    rc, env, r = _scan(repo, tmp_path)
    assert rc == 1, r.stdout + r.stderr
    (finding,) = env["data"]["findings"]
    assert finding["kind"] == "abs_path"
    assert finding["file"].startswith("commit ") and finding["file"].endswith(" message")
    assert finding["line"] == 1
    assert env["data"]["examined_message_lines"] == 1


def test_a_message_finding_on_a_later_message_line_names_that_line(tmp_path):
    repo = _repo(tmp_path)
    _commit_file(repo, "doc.md", "fine\n", "subject\n\nbody line\nsee db01.internal for it")
    rc, env, _ = _scan(repo, tmp_path)
    assert rc == 1
    assert [(f["kind"], f["line"]) for f in env["data"]["findings"]] == [("hostname", 4)]


def test_a_cleanup_commit_whose_message_names_the_leak_is_still_refused(tmp_path):
    """Removing a value in a commit that NAMES it in its message publishes it again."""
    repo = _repo(tmp_path)
    _commit_file(repo, "doc.md", "run it from /home/alice/project\nkeep\n", "leak")
    _commit_file(repo, "doc.md", "keep\n", "drop /home/alice/project from the doc")
    rc, env, r = _scan(repo, tmp_path)
    assert rc == 1, r.stdout + r.stderr


def test_control_a_clean_message_and_diff_still_pass(tmp_path):
    repo = _repo(tmp_path)
    _commit_file(repo, "doc.md", "nothing private here\n", "add the doc")
    rc, env, _ = _scan(repo, tmp_path)
    assert rc == 0
    assert env["data"]["findings"] == [] and env["data"]["examined_message_lines"] == 1


def test_a_message_on_a_private_repo_is_reported_not_refused(tmp_path):
    repo = _repo(tmp_path)
    _commit_file(repo, "doc.md", "fine\n", "from /home/alice/project")
    r = run_cli(["--repo", str(repo), "--range", "HEAD~1..HEAD", "--visibility", "private",
                 "--json"], tmp_path)
    assert r.returncode == 0
    assert len(json.loads(r.stdout)["data"]["findings"]) == 1


def test_a_binary_file_beside_text_is_named_as_not_scanned(tmp_path):
    """A binary file's content is never scanned. Passing the push is still right when the text
    is clean, but the report must say which file it did not read, not just "clean"."""
    repo = _repo(tmp_path)
    (repo / "doc.md").write_text("fine\n", encoding="utf-8")
    (repo / "blob.bin").write_bytes(b"\x00\x01/home/alice/secret\x00")
    _git(repo, "add", "doc.md", "blob.bin")
    _git(repo, "commit", "-qm", "doc and blob")
    rc, env, r = _scan(repo, tmp_path)
    assert rc == 0, r.stdout + r.stderr
    assert env["skipped"] == ["blob.bin: binary content is not scanned"]
    text = run_cli(["--repo", str(repo), "--range", "HEAD~1..HEAD", "--visibility", "public"],
                   tmp_path).stdout
    assert "not scanned" in text and "blob.bin" in text


def test_a_range_of_only_binary_changes_is_refused_as_unscanned_not_as_empty(tmp_path):
    repo = _repo(tmp_path)
    (repo / "blob.bin").write_bytes(b"\x00\x01/home/alice/secret\x00")
    _git(repo, "add", "blob.bin")
    _git(repo, "commit", "-qm", "blob")
    rc, env, _ = _scan(repo, tmp_path)
    assert rc == 2
    assert "binary" in env["data"]["reason"] and "empty" not in env["data"]["reason"]
    assert env["skipped"] == ["blob.bin: binary content is not scanned"]



# --- wave D: a crash is exit 2, never the leak-found 1 ----------------------------------------

def test_an_internal_crash_exits_2_with_the_envelope_not_the_leak_answer(tmp_path, capsys,
                                                                          monkeypatch):
    def explode(*_a, **_k):
        raise RuntimeError("kaboom")

    # The process boundary is under test, so the crash is injected at main's first call.
    monkeypatch.setattr(PC, "repo_root", explode)
    rc = PC.main(["--repo", str(tmp_path), "--visibility", "public", "--json"])
    cap = capsys.readouterr()
    assert rc == 2
    env = json.loads(cap.out)
    assert env["ok"] is False and "kaboom" in env["error"]
    assert "internal error" in cap.err


def test_a_refusal_under_json_carries_the_reason_as_error(tmp_path):
    r = run_cli(["--repo", str(tmp_path / "nope"), "--json"], tmp_path)
    env = json.loads(r.stdout)
    assert r.returncode == 2 and env["ok"] is False and env["error"] == env["data"]["reason"]
    assert env["data"]["safe"] is False


class _CountingTerm(str):
    """A denylist term that counts how often it is prepared: the work scan_diff must not repeat."""

    calls = 0

    def strip(self, chars=None):
        type(self).calls += 1
        return str.strip(self, chars)


def _added_diff(lines: int) -> str:
    body = "".join(f"+plain added line {i}\n" for i in range(lines))
    return f"diff --git a/x.txt b/x.txt\n--- a/x.txt\n+++ b/x.txt\n@@ -0,0 +1,{lines} @@\n" + body


def test_scan_diff_prepares_the_denylist_once_however_many_lines_are_added():
    # Folding every term again for each added line made a 50k-line range with 200 terms cost
    # about 3x the scan itself; the preparation must not grow with the diff.
    counts = []
    for lines in (10, 80):
        _CountingTerm.calls = 0
        PC.scan_diff(_added_diff(lines), [_CountingTerm("secretterm"), _CountingTerm("other")])
        counts.append(_CountingTerm.calls)
    assert counts[0] == counts[1]


def test_scan_diff_still_finds_a_denylist_term_after_folding_once():
    found = PC.scan_diff(_added_diff(3).replace("line 1", "line STRASSE 1"), ["  Strasse "])
    assert [(f.kind, f.line) for f in found] == [("denylist", 2)]


def test_help_works_under_python_oo():
    """`python -OO` strips docstrings, and the parser took its description from __doc__: every
    run died on None.splitlines() before reading an argument."""
    proc = subprocess.run([sys.executable, "-OO", str(TOOL), "--help"], capture_output=True,
                          text=True, encoding="utf-8", errors="replace")
    assert proc.returncode == 0 and "usage:" in proc.stdout, proc.stdout + proc.stderr


def test_a_real_scan_answers_the_same_under_python_oo(tmp_path):
    """A real range scan under -OO must report exactly what it reports with docstrings kept."""
    repo = _repo(tmp_path)
    # Joined at run time: the scan needs a real-looking home path to report, and a literal one
    # here would make pushcheck refuse the push that adds this test.
    home_path = "/" + "home/alice/project"
    (repo / "doc.md").write_text(f"run it from {home_path}\n", encoding="utf-8")
    _git(repo, "add", "doc.md")
    _git(repo, "commit", "-qm", "add doc")
    args = [str(TOOL), "--repo", str(repo), "--range", "HEAD~1..HEAD", "--visibility", "public",
            "--json"]
    runs = [subprocess.run([sys.executable, *flags, *args], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", check=False, cwd=str(tmp_path))
            for flags in ([], ["-OO"])]
    plain, stripped = runs
    assert plain.returncode == 1, plain.stdout + plain.stderr
    assert (stripped.returncode, stripped.stdout) == (plain.returncode, plain.stdout), stripped.stderr
