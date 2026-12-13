"""Tests for jsonl_grep.py - filter a JSONL stream by type/role, extract a field or regex. ASCII."""
import sys
import threading
import pytest
import json

import jsonl_grep as J


def _mk(recs):
    return "\n".join(json.dumps(r) for r in recs) + "\n"


def test_filter_by_type():
    text = _mk([{"type": "user", "message": {"role": "user", "content": "hi"}},
                {"type": "assistant", "message": {"role": "assistant", "content": "yo"}}])
    out = J.filter_records(text, type_="assistant")
    assert len(out) == 1 and out[0]["type"] == "assistant"


def test_filter_by_role():
    text = _mk([{"type": "user", "message": {"role": "user"}},
                {"type": "x", "message": {"role": "assistant"}}])
    out = J.filter_records(text, role="assistant")
    assert len(out) == 1 and out[0]["message"]["role"] == "assistant"


def test_extract_dotted_field():
    text = _mk([{"type": "x", "message": {"role": "r", "model": "opus"}}])
    assert J.filter_records(text, field="message.model") == ["opus"]


def test_regex_over_raw_line():
    text = _mk([{"type": "assistant", "message": {"content": [{"input": {"command": "cargo build"}}]}},
                {"type": "assistant", "message": {"content": "nope"}}])
    assert len(J.filter_records(text, pattern="cargo")) == 1


def test_malformed_line_skipped():
    out = J.filter_records('{"type":"user"}\nNOT JSON\n{"type":"assistant"}\n')
    assert len(out) == 2


# --- corpus scan: many files, counted values -------------------------------------------------
# The motivating failure: answering "what values does message.model hold across the whole
# transcript corpus?" by hand-rolling a loop over ~1485 files, because the tool took one file
# and had no counting. A negative here is the dangerous answer, so the scan reports how many
# files it actually read - "I never looked" must not read as "the field holds nothing".


def _write(dirpath, name, recs):
    p = dirpath / name
    p.write_text(_mk(recs), encoding="utf-8")
    return p


def test_scan_counts_field_values_across_several_files(tmp_path):
    _write(tmp_path, "a.jsonl", [{"type": "assistant", "message": {"model": "opus"}},
                                 {"type": "assistant", "message": {"model": "haiku"}}])
    _write(tmp_path, "b.jsonl", [{"type": "assistant", "message": {"model": "opus"}}])
    res = J.scan_corpus([tmp_path], field="message.model")
    assert res.counts == {"opus": 2, "haiku": 1}


def test_scan_reports_how_many_files_it_read(tmp_path):
    _write(tmp_path, "a.jsonl", [{"type": "assistant", "message": {"model": "opus"}}])
    _write(tmp_path, "b.jsonl", [{"type": "assistant", "message": {"model": "opus"}}])
    res = J.scan_corpus([tmp_path], field="message.model")
    assert res.files_read == 2


def test_scan_of_an_empty_corpus_reads_nothing_rather_than_answering_absent(tmp_path):
    res = J.scan_corpus([tmp_path / "nothing-here"], field="message.model")
    assert res.files_read == 0 and res.counts == {}


def test_scan_finds_jsonl_below_a_directory(tmp_path):
    nested = tmp_path / "proj" / "sess"
    nested.mkdir(parents=True)
    _write(nested, "deep.jsonl", [{"type": "assistant", "message": {"model": "fable"}}])
    res = J.scan_corpus([tmp_path], field="message.model")
    assert res.counts == {"fable": 1} and res.files_read == 1


def test_scan_takes_an_explicit_file_whatever_its_extension(tmp_path):
    p = _write(tmp_path, "transcript.log", [{"type": "assistant", "message": {"model": "sonnet"}}])
    res = J.scan_corpus([p], field="message.model")
    assert res.counts == {"sonnet": 1}


def test_scan_applies_the_same_filters_as_a_single_file_read(tmp_path):
    _write(tmp_path, "a.jsonl", [{"type": "assistant", "message": {"role": "assistant", "model": "opus"}},
                                 {"type": "user", "message": {"role": "user", "model": "opus"}}])
    res = J.scan_corpus([tmp_path], field="message.model", role="assistant")
    assert res.counts == {"opus": 1}


@pytest.mark.skipif(sys.platform == "win32",
                    reason='Windows has no POSIX mode bits: chmod(0o000) leaves the file readable, so an unreadable candidate cannot be created')
def test_scan_counts_an_unreadable_file_as_skipped(tmp_path):
    _write(tmp_path, "good.jsonl", [{"type": "assistant", "message": {"model": "opus"}}])
    bad = tmp_path / "bad.jsonl"
    bad.write_bytes(b'{"type":"assistant"}\n')
    bad.chmod(0o000)
    try:
        res = J.scan_corpus([tmp_path], field="message.model")
    finally:
        bad.chmod(0o644)
    assert res.files_read == 1 and [p.name for p in map(__import__("pathlib").Path, res.files_skipped)] == ["bad.jsonl"]


def test_cli_count_prints_values_with_counts(tmp_path, capsys):
    _write(tmp_path, "a.jsonl", [{"type": "assistant", "message": {"model": "opus"}},
                                 {"type": "assistant", "message": {"model": "opus"}}])
    rc = J.main(["--field", "message.model", "--count", str(tmp_path)])
    out = capsys.readouterr().out
    assert rc == 0 and "opus" in out and "2" in out


def test_cli_reports_the_file_count_on_stderr_not_in_the_parsed_stream(tmp_path, capsys):
    _write(tmp_path, "a.jsonl", [{"type": "assistant", "message": {"model": "opus"}}])
    J.main(["--field", "message.model", "--count", str(tmp_path)])
    cap = capsys.readouterr()
    assert "1" in cap.err and "file" in cap.err.lower()
    assert "file" not in cap.out.lower()


def test_cli_exits_2_when_the_corpus_is_empty(tmp_path, capsys):
    # Nothing read is "could not answer", never the "no" a filter that matched nothing gives.
    rc = J.main(["--field", "message.model", "--count", str(tmp_path / "missing")])
    capsys.readouterr()
    assert rc == 2


def test_cli_count_without_a_field_is_a_usage_error(tmp_path, capsys):
    rc = J.main(["--count", str(tmp_path)])
    capsys.readouterr()
    assert rc == 2


def test_cli_still_reads_a_single_file_without_count(tmp_path, capsys):
    p = _write(tmp_path, "a.jsonl", [{"type": "assistant", "message": {"model": "opus"}}])
    rc = J.main(["--field", "message.model", str(p)])
    out = capsys.readouterr().out
    assert rc == 0 and out.strip() == "opus"


def test_cli_reads_every_path_given_not_just_the_first(tmp_path, capsys):
    a = _write(tmp_path, "a.jsonl", [{"type": "assistant", "message": {"model": "opus"}}])
    b = _write(tmp_path, "b.jsonl", [{"type": "assistant", "message": {"model": "haiku"}}])
    J.main(["--field", "message.model", str(a), str(b)])
    assert capsys.readouterr().out.split() == ["opus", "haiku"]


def test_scan_counts_unparseable_lines_rather_than_dropping_them(tmp_path):
    p = tmp_path / "a.jsonl"
    p.write_text('{"type":"assistant","message":{"model":"opus"}}\nNOT JSON\n{"broken\n',
                 encoding="utf-8")
    res = J.scan_corpus([tmp_path], field="message.model")
    assert res.counts == {"opus": 1} and res.lines_skipped == 2


def test_cli_reports_skipped_lines_on_stderr(tmp_path, capsys):
    p = tmp_path / "a.jsonl"
    p.write_text('{"type":"assistant","message":{"model":"opus"}}\nNOT JSON\n', encoding="utf-8")
    J.main(["--field", "message.model", "--count", str(tmp_path)])
    assert "1 unparseable line" in capsys.readouterr().err


def test_scan_survives_a_json_line_that_is_not_an_object(tmp_path):
    # A bare array parses fine, then `obj.get(...)` raises - which would abort a 1500-file scan.
    p = tmp_path / "a.jsonl"
    p.write_text('[1,2,3]\n{"type":"assistant","message":{"model":"opus"}}\n', encoding="utf-8")
    res = J.scan_corpus([tmp_path], field="message.model")
    assert res.counts == {"opus": 1} and res.lines_skipped == 1


# ==== rank-10 skill-script audit: nothing read may vanish, nothing absent may pass as read ======

import os
import subprocess
from pathlib import Path

SCRIPT = Path(J.__file__).resolve()
TYPES = [{"v": "1"}, {"v": 1}, {"v": "true"}, {"v": True}, {"v": None}, {"other": 1}]


def _run(args, stdin=b"", env_extra=None):
    """The script as a real process: real stdin bytes, real stream encoding, real exit code."""
    env = dict(os.environ)
    env.pop("PYTHONIOENCODING", None)
    env.pop("PYTHONUTF8", None)
    env.update(env_extra or {})
    return subprocess.run([sys.executable, str(SCRIPT), *args], input=stdin,
                          capture_output=True, env=env)


# --- a named path that does not exist is reported and fails the run ------------------------------

def test_count_reports_a_missing_path_beside_a_good_one(tmp_path, capsys):
    good = _write(tmp_path, "ab.jsonl", [{"v": "a"}, {"v": "b"}])
    rc = J.main([str(good), str(tmp_path / "typo.jsonl"), "--field", "v", "--count"])
    cap = capsys.readouterr()
    assert rc == 2
    assert "typo.jsonl" in cap.err and "1 skipped" in cap.err
    assert "a" in cap.out and "b" in cap.out


def test_list_reports_a_missing_path_beside_a_good_one(tmp_path, capsys):
    good = _write(tmp_path, "ab.jsonl", [{"v": "a"}, {"v": "b"}])
    rc = J.main([str(good), str(tmp_path / "typo.jsonl"), "--field", "v"])
    cap = capsys.readouterr()
    assert rc == 2 and cap.out.split() == ["a", "b"]
    assert "typo.jsonl" in cap.err


def test_list_mode_on_only_a_missing_path_exits_2(tmp_path, capsys):
    assert J.main([str(tmp_path / "nope.jsonl"), "--field", "v"]) == 2
    assert "nope.jsonl" in capsys.readouterr().err


# --- unparseable lines are counted in list mode and on stdin too ---------------------------------

PRETTY = '{\n  "message": {\n    "model": "opus"\n  }\n}\n'


def test_list_mode_reports_unparseable_lines(tmp_path, capsys):
    p = tmp_path / "pretty.json"
    p.write_text(PRETTY, encoding="utf-8")
    rc = J.main([str(p), "--field", "message.model"])
    cap = capsys.readouterr()
    assert rc == 1 and cap.out == ""
    assert "5 unparseable line(s)" in cap.err


def test_stdin_list_mode_reports_unparseable_lines():
    proc = _run(["--field", "message.model"], stdin=PRETTY.encode("utf-8"))
    assert proc.returncode == 1 and proc.stdout == b""
    assert b"5 unparseable line(s)" in proc.stderr


def test_stdin_list_mode_reads_records():
    proc = _run(["--field", "message.model"],
                stdin=_mk([{"message": {"model": "opus"}}]).encode("utf-8"))
    assert proc.returncode == 0 and proc.stdout.decode().split() == ["opus"]


# --- an unreadable directory is a skip, never a silent undercount --------------------------------

@pytest.mark.skipif(sys.platform == "win32" or getattr(os, "geteuid", lambda: 1)() == 0,
                    reason="needs POSIX mode bits and a non-root user to make a directory unreadable")
def test_an_unreadable_subdirectory_is_listed_as_skipped(tmp_path):
    _write(tmp_path, "a.jsonl", [{"m": "opus"}])
    locked = tmp_path / "locked"
    locked.mkdir()
    _write(locked, "b.jsonl", [{"m": "haiku"}])
    locked.chmod(0)
    try:
        res = J.scan_corpus([tmp_path], field="m")
    finally:
        locked.chmod(0o755)
    assert res.counts == {"opus": 1}
    assert [Path(p).name for p in res.files_skipped] == ["locked"]


@pytest.mark.skipif(sys.platform == "win32" or getattr(os, "geteuid", lambda: 1)() == 0,
                    reason="needs POSIX mode bits and a non-root user to make a file unreadable")
def test_list_mode_skips_an_unreadable_file_instead_of_crashing(tmp_path, capsys):
    _write(tmp_path, "a.jsonl", [{"m": "opus"}])
    bad = _write(tmp_path, "b.jsonl", [{"m": "haiku"}])
    bad.chmod(0)
    try:
        rc = J.main([str(tmp_path), "--field", "m"])
    finally:
        bad.chmod(0o644)
    cap = capsys.readouterr()
    assert rc == 0 and cap.out.split() == ["opus"] and "b.jsonl" in cap.err


# --- values keep their JSON type, and null is a value --------------------------------------------

def test_count_keeps_strings_and_scalars_apart(tmp_path):
    _write(tmp_path, "t.jsonl", TYPES)
    res = J.scan_corpus([tmp_path], field="v")
    assert res.counts == {'"1"': 1, "1": 1, '"true"': 1, "true": 1, "null": 1}


def test_an_ordinary_string_is_still_printed_bare(tmp_path):
    _write(tmp_path, "t.jsonl", [{"v": "opus"}])
    assert J.scan_corpus([tmp_path], field="v").counts == {"opus": 1}


def test_json_null_is_tallied_and_a_missing_key_is_not(tmp_path, capsys):
    _write(tmp_path, "t.jsonl", [{"stop": None}, {"stop": None}, {"stop": "end_turn"}, {}])
    rc = J.main([str(tmp_path), "--field", "stop", "--count"])
    out = capsys.readouterr().out
    assert rc == 0
    assert out.splitlines() == ["2\tnull", "1\tend_turn"]


def test_list_mode_without_a_field_prints_each_record_as_json(tmp_path, capsys):
    p = _write(tmp_path, "t.jsonl", [{"type": "user", "n": 1}])
    J.main([str(p), "--type", "user"])
    assert json.loads(capsys.readouterr().out) == {"type": "user", "n": 1}


def test_list_mode_prints_a_null_value(tmp_path, capsys):
    p = _write(tmp_path, "t.jsonl", [{"stop": None}, {}])
    J.main([str(p), "--field", "stop"])
    assert capsys.readouterr().out.splitlines() == ["null"]


# --- encoding: cp1252 stdout, undecodable stdin, BOM, line separators -----------------------------

def test_non_ascii_values_survive_a_cp1252_stdout(tmp_path):
    p = _write(tmp_path, "u.jsonl", [{"m": "caf\u00e9 \u2014 \U0001f600"}])
    for args in (["--count"], []):
        proc = _run([str(p), "--field", "m", *args], env_extra={"PYTHONIOENCODING": "cp1252"})
        assert proc.returncode == 0, proc.stderr
        assert "caf\u00e9 \u2014 \U0001f600" in proc.stdout.decode("utf-8")


def test_undecodable_stdin_bytes_do_not_crash_the_read():
    proc = _run(["--field", "m"], stdin=b'{"m": "a\x81b"}\n{"m": "ok"}\n',
                env_extra={"PYTHONIOENCODING": "cp1252"})
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.decode("utf-8").split()[-1] == "ok"


def test_a_bom_does_not_cost_the_first_record(tmp_path, capsys):
    p = tmp_path / "bom.jsonl"
    p.write_bytes(b"\xef\xbb\xbf" + _mk([{"message": {"model": "opus"}}]).encode("utf-8"))
    rc = J.main([str(p), "--field", "message.model"])
    cap = capsys.readouterr()
    assert rc == 0 and cap.out.split() == ["opus"] and "unparseable" not in cap.err


def test_a_bom_on_stdin_does_not_cost_the_first_record():
    proc = _run(["--field", "m"], stdin=b"\xef\xbb\xbf" + _mk([{"m": "opus"}]).encode("utf-8"))
    assert proc.stdout.decode().split() == ["opus"]


def test_a_line_separator_inside_a_value_does_not_split_the_record():
    text = json.dumps({"m": "a\u2028b\fc"}, ensure_ascii=False) + "\n"
    assert J.filter_records(text, field="m") == ["a\u2028b\fc"]


# --- --count reads stdin like every other mode ----------------------------------------------------

def test_count_tallies_stdin_when_no_path_is_given():
    proc = _run(["--field", "v", "--count"], stdin=_mk(TYPES).encode("utf-8"))
    assert proc.returncode == 0, proc.stderr
    assert sorted(proc.stdout.decode().splitlines()) == ['1\t"1"', '1\t"true"', "1\t1",
                                                          "1\tnull", "1\ttrue"]


# --- an invalid --pattern is a usage error ---------------------------------------------------------

@pytest.mark.parametrize("extra", [[], ["--count", "--field", "v"]])
def test_an_invalid_pattern_is_a_usage_error(tmp_path, capsys, extra):
    p = _write(tmp_path, "t.jsonl", TYPES)
    rc = J.main([str(p), "--pattern", "(", *extra])
    assert rc == 2
    assert "--pattern" in capsys.readouterr().err


# --- both JSON backends read and print the same records ----------------------------------------

# Runs the script with pydantic-core unimportable, so the stdlib fallback is the reader - the arm a
# bare interpreter takes. Blocking the import is the one seam: the script picks its
# backend at import time. The script's own directory goes first on sys.path, as `uv run` and
# `python3 script.py` put it, so its sibling `_cli_envelope` imports the same way.
_STDLIB_SHIM = ("import os, runpy, sys; sys.modules['pydantic_core'] = None; script = sys.argv[1]; "
                "sys.path.insert(0, os.path.dirname(os.path.abspath(script))); "
                "sys.argv = sys.argv[1:]; runpy.run_path(script, run_name='__main__')")


def _run_backend(backend, args, stdin=b"", preexec_fn=None):
    if backend == "pydantic_core":
        pytest.importorskip("pydantic_core", reason="the pydantic_core arm needs pydantic-core installed")
        cmd = [sys.executable, str(SCRIPT), *args]
    else:
        cmd = [sys.executable, "-c", _STDLIB_SHIM, str(SCRIPT), *args]
    return subprocess.run(cmd, input=stdin, capture_output=True,
                          env={**os.environ, "PYTHONUTF8": "1"}, preexec_fn=preexec_fn)


_CHILD_STACK = 8 << 20
# 1,000,000 levels, not 100,000: the macOS runner's smaller C frames fit 100,000 levels into the
# 8 MiB child stack and decoded them (3.15), so the depth must overflow 8 MiB on every frame size.
_DEEP = 1_000_000
_DEEP_LINE = '{"x":' + "[" * _DEEP + "]" * _DEEP + '}'


def _bounded_stack():
    """A preexec_fn giving the child an 8 MiB stack, or None where there is no rlimit (Windows).

    From Python 3.14 the stdlib decoder's depth limit is the thread's real stack, and the GitHub
    Linux and macOS runners run with an unlimited one: there a million levels decode, the explicit
    depth check refuses them instead, and the RecursionError branch of `_loads` is never reached
    while the test passes either way. The child's stack is sized from the rlimit at exec.
    """
    if os.name != "posix":
        return None
    import resource  # noqa: PLC0415 - POSIX-only module

    def bound():
        hard = resource.getrlimit(resource.RLIMIT_STACK)[1]
        soft = _CHILD_STACK if hard == resource.RLIM_INFINITY else min(_CHILD_STACK, hard)
        resource.setrlimit(resource.RLIMIT_STACK, (soft, hard))
    return bound


def test_a_bounded_child_stack_makes_the_stdlib_decoder_raise_recursionerror(tmp_path):
    """The premise of the deep-nesting test below, checked on this runner: without it that test
    exercises the depth check twice and the RecursionError branch never."""
    p = tmp_path / "deep.json"
    p.write_text(_DEEP_LINE, encoding="utf-8")
    probe = ("import json, sys\ntry:\n    json.loads(open(sys.argv[1], encoding='utf-8').read())\n"
             "except RecursionError:\n    print('RecursionError')\nelse:\n    print('decoded')\n")
    out = subprocess.run([sys.executable, "-c", probe, str(p)], capture_output=True, text=True,
                         preexec_fn=_bounded_stack())
    assert out.stdout.strip() == "RecursionError", (out.stdout, out.stderr)


@pytest.mark.parametrize("backend", ["stdlib", "pydantic_core"])
def test_a_non_standard_constant_is_unparseable_and_its_string_prints_bare(tmp_path, backend):
    # NaN and Infinity are not JSON. pydantic-core refuses them; the stdlib accepted them, so the same
    # line parsed or not depending on what was installed, and the string "NaN" printed quoted on
    # one backend and bare on the other.
    p = tmp_path / "c.jsonl"
    p.write_text('{"x":NaN}\n{"x":"NaN"}\n{"x":-Infinity}\n{"x":"Infinity"}\n',
                 encoding="utf-8")
    proc = _run_backend(backend, [str(p), "--field", "x"])
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.decode("utf-8").splitlines() == ["NaN", "Infinity"]
    assert b"2 unparseable line(s)" in proc.stderr


@pytest.mark.parametrize("backend", ["stdlib", "pydantic_core"])
def test_absurdly_deep_nesting_is_an_unparseable_line_not_a_traceback(tmp_path, backend):
    p = tmp_path / "deep.jsonl"
    p.write_text(_DEEP_LINE + '\n{"x":"ok"}\n', encoding="utf-8")
    for extra in ([], ["--count"]):
        proc = _run_backend(backend, [str(p), "--field", "x", *extra], preexec_fn=_bounded_stack())
        assert proc.returncode == 0, proc.stderr
        assert b"Traceback" not in proc.stderr
        assert proc.stdout.decode("utf-8").split()[-1] == "ok"
        assert b"1 unparseable line(s)" in proc.stderr


@pytest.mark.parametrize("backend", ["stdlib", "pydantic_core"])
@pytest.mark.parametrize(("depth", "readable"), [(500, True), (1024, False)])
def test_nesting_past_1024_levels_is_unparseable_on_both_backends(tmp_path, backend, depth, readable):
    """Past 1024 levels is refused, counting the record's own object: 1024 lists inside
    `{"x": ...}` do not parse. The stdlib must refuse them too on every interpreter - CPython 3.14
    reads 100,000 levels and then dies serialising them. The readable control sits at a depth
    every interpreter reads: before 3.12 the stdlib decoder stops near the recursion limit of
    1000. 500 levels is past pydantic-core's own ~200, so that arm reads it through the stdlib."""
    p = tmp_path / "depth.jsonl"
    p.write_text('{"x":' + "[" * depth + "]" * depth + '}\n{"x":"ok"}\n', encoding="utf-8")
    proc = _run_backend(backend, [str(p), "--field", "x", "--count"])
    assert proc.returncode == 0, proc.stderr
    assert (b"1 unparseable line(s)" in proc.stderr) is not readable


# --- a path that exists but is not a regular file (a pipe from <(...)) is read -------------------

@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="named pipes need os.mkfifo (POSIX)")
@pytest.mark.parametrize("extra", [[], ["--count"]])
def test_a_named_pipe_is_read_not_reported_missing(tmp_path, capsys, extra):
    fifo = tmp_path / "pipe"
    os.mkfifo(fifo)

    def feed():
        with open(fifo, "w", encoding="utf-8") as handle:
            handle.write(_mk([{"v": "a"}, {"v": "b"}]))

    writer = threading.Thread(target=feed, daemon=True)
    writer.start()
    rc = J.main([str(fifo), "--field", "v", *extra])
    if writer.is_alive():                                # nothing opened the pipe: release the writer
        os.close(os.open(fifo, os.O_RDONLY | os.O_NONBLOCK))
    writer.join(timeout=10)
    cap = capsys.readouterr()
    assert rc == 0, cap.err
    assert "no such file" not in cap.err
    assert sorted(cap.out.split()) == (["1", "1", "a", "b"] if extra else ["a", "b"])


# --- exit codes: 0 matched, 1 matched nothing, 2 could not answer --------------------------------

def test_a_filter_that_matches_nothing_exits_1(tmp_path, capsys):
    p = _write(tmp_path, "a.jsonl", [{"type": "user", "v": "a"}])
    rc = J.main([str(p), "--type", "assistant"])
    assert rc == 1 and capsys.readouterr().out == ""


def test_a_filter_that_matches_exits_0(tmp_path, capsys):
    p = _write(tmp_path, "a.jsonl", [{"type": "user", "v": "a"}])
    assert J.main([str(p), "--type", "user", "--field", "v"]) == 0
    assert capsys.readouterr().out.split() == ["a"]


def test_a_tally_that_counts_nothing_exits_1(tmp_path, capsys):
    p = _write(tmp_path, "a.jsonl", [{"other": 1}])
    rc = J.main([str(p), "--field", "v", "--count"])
    assert rc == 1 and capsys.readouterr().out == ""


def test_stdin_with_no_match_exits_1_and_with_a_match_exits_0():
    data = _mk([{"type": "user"}]).encode("utf-8")
    assert _run(["--type", "assistant"], stdin=data).returncode == 1
    assert _run(["--type", "user"], stdin=data).returncode == 0


@pytest.mark.skipif(sys.platform == "win32" or getattr(os, "geteuid", lambda: 1)() == 0,
                    reason="needs POSIX mode bits and a non-root user to make a file unreadable")
@pytest.mark.parametrize("count", [False, True])
def test_a_named_file_that_cannot_be_opened_fails_the_run_beside_a_good_one(tmp_path, capsys, count):
    good = _write(tmp_path, "a.jsonl", [{"m": "opus"}])
    bad = _write(tmp_path, "b.jsonl", [{"m": "haiku"}])
    bad.chmod(0)
    try:
        rc = J.main([str(good), str(bad), "--field", "m", *(["--count"] if count else [])])
    finally:
        bad.chmod(0o644)
    cap = capsys.readouterr()
    assert rc == 2 and "opus" in cap.out and "b.jsonl" in cap.err


def test_an_internal_crash_exits_2_not_1(tmp_path, capsys, monkeypatch):
    def explode(*_a, **_k):
        raise RuntimeError("kaboom")

    # The process boundary is under test, so the crash is injected at the one call main makes.
    monkeypatch.setattr(J, "scan_corpus", explode)
    rc = J.main([str(_write(tmp_path, "a.jsonl", [{"v": 1}])), "--field", "v", "--count"])
    assert rc == 2 and "internal error" in capsys.readouterr().err


# --- --raw prints strings bare (jq -r), list mode only --------------------------------------------

def test_raw_prints_json_looking_strings_bare(tmp_path, capsys):
    p = _write(tmp_path, "t.jsonl", TYPES)
    assert J.main([str(p), "--field", "v", "--raw"]) == 0
    assert capsys.readouterr().out.splitlines() == ["1", "1", "true", "true", "null"]


def test_default_output_keeps_json_looking_strings_quoted(tmp_path, capsys):
    p = _write(tmp_path, "t.jsonl", TYPES)
    assert J.main([str(p), "--field", "v"]) == 0
    assert capsys.readouterr().out.splitlines() == ['"1"', "1", '"true"', "true", "null"]


def test_raw_leaves_non_strings_as_json(tmp_path, capsys):
    p = _write(tmp_path, "t.jsonl", [{"v": {"a": "b"}}, {"v": "plain text"}])
    assert J.main([str(p), "--field", "v", "--raw"]) == 0
    first, second = capsys.readouterr().out.splitlines()
    assert json.loads(first) == {"a": "b"} and second == "plain text"


def test_raw_with_count_is_a_usage_error(tmp_path, capsys):
    p = _write(tmp_path, "t.jsonl", TYPES)
    assert J.main([str(p), "--field", "v", "--count", "--raw"]) == 2
    assert "--raw" in capsys.readouterr().err


# --- stdin streams: peak memory does not grow with the size of the piped input --------------------

def _jsonl_file(path, megabytes):
    """`megabytes` of ~1 KB records whose `type` is "x", written in pieces so the writer stays small."""
    line = json.dumps({"type": "x", "pad": "a" * 1000}) + "\n"
    per_mb = (1 << 20) // len(line)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        for _ in range(megabytes):
            fh.write(line * per_mb)
    return path


def _peak_rss_on_stdin(args, stdin_path):
    """(peak RSS in bytes, exit code) of the script reading `stdin_path` on its stdin."""
    with open(stdin_path, "rb") as fh:
        proc = subprocess.Popen([sys.executable, str(SCRIPT), *args], stdin=fh,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    _pid, status, usage = os.wait4(proc.pid, 0)
    proc.returncode = os.waitstatus_to_exitcode(status)
    scale = 1 if sys.platform == "darwin" else 1024          # macOS reports bytes, Linux KiB
    return usage.ru_maxrss * scale, proc.returncode


@pytest.mark.skipif(not hasattr(os, "wait4"), reason="os.wait4 rusage is POSIX only")
@pytest.mark.parametrize("mode", [["--field", "type"], ["--field", "type", "--count"]])
def test_stdin_peak_memory_does_not_grow_with_the_input(tmp_path, mode):
    """8x the piped bytes must not cost 8x the memory: the file path streams, so stdin must too."""
    small = _jsonl_file(tmp_path / "small.jsonl", 8)
    large = _jsonl_file(tmp_path / "large.jsonl", 64)
    rss_small, rc_small = _peak_rss_on_stdin(mode, small)
    rss_large, rc_large = _peak_rss_on_stdin(mode, large)
    assert (rc_small, rc_large) == (0, 0)
    growth = rss_large - rss_small
    assert growth < 16 * (1 << 20), f"peak RSS grew {growth >> 20} MB for 56 MB more stdin"
