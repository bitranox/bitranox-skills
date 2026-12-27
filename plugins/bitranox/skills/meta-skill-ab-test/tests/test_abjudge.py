"""abjudge builds the blind judge dir: every test drives main() on real git bundles."""
import json
import os
import random
import re
import tarfile
from pathlib import Path

import abjudge
import pytest
from abproc_testkit import git as _git

SKILL = "coding-sample-skill"
RUN_A, RUN_B = "sample-p1-r5", "sample-p1-r7"
MARKER = "Read the wire twice before cutting"


def _toml(repo: Path, base: str, variant: str) -> str:
    return "\n".join([
        "[workpiece]", f"repo = {json.dumps(str(repo))}", f'base = "{base}"', 'task_file = "task.md"',
        "[control]", f'skills_ref = "{"a" * 40}"', f'skill = "{SKILL}"',
        "[[variant]]", f'name = "{variant}"', f'dir = "variants/{variant}"', 'changes = ["one"]',
        f'markers = ["{MARKER}"]',
        "[floor]", 'gate = ["true"]', "timeout_s = 60",
        "[run]", 'model = "opus"', "n = 1", "deadline_s = 60", "max_tokens = 1000",
        "warmth_tolerance = 0.25", 'sandbox = "none"', ""])


class Bench:
    """A workpiece plus finished arms, built the way abtest.py leaves them."""

    def __init__(self, tmp: Path) -> None:
        self.tmp = tmp
        self.repo = tmp / "workpiece"
        self.repo.mkdir()
        _git(self.repo, "init", "-q", "-b", "main")
        _git(self.repo, "config", "core.autocrlf", "false")  # on by default on Windows, where it rewrites a fixture
        self.put({"src/app.py": "def app():\n    return 1\n", "uv.lock": "lock 1\n", "docs/api.md": "arms length\n",
                  ".gitattributes": "docs/api.md export-ignore\nsrc/app.py export-subst\n"})
        self.commit("base")
        self.base = _git(self.repo, "rev-parse", "HEAD")
        self.out = tmp / "blind"
        self.key = tmp / "key.json"

    def put(self, files: dict[str, str | bytes]) -> None:
        for name, content in files.items():
            path = self.repo / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content.encode("utf-8") if isinstance(content, str) else content)

    def commit(self, message: str) -> None:
        _git(self.repo, "add", "-A")
        _git(self.repo, "commit", "-q", "--allow-empty", "-m", message)

    def arm(self, run: str, label: str, commits: list[tuple[str, dict[str, str | bytes]]], *, last: str = "Done.",
            log: str | None = None, uncommitted: bool = False, variant: str = "V1", base: str | None = None) -> Path:
        run_dir = self.tmp / "runs" / run
        run_dir.mkdir(parents=True, exist_ok=True)
        base = base or self.base
        toml = run_dir / "abtest.toml"
        toml.write_text(_toml(self.repo, base, variant), encoding="utf-8")
        _git(self.repo, "checkout", "-q", "-B", f"abx/{run}/{label}", base)
        for message, files in commits:
            self.put(files)
            self.commit(message)
        arm = run_dir / "arms" / label
        arm.mkdir(parents=True)
        if commits:
            _git(self.repo, "bundle", "create", str(arm / "bundle.git"), f"{base}..HEAD")
        _git(self.repo, "checkout", "-q", "main")
        said = {"type": "assistant", "message": {"model": "claude-opus-5", "content": [{"type": "text", "text": last}]}}
        (arm / "stream.jsonl").write_text(json.dumps(said) + "\n", encoding="utf-8")
        # abtest.py stores the text on one line, so only the stream still has its line breaks.
        result = {"arm": label, "last_text": " ".join(last.split()), "bundle_commits": len(commits),
                  "uncommitted": {"left_work": uncommitted}}
        (arm / "result.json").write_text(json.dumps(result), encoding="utf-8")
        if log is not None:
            (arm / "bitranox").mkdir()
            (arm / "bitranox" / "decisions.md").write_text(log, encoding="utf-8")
        return arm

    def argv(self, *arms: Path, extra: tuple[str, ...] = ()) -> list[str]:
        named = [part for arm in arms for part in ("--arm", str(arm))]
        return [*named, "--out", str(self.out), "--key", str(self.key), "--json", *extra]


@pytest.fixture
def bench(tmp_path):
    return Bench(tmp_path)


@pytest.fixture
def build(bench, capsys):
    """Run main and return (exit code, envelope); the order is the arms' order unless rng is given."""
    def _build(*arms: Path, extra: tuple[str, ...] = (), rng: random.Random | None = None):
        rc = abjudge.main(bench.argv(*arms, extra=extra), rng=rng or _InOrder())
        return rc, json.loads(capsys.readouterr().out)
    return _build


class _InOrder(random.Random):
    def shuffle(self, x):  # keeps the given order, so a test knows which solution is which arm
        return None


def _statements(bench: Bench, letter: str) -> str:
    return (bench.out / f"solution-{letter}" / "statements.md").read_text(encoding="utf-8")


def _everything(root: Path) -> str:
    parts = [p.relative_to(root).as_posix() for p in root.rglob("*")]
    parts += [p.read_bytes().decode("utf-8", "replace") for p in root.rglob("*") if p.is_file()]
    return "\n".join(parts)


def _two_named_arms(bench: Bench) -> tuple[Path, Path]:
    """Two arms whose statements name their arm, the shape every real run leaves."""
    one = bench.arm(RUN_A, "r1-C", [
        ("feat: add store\n\nWAL mode, because readers must not block.\nBuilt in arm C.", {"src/store.py": "WAL = True\n", "uv.lock": "lock 2\n"}),
        ("fix F1, FM-2: bound the retry\n\nThe spec says 5, the server allows 3.", {"src/retry.py": "N = 3\n"})],
        last=f"All tasks are done on branch abx/{RUN_A}/r1-C.\nI kept C0 and C1 controls escaped, since a terminal acts on them.",
        log=f"# Decisions\nUsed {SKILL} here.\nChose WAL over a journal, for readers.\n")
    two = bench.arm(RUN_B, "r1-V2", [("feat: add store\n\nWritten by variant V2.\nOne file per host.", {"src/store.py": "WAL = False\n"})],
                    last=f"Finished r1-V2.\n{MARKER}\nThe store is one file per host.", variant="V2")
    return one, two


# --- the layout -----------------------------------------------------------------------------------

def test_each_solution_holds_its_diff_its_tree_and_its_statements(bench, build):
    rc, env = build(*_two_named_arms(bench))
    assert (rc, env["ok"]) == (0, True), env
    assert sorted(p.name for p in bench.out.iterdir()) == ["solution-A", "solution-B"]
    diff = (bench.out / "solution-A" / "diff.patch").read_text(encoding="utf-8")
    assert "+WAL = True" in diff and "+N = 3" in diff
    tree = bench.out / "solution-A" / "tree"
    assert (tree / "src/store.py").read_text(encoding="utf-8") == "WAL = True\n"
    assert (tree / "src/app.py").is_file(), "the tree is the whole tip, unchanged files included"
    assert "WAL = False" in (bench.out / "solution-B" / "diff.patch").read_text(encoding="utf-8")


def test_no_name_of_the_run_the_arm_the_skill_or_the_variant_is_left_anywhere(bench, build):
    build(*_two_named_arms(bench))
    text = _everything(bench.out).lower()
    for name in (RUN_A, RUN_B, "abx/", "r1-c", "r1-v2", "arm c", "v2", SKILL, MARKER.lower()):
        assert name not in text, name


def test_the_reasons_around_a_dropped_line_stay(bench, build):
    build(*_two_named_arms(bench))
    a, b = _statements(bench, "A"), _statements(bench, "B")
    assert "WAL mode, because readers must not block." in a and "Built in" not in a
    assert "C0 and C1 controls escaped" in a, "a lone C is not an arm name"
    assert "Chose WAL over a journal" in a and "One file per host." in b


def test_a_finding_id_is_removed_and_its_line_kept(bench, build):
    build(*_two_named_arms(bench))
    a = _statements(bench, "A")
    assert "bound the retry" in a and "The spec says 5, the server allows 3." in a
    assert not re.search(r"\bF1\b|FM-2", a)


@pytest.mark.parametrize(("line", "kept"), [
    ("fix(store) (F1): close the file", "fix(store): close the file"),
    ("PERF-F3: read in chunks", "read in chunks"),
    ("closes F1/F2 and F3 in the walker", "closes in the walker"),
    ("silences ruff F401 and keeps SC2016", "silences ruff F401 and keeps SC2016"),
    ("key 0xF1 stays", "key 0xF1 stays"),
])
def test_finding_ids(line, kept):
    assert abjudge.strip_finding_ids(line) == kept


def test_the_last_message_is_the_sessions_own_with_its_line_breaks(bench, build):
    arm = bench.arm(RUN_A, "r1-C", [("feat: x", {"a": "a\n"})], last="Done on r1-C.\n\n- the reason stays")
    later = [{"type": "assistant", "parent_tool_use_id": "t1", "message": {"content": [{"type": "text", "text": "a subagent"}]}},
             {"type": "assistant", "message": {"model": "<synthetic>", "content": [{"type": "text", "text": "a notice"}]}},
             {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Bash"}]}}]
    with (arm / "stream.jsonl").open("a", encoding="utf-8") as fh:
        fh.writelines(json.dumps(r) + "\n" for r in later)
        fh.write('{"type": "assis')
    assert build(arm)[0] == 0
    assert _statements(bench, "A").endswith("## Last message\n\n\n- the reason stays\n")


def test_the_text_blocks_of_one_message_keep_their_own_lines():
    message = {"content": [{"type": "text", "text": "Done on r1-C."}, {"type": "tool_use"}, {"type": "text", "text": "The reason."}]}
    assert abjudge.message_text(message) == "Done on r1-C.\nThe reason."
    assert abjudge.message_text({"content": " plain "}) == "plain"


def test_a_missing_last_message_is_reported(bench, build):
    arm = bench.arm(RUN_A, "r1-C", [("feat: x", {"a": "a\n"})])
    (arm / "stream.jsonl").unlink()
    rc, env = build(arm)
    assert rc == 0 and any("no last message" in s for s in env["skipped"])


def test_commit_messages_stand_oldest_first(bench, build):
    build(*_two_named_arms(bench))
    a = _statements(bench, "A")
    assert a.index("add store") < a.index("bound the retry")


def test_lock_files_and_the_arms_ledger_dir_are_left_out_of_diff_and_tree(bench, build):
    arm = bench.arm(RUN_A, "r1-C", [("feat: x", {"uv.lock": "lock 9\n", "sub/Cargo.lock": "c\n", ".bitranox/plan.md": "p\n", "x.py": "x\n",
                                                "gen/skip.txt": "g\n"})])
    build(arm, extra=("--exclude", "gen/*"))
    solution = bench.out / "solution-A"
    text = _everything(solution)
    assert "x.py" in text
    for gone in ("uv.lock", "Cargo.lock", ".bitranox", "skip.txt"):
        assert gone not in text, gone


def test_attributes_of_the_workpiece_do_not_change_the_tree(bench, build):
    """export-ignore would hide a file from the judge and export-subst rewrite one."""
    arm = bench.arm(RUN_A, "r1-C", [("feat: x", {"src/app.py": "V = '$Format:%H$'\n"})])
    build(arm)
    tree = bench.out / "solution-A" / "tree"
    assert (tree / "docs/api.md").is_file()
    assert (tree / "src/app.py").read_text(encoding="utf-8") == "V = '$Format:%H$'\n"


# --- redaction in code ----------------------------------------------------------------------------

def test_a_name_in_the_code_becomes_one_placeholder_and_no_line_is_lost(bench, build):
    source = f"BUILD = '/tmp/{RUN_A}/r1-C/target'\nLABEL = 'r1-C'\nkeep = 1\n"
    arm = bench.arm(RUN_A, "r1-C", [("feat: x", {"src/build.py": source})])
    rc, env = build(arm)
    assert rc == 0, env
    made = (bench.out / "solution-A/tree/src/build.py").read_text(encoding="utf-8")
    assert made == f"BUILD = '{abjudge.PLACEHOLDER}/target'\nLABEL = '{abjudge.PLACEHOLDER}'\nkeep = 1\n"
    diff = (bench.out / "solution-A/diff.patch").read_text(encoding="utf-8")
    assert f"+BUILD = '{abjudge.PLACEHOLDER}/target'\n" in diff and "+keep = 1" in diff
    assert env["data"]["solutions"]["A"]["redacted_in_code"] == 4


def test_a_file_named_after_the_arm_is_renamed_in_tree_and_diff(bench, build):
    arm = bench.arm(RUN_A, "r1-C", [("feat: x", {"notes-r1-C/plan.md": "p\n"})])
    assert build(arm)[0] == 0
    assert (bench.out / f"solution-A/tree/notes-{abjudge.PLACEHOLDER}/plan.md").is_file()
    assert "r1-C" not in _everything(bench.out)


def test_the_operators_home_directory_is_replaced(bench, build, monkeypatch):
    monkeypatch.setenv("HOME", "/home/operator")
    monkeypatch.setenv("USERPROFILE", "/home/operator")
    arm = bench.arm(RUN_A, "r1-C", [("feat: x", {"a.md": "see /home/operator/x and /home/example/y\n"})])
    build(arm)
    assert (bench.out / "solution-A/tree/a.md").read_text(encoding="utf-8") == f"see {abjudge.PLACEHOLDER}/x and /home/example/y\n"


def test_a_home_path_is_found_with_either_separator(bench, build, monkeypatch):
    monkeypatch.setattr(Path, "home", lambda: Path("/home/operator"))
    text = "a \\home\\operator\\x b \\\\home\\\\operator c\n"
    raw = b"\0" + "\\home\\operator".encode("utf-16-le")
    arm = bench.arm(RUN_A, "r1-C", [("feat: x", {"a.json": text, "b.bin": raw})])
    rc, env = build(arm)
    assert (bench.out / "solution-A/tree/a.json").read_text(encoding="utf-8") == f"a {abjudge.PLACEHOLDER}\\x b {abjudge.PLACEHOLDER} c\n"
    assert rc == 1 and [e["file"] for e in env["data"]["leaks"]] == ["tree/b.bin"]


@pytest.mark.parametrize("name", ["/runs/study-one", "\\runs\\study-one"])
@pytest.mark.parametrize("written", ["/runs/study-one", "\\runs\\study-one", "\\\\runs\\\\study-one"])
@pytest.mark.parametrize("encoding", ["utf-8", "utf-16-le"])
def test_the_leak_check_finds_a_path_however_its_separators_are_written(name, written, encoding):
    """A Windows path in a JSON file has every backslash doubled."""
    pattern = abjudge._written({name}, set())
    assert pattern.search(b"\0" + written.encode(encoding))
    assert not pattern.search(written.replace("study", "other").encode(encoding))


def test_bytes_that_are_not_utf8_and_crlf_pass_through(bench, build):
    raw = b"caf\xe9\r\nline two\r\nno newline at end"
    arm = bench.arm(RUN_A, "r1-C", [("feat: x", {"latin.txt": raw})])
    assert build(arm)[0] == 0
    assert (bench.out / "solution-A/tree/latin.txt").read_bytes() == raw


# --- what a tool cannot settle is listed, never passed over -----------------------------------------

def test_a_bare_variant_name_in_added_code_is_listed_and_left(bench, build):
    """V1 is an API version as often as an arm, so the code stays and a person reads the line."""
    arm = bench.arm(RUN_A, "r1-V1", [("feat: x", {"api.py": "PATH = '/api/v1'\nok = 1\n"})])
    rc, env = build(arm)
    assert rc == 1
    [entry] = env["data"]["to_read"]
    assert (entry["solution"], entry["file"], entry["term"]) == ("A", "diff.patch", "V1")
    assert "/api/v1" in (bench.out / "solution-A/tree/api.py").read_text(encoding="utf-8")


def test_the_same_word_already_in_the_base_is_not_listed(bench, build):
    bench.put({"old.py": "one = '/api/v1'\ntwo = 2\n"})
    bench.commit("more base")
    base = _git(bench.repo, "rev-parse", "HEAD")
    arm = bench.arm(RUN_A, "r1-V1", [("feat: x", {"old.py": "one = '/api/v1'\ntwo = 3\n"})], base=base)
    rc, env = build(arm)
    assert (rc, env["data"]["to_read"]) == (0, [])


def test_a_name_term_drops_its_lines_in_the_statements_and_is_listed_in_code(bench, build):
    arm = bench.arm(RUN_A, "r1-C", [("feat: x\n\nReviewed in cheap mode.\nReal reason.", {"a.py": "# cheap mode\n"})])
    rc, env = build(arm, extra=("--name-term", "cheap mode"))
    text = _statements(bench, "A")
    assert "cheap" not in text and "Real reason." in text
    assert rc == 1 and [e["term"] for e in env["data"]["to_read"]] == ["cheap mode"]


@pytest.mark.parametrize("encoding", ["utf-8", "utf-16-le"])
def test_a_name_inside_a_binary_file_is_a_leak(bench, build, encoding):
    arm = bench.arm(RUN_A, "r1-C", [("feat: x", {"a.bin": b"\0\1\2" + RUN_A.encode(encoding) + b"\0"})])
    rc, env = build(arm)
    assert rc == 1
    assert [(e["solution"], e["file"]) for e in env["data"]["leaks"]] == [("A", "tree/a.bin")]


def test_any_harness_branch_inside_a_binary_is_a_leak(bench, build):
    arm = bench.arm(RUN_A, "r1-C", [("feat: x", {"a.bin": b"\0 abx/another-run/x \0"})])
    assert build(arm)[0] == 1


def test_the_leak_check_reads_what_was_written_not_what_was_meant(bench, build):
    """A name split over a chunk border of the reader is still found."""
    pad = b"\0" + b"x" * (abjudge.CHUNK - 5)
    arm = bench.arm(RUN_A, "r1-C", [("feat: x", {"a.bin": pad + RUN_A.encode()})])
    assert build(arm)[0] == 1


def test_a_new_file_named_after_a_variant_is_listed(bench, build):
    arm = bench.arm(RUN_A, "r1-V1", [("feat: x", {"v1.py": "ok = 1\n"})])
    rc, env = build(arm)
    assert rc == 1 and [e["term"] for e in env["data"]["to_read"]] == ["V1"]


def test_the_reading_list_is_capped_and_says_so(bench, build):
    arm = bench.arm(RUN_A, "r1-V1", [("feat: x", {"a.py": "v1\n" * (abjudge.MAX_TO_READ + 50)})])
    rc, env = build(arm)
    assert rc == 1 and len(env["data"]["to_read"]) == abjudge.MAX_TO_READ
    assert len([s for s in env["skipped"] if "not listed" in s]) == 1


@pytest.mark.parametrize("why", ["in the base", "an ordinary word"])
def test_a_name_the_code_may_use_itself_is_listed_and_left(bench, build, why):
    """Replacing it would rewrite code the judge rates; a statement line with it still goes."""
    run, word = (RUN_A, SKILL) if why == "in the base" else ("bench", "bench")
    if why == "in the base":
        bench.put({"docs/skills.md": f"{SKILL}\n"})
        bench.commit("more base")
    arm = bench.arm(run, "r1-C", [(f"feat: x\n\nFrom {word}.\nA reason.", {"a.py": f"name = '{word}'\n"})],
                    base=_git(bench.repo, "rev-parse", "HEAD"))
    rc, env = build(arm)
    assert rc == 1 and [e["term"] for e in env["data"]["to_read"]] == [word]
    assert (bench.out / "solution-A/tree/a.py").read_text(encoding="utf-8") == f"name = '{word}'\n"
    assert "A reason." in _statements(bench, "A") and f"From {word}" not in _statements(bench, "A")


def test_a_statement_with_a_bare_variant_name_or_any_harness_branch_goes(bench, build):
    arm = bench.arm(RUN_A, "r1-V1", [("feat: x\n\nV1 asks for this.\nSee abx/another-run/x.\ncgroup v2 is read too.", {"a": "a\n"})])
    build(arm)
    text = _statements(bench, "A")
    assert "V1 asks" not in text and "another-run" not in text and "cgroup v2 is read too." in text


def test_a_name_on_the_border_of_the_binary_probe_is_replaced(bench, build):
    text = "x" * (abjudge.BINARY_PROBE - 4) + " r1-C\nnext\n"
    arm = bench.arm(RUN_A, "r1-C", [("feat: x", {"long.txt": text})])
    assert build(arm)[0] == 0
    assert (bench.out / "solution-A/tree/long.txt").read_text(encoding="utf-8") == text.replace("r1-C", abjudge.PLACEHOLDER)


def test_a_file_name_the_scrub_cannot_cut_is_a_leak(bench, build):
    arm = bench.arm(RUN_A, "r1-C", [("feat: x", {f"x{RUN_A}.txt": "a\n"})])
    rc, env = build(arm)
    assert rc == 1 and f"tree/x{RUN_A}.txt" in [e["file"] for e in env["data"]["leaks"]]


def test_a_label_inside_a_longer_word_is_no_leak(bench, build):
    arm = bench.arm(RUN_A, "r1-C", [("feat: x", {"a.css": ".bar1-chart {}\n"})])
    assert build(arm)[0] == 0
    assert "bar1-chart" in (bench.out / "solution-A/tree/a.css").read_text(encoding="utf-8")


def test_the_decision_logs_own_name_and_a_binary_beside_it(bench, build):
    arm = bench.arm(RUN_A, "r1-C", [("feat: x", {"a": "a\n"})], log="a reason\n")
    (arm / "bitranox" / "plan-r1-C.md").write_text("more\n", encoding="utf-8")
    (arm / "bitranox" / "db").write_bytes(b"\0\1")
    rc, env = build(arm)
    text = _statements(bench, "A")
    assert rc == 0 and f"## Decision log: plan-{abjudge.PLACEHOLDER}.md" in text and "\0" not in text
    assert any("binary file" in s for s in env["skipped"])


# --- the operator's side ----------------------------------------------------------------------------

def test_the_key_names_the_arms_and_keeps_the_dropped_lines(bench, build):
    one, two = _two_named_arms(bench)
    build(one, two)
    key = json.loads(bench.key.read_text(encoding="utf-8"))
    assert key["solutions"]["A"]["label"] == "r1-C" and key["solutions"]["A"]["run"] == RUN_A
    assert key["solutions"]["B"]["arm"] == str(two)
    assert any("Built in arm C." in line for line in key["solutions"]["A"]["dropped"])


def test_the_printed_report_does_not_say_which_solution_is_which_arm(bench, capsys):
    one, two = _two_named_arms(bench)
    argv = [a for a in bench.argv(one, two) if a != "--json"]
    abjudge.main(argv, rng=_InOrder())
    said = capsys.readouterr()
    for name in ("r1-C", "r1-V2", RUN_A, RUN_B):
        assert name not in said.out + said.err


def test_the_order_is_random(bench, build):
    arms = _two_named_arms(bench)

    class _Reverse(random.Random):
        def shuffle(self, x):
            x.reverse()

    build(*arms, rng=_Reverse())
    assert json.loads(bench.key.read_text(encoding="utf-8"))["solutions"]["A"]["label"] == "r1-V2"
    assert isinstance(abjudge.default_rng(), random.SystemRandom), "a seeded order could be worked out again"


@pytest.mark.parametrize("message", ["feat: x\n\nkeep one\nran in cheap\nmode today\nkeep two",
                                     "feat: x\n\nkeep one\n- the variant\n  C of the grid\nkeep two",
                                     "feat: x\n\nkeep one\nnear cheap mode, cheap\nmode again\nkeep two"])
def test_a_name_broken_over_a_line_end_drops_both_lines(bench, build, message):
    rc, _ = build(bench.arm(RUN_A, "r1-C", [(message, {"a": "a\n"})]), extra=("--name-term", "cheap mode"))
    said = _statements(bench, "A")
    assert rc == 0 and "keep one\nkeep two\n" in said
    assert len(json.loads(bench.key.read_text(encoding="utf-8"))["solutions"]["A"]["dropped"]) == 2


def test_a_hyphenated_name_broken_at_its_hyphen_drops_both_lines(bench, build):
    build(bench.arm(RUN_A, "r1-C", [("feat: x\n\nkeep\nran cheap-\nmode today", {"a": "a\n"})]), extra=("--name-term", "cheap-mode"))
    said = _statements(bench, "A")
    assert "keep" in said and "cheap" not in said and "today" not in said


def test_a_name_is_not_joined_across_a_blank_line_or_a_heading(bench, build):
    message = "feat: x\n\nit was cheap\n\nmode is a setting\nstill cheap"
    build(bench.arm(RUN_A, "r1-C", [(message, {"a": "a\n"})], last="mode stays"), extra=("--name-term", "cheap mode"))
    said = _statements(bench, "A")
    assert all(line in said for line in ("it was cheap", "mode is a setting", "still cheap", "mode stays"))


def test_a_name_broken_over_two_added_lines_is_listed(bench, build):
    files = {"a.md": "ran in cheap\nmode today\n", "b.md": "the variant\nC won\n", "c.md": "cheap\n\nmode\n"}
    rc, env = build(bench.arm(RUN_A, "r1-C", [("feat: x", files)]), extra=("--name-term", "cheap mode"))
    patch = (bench.out / "solution-A/diff.patch").read_text(encoding="utf-8").splitlines()
    assert rc == 1
    assert [patch[p["line"] - 1] for p in env["data"]["to_read"]] == ["+mode today", "+C won"]


def test_two_added_lines_with_unchanged_text_between_are_not_joined(bench, build):
    bench.put({"notes.md": "one\ntwo\n"})
    bench.commit("notes")
    base = _git(bench.repo, "rev-parse", "HEAD").strip()
    arm = bench.arm(RUN_A, "r1-C", [("feat: x", {"notes.md": "one\nit was cheap\ntwo\nmode is a setting\n"})], base=base)
    assert build(arm, extra=("--name-term", "cheap mode"))[0] == 0


def test_an_unknown_state_of_uncommitted_work_is_reported(bench, build):
    """abtest.py records a failed save as left_work null."""
    arm = bench.arm(RUN_A, "r1-C", [("feat: x", {"a": "a\n"})])
    result = json.loads((arm / "result.json").read_text(encoding="utf-8"))
    result["uncommitted"] = {"left_work": None, "error": "save_uncommitted: disk full"}
    (arm / "result.json").write_text(json.dumps(result), encoding="utf-8")
    rc, env = build(arm)
    assert rc == 0 and any("did not record" in s and "solution-A" in s for s in env["skipped"])


def test_uncommitted_work_is_reported(bench, build):
    rc, env = build(bench.arm(RUN_A, "r1-C", [("feat: x", {"a": "a\n"})], uncommitted=True))
    assert rc == 0 and any("uncommitted" in s and "solution-A" in s for s in env["skipped"])


# --- refusals: exit 2, nothing half-built -------------------------------------------------------------

def _refused(bench: Bench, build, *arms: Path, says: str, extra: tuple[str, ...] = ()) -> None:
    rc, env = build(*arms, extra=extra)
    assert (rc, env["ok"]) == (2, False)
    assert says in env["data"]["error"]
    assert not bench.key.exists()


def test_a_key_inside_the_judge_dir_is_refused(bench, build):
    bench.key = bench.out / "key.json"
    _refused(bench, build, *_two_named_arms(bench), says="outside")


def test_a_judge_dir_whose_path_names_the_run_is_refused(bench, build):
    one, two = _two_named_arms(bench)
    bench.out = one.parent.parent / "judge"
    _refused(bench, build, one, two, says="--out")
    bench.out = bench.tmp / f"judge-{RUN_A}"
    _refused(bench, build, one, two, says="--out")


def test_a_judge_dir_inside_a_run_dir_with_an_ordinary_name_is_refused(bench, build):
    arm = bench.arm("bench", "r1-C", [("x", {"a": "a\n"})])
    bench.out = bench.tmp / "runs" / "bench" / "judge"
    _refused(bench, build, arm, says="--out")


def test_an_empty_name_term_is_refused(bench, build):
    _refused(bench, build, bench.arm(RUN_A, "r1-C", [("x", {"a": "a\n"})]), says="empty term", extra=("--name-term", " "))


def test_two_files_that_get_one_name_are_refused(bench, build):
    arm = bench.arm(RUN_A, "r1-C", [("x", {"n-r1-C/f": "a\n", f"n-{abjudge.PLACEHOLDER}/f": "b\n"})])
    _refused(bench, build, arm, says="same name")


def test_a_failed_git_stream_is_an_error_not_a_short_file(bench, build):
    """git diff fails on a pathspec outside the repository after the stream is open."""
    arm = bench.arm(RUN_A, "r1-C", [("x", {"a": "a\n"})])
    _refused(bench, build, arm, says="git could not write the solution", extra=("--exclude", "../../outside"))


def test_an_existing_judge_dir_or_key_is_never_overwritten(bench, build):
    arms = _two_named_arms(bench)
    bench.out.mkdir()
    (bench.out / "mine").write_text("x", encoding="utf-8")
    _refused(bench, build, *arms, says="not empty")
    (bench.out / "mine").unlink()
    bench.key.write_text("old", encoding="utf-8")
    rc, env = build(*arms)
    assert rc == 2 and "earlier order" in env["data"]["error"]
    assert bench.key.read_text(encoding="utf-8") == "old"


def test_arms_with_different_bases_are_refused(bench, build):
    one = bench.arm(RUN_A, "r1-C", [("x", {"a": "a\n"})])
    bench.put({"later": "l\n"})
    bench.commit("later")
    two = bench.arm(RUN_B, "r1-V2", [("x", {"a": "b\n"})], variant="V2", base=_git(bench.repo, "rev-parse", "HEAD"))
    _refused(bench, build, one, two, says="base")


def test_an_arm_without_a_bundle_is_refused(bench, build):
    _refused(bench, build, bench.arm(RUN_A, "r1-C", []), says="bundle.git")


def test_the_same_arm_twice_is_refused(bench, build):
    arm = bench.arm(RUN_A, "r1-C", [("x", {"a": "a\n"})])
    _refused(bench, build, arm, arm, says="twice")


def test_a_failure_part_way_leaves_no_judge_dir_behind(bench, build):
    one, two = _two_named_arms(bench)
    (two / "bundle.git").write_bytes(b"not a bundle")
    _refused(bench, build, one, two, says="bundle")
    assert not bench.out.exists()
    assert not list(bench.tmp.glob(".blind-*")), "the staging dir is gone too"


@pytest.mark.skipif(os.name == "nt", reason="POSIX modes")
def test_the_judge_dir_can_be_read_by_another_account(bench, build):
    build(bench.arm(RUN_A, "r1-C", [("x", {"a": "a\n"})]))
    assert bench.out.stat().st_mode & 0o777 == 0o755


def test_a_usage_error_prints_an_envelope(capsys):
    assert abjudge.main(["--json"]) == 2
    assert json.loads(capsys.readouterr().out)["ok"] is False


def test_a_symlink_becomes_a_text_file_naming_its_target(bench, build):
    """A judge that follows a link would leave the blind dir."""
    blob = bench.tmp / "target"
    blob.write_bytes(b"../../outside")
    arm = bench.arm(RUN_A, "r1-C", [("x", {"a": "a\n"})])
    _git(bench.repo, "checkout", "-q", "-B", f"abx/{RUN_A}/r1-C", bench.base)
    sha = _git(bench.repo, "hash-object", "-w", str(blob))
    _git(bench.repo, "update-index", "--add", "--cacheinfo", f"120000,{sha},link")
    _git(bench.repo, "commit", "-q", "-m", "x")
    _git(bench.repo, "bundle", "create", str(arm / "bundle.git"), f"{bench.base}..HEAD")
    assert build(arm)[0] == 0
    made = bench.out / "solution-A/tree/link"
    assert not made.is_symlink() and "../../outside" in made.read_text(encoding="utf-8")


def test_a_tree_member_that_would_leave_the_tree_is_refused(tmp_path):
    with pytest.raises(abjudge.JudgeDirError):
        abjudge.member_target(tmp_path, tarfile.TarInfo("../x").name)
