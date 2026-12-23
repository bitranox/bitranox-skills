"""A gate runner must report the REAL exit status, never the status of a pipe element."""

import contextlib
import os
import re
import shlex
import subprocess
import sys
import tempfile
import threading
import time
import tracemalloc
from pathlib import Path

import pytest

import gate

# The suite used to reach for `true`, `false`, `env` and `touch` as throwaway gate commands.
# None of them exists on Windows - they came from Git-for-Windows' usr/bin, which is on the
# CI runner's PATH but not on a plain Windows install, so those tests passed on CI while
# failing on a real user's machine: the environment, not the subject, decided the verdict.
# These stand-ins run the interpreter already running the suite, so they exist everywhere.
OK_ARGV = [sys.executable, "-c", ""]
FAIL_ARGV = [sys.executable, "-c", "raise SystemExit(1)"]

def quoted(*argv):
    """One command string that gate's splitter parses back to exactly `argv`, on either platform.

    NOT shlex.quote on Windows. It single-quotes, and a Windows command line has no such thing:
    CommandLineToArgvW reads a single quote as an ordinary character, so the path would arrive
    with quotes glued on and split at its spaces anyway. list2cmdline is that parser's inverse,
    which is exactly what this needs to be.
    """
    if os.name == "nt":
        return subprocess.list2cmdline(list(argv))
    return " ".join(shlex.quote(a) for a in argv)


# ...and the same two as ONE shell-quoted string, for the --gate route.
OK = quoted(sys.executable, "-c", "")
FAIL = quoted(sys.executable, "-c", "raise SystemExit(1)")


def write_exit_zero_script(path_without_suffix):
    """Create a directly-executable do-nothing script, named with a SPACE, and return its path.

    A `#!/bin/sh` file is not executable on Windows (WinError 193: not a valid Win32
    application), but the subject under test - that a lone `--` positional is never re-split -
    matters MOST there, since a path with a space in it is the norm on Windows rather than the
    exception. So the script's form follows the platform while the test's subject does not.
    """
    if os.name == "nt":
        script = path_without_suffix.with_suffix(".cmd")
        script.write_text("@exit /b 0\r\n", encoding="utf-8")
        return script
    script = path_without_suffix.with_suffix(".sh")
    script.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    script.chmod(0o755)
    return script


def test_a_failing_gate_is_failed_even_when_its_output_looks_successful(tmp_path):
    """The whole point. `cargo test | grep "test result"` exits with grep's status, so a red
    gate whose log still contains a green-looking line reads as success and the `&&` fires.
    """
    log = tmp_path / "g.log"
    rep = gate.run_gates(
        [("fake", [sys.executable, "-c", "print('test result: ok. 5 passed'); raise SystemExit(1)"])],
        log,
        summary=r"test result",
    )
    assert rep.ok is False
    assert rep.results[0].returncode == 1
    assert "test result: ok. 5 passed" in rep.results[0].summary_lines[0]


def test_a_passing_gate_is_ok_and_its_summary_line_is_extracted(tmp_path):
    log = tmp_path / "g.log"
    rep = gate.run_gates(
        [("ok", [sys.executable, "-c", "print('test result: ok. 3 passed')"])],
        log,
        summary=r"test result",
    )
    assert rep.ok is True
    assert rep.results[0].returncode == 0
    assert rep.results[0].summary_lines == ["test result: ok. 3 passed"]


def test_every_gate_runs_and_one_red_fails_the_whole_report(tmp_path):
    log = tmp_path / "g.log"
    rep = gate.run_gates(
        [
            ("first", [sys.executable, "-c", "print('a')"]),
            ("second", [sys.executable, "-c", "raise SystemExit(3)"]),
        ],
        log,
    )
    assert rep.ok is False
    assert [r.returncode for r in rep.results] == [0, 3]


def test_a_pinned_log_marks_each_run_and_the_second_report_says_so(tmp_path):
    log = tmp_path / "g.log"
    gates = [("ok", [sys.executable, "-c", "pass"])]
    first = gate.run_gates(gates, log)
    assert "holds earlier runs" not in gate.format_report(first, log)
    second = gate.run_gates(gates, log)
    assert log.read_text(encoding="utf-8").count(gate.RUN_MARKER) == 2
    assert "holds earlier runs" in gate.format_report(second, log)


def test_the_log_keeps_every_gates_output_for_later_reading(tmp_path):
    log = tmp_path / "g.log"
    gate.run_gates([("one", [sys.executable, "-c", "print('HELLO-FROM-GATE')"])], log)
    assert "HELLO-FROM-GATE" in log.read_text(encoding="utf-8")


def test_a_missing_executable_is_a_failure_not_a_crash(tmp_path):
    log = tmp_path / "g.log"
    rep = gate.run_gates([("nope", ["definitely-not-a-real-binary-xyz"])], log)
    assert rep.ok is False
    assert rep.results[0].returncode != 0


def test_a_gate_wrapped_in_env_is_not_named_env(tmp_path):
    """Found in use: `--gate "env -u VIRTUAL_ENV uv run pytest"` reported as [PASS] env.

    argv[0] is a wrapper (env/uv/xargs/timeout) far more often than it is the thing under
    test, so a report keyed on it says nothing about which gate ran.
    """
    name, argv = gate.gate_spec("env -u VIRTUAL_ENV uv run --extra dev pytest -q")
    assert name != "env"
    assert "pytest" in name


def test_an_explicit_name_wins(tmp_path):
    """The documented, working form: a single-word label before '='."""
    name, argv = gate.gate_spec("unit=cargo test -p net_tap --lib")
    assert name == "unit"
    assert argv[0] == "cargo"


def test_a_plain_command_keeps_a_readable_name(tmp_path):
    name, argv = gate.gate_spec("cargo test -p net_tap --lib")
    assert name.startswith("cargo test")
    assert argv[:2] == ["cargo", "test"]


def test_a_multiword_head_before_equals_is_never_treated_as_a_label(tmp_path):
    """Found in use (2026-07-28): `env -u VIRTUAL_ENV BMK_PYTHON_CMD=/path/.venv/bin/python
    make test` carries a genuine env-assignment ('BMK_PYTHON_CMD=...') inside an env-wrapped
    command. Partitioning on that first '=' gives head "env -u VIRTUAL_ENV BMK_PYTHON_CMD" -
    non-empty, no leading '-', no '/', so the old guard accepted it as the LABEL and left
    "/path/.venv/bin/python make test" as the gate. The interpreter then tried to open a file
    literally named "make" and died - reported as a genuine-looking FAIL for what was really a
    parsing mistake, exactly the misattribution this tool exists to prevent.

    A real label is one word ("unit", "lint"); a multi-word head is the START of a command,
    never a name, so the whole spec must be kept and run verbatim as argv.
    """
    spec = "env -u VIRTUAL_ENV BMK_PYTHON_CMD=/path/to/.venv/bin/python make test"
    name, argv = gate.gate_spec(spec)
    assert argv == ["env", "-u", "VIRTUAL_ENV", "BMK_PYTHON_CMD=/path/to/.venv/bin/python", "make", "test"]
    assert name != "env -u VIRTUAL_ENV BMK_PYTHON_CMD"


@pytest.mark.skipif(
    os.name == "nt",
    reason="the SUBJECT is a real POSIX `env` binary applying VAR=value itself with no shell; "
           "Windows has no such program, so there is nothing to run the assignment through. "
           "The portable half of this - that gate_spec never carves a label out of a command "
           "carrying its own '=' - is asserted on argv shape by "
           "test_a_multiword_head_before_equals_is_never_treated_as_a_label, which runs "
           "everywhere.",
)
def test_an_env_wrapped_assignment_actually_runs_and_sees_its_value(tmp_path):
    """End-to-end proof, not just argv shape: run the mis-split-prone form through a real
    `env` binary (no shell) and confirm the assignment reaches the child process untouched -
    i.e. gate_spec never carved a label out of the command, and no shell was needed for `env`
    to apply MARKER itself.
    """
    log = tmp_path / "g.log"
    spec = (
        f'env MARKER=hello {sys.executable} -c '
        '"import os, sys; sys.exit(0 if os.environ.get(\'MARKER\') == \'hello\' else 1)"'
    )
    name, argv = gate.gate_spec(spec)
    rep = gate.run_gates([(name, argv)], log)
    assert rep.ok is True, log.read_text(encoding="utf-8")


def test_a_gate_string_naming_the_real_interpreter_actually_runs_it(tmp_path):
    r"""The realistic Windows case, and the one that was broken: an interpreter path holds
    backslashes and usually a space (C:\Program Files\...). gate_spec shlex-split it in POSIX
    mode, where a backslash is an ESCAPE, so the path came apart into 'C:Program' +
    'FilesPythonpython.exe', the gate ran a binary that does not exist and reported rc=127 -
    a FALSE RED for a command that passes, which is the misattribution this tool exists to
    prevent. Portable on purpose: on POSIX it is a plain regression guard.
    """
    log = tmp_path / "g.log"
    name, argv = gate.gate_spec(OK)
    assert argv[0] == sys.executable, "the interpreter path did not survive splitting"
    rep = gate.run_gates([(name, argv)], log)
    assert rep.ok is True, log.read_text(encoding="utf-8")


@pytest.mark.skipif(os.name != "nt", reason="describes how a backslash is read ON Windows, "
                                            "where it is a path separator and not an escape")
def test_on_windows_a_backslash_is_a_path_separator_not_an_escape():
    r"""The unquoted form a Windows user actually types. Nobody doubles a backslash there, so
    escape processing must be off or every bare path silently loses its separators."""
    assert gate.split_command(r"C:\Tools\py.exe -c print(1)") == [r"C:\Tools\py.exe", "-c", "print(1)"]


@pytest.mark.skipif(os.name == "nt", reason="asserts the POSIX escape semantics callers rely "
                                            "on there, which Windows deliberately does not share")
def test_on_posix_a_backslash_still_escapes():
    """The Windows fix must not quietly change POSIX behaviour: a backslash-escaped space
    still joins one argument here."""
    assert gate.split_command(r"esc\ aped x") == ["esc aped", "x"]


def test_a_flag_looking_head_is_never_split_into_a_label(tmp_path):
    """Guard: a leading '-' before '=' is an option (`--flag=value`), never a label. A bare
    `name != "<head>"` passes for nearly any wrong return value too (e.g. an empty name with
    a mangled argv), so assert the actual argv stays the whole spec, unsplit."""
    name, argv = gate.gate_spec("--flag=value")
    assert name != "--flag"
    assert argv == ["--flag=value"]
    assert name == "--flag=value"


def test_a_path_looking_head_is_never_split_into_a_label(tmp_path):
    """Guard: a '/' before '=' means the head is a path, never a label."""
    name, argv = gate.gate_spec("path/to/bin=arg")
    assert name != "path/to/bin"
    assert argv == ["path/to/bin=arg"]
    assert name == "path/to/bin=arg"


class TestFollowUpAndArgParsing:
    """Both bugs here were hit in real use on 2026-07-27, one masking the other."""

    def test_a_compound_follow_up_runs_every_command(self, tmp_path):
        """`--then "git add X && git commit"` must run BOTH, not hand git a literal '&&'.

        shlex.split turns the operator into an argv element, so git received `&&` as a
        pathspec and the commit never ran while the tool reported the follow-up's status.
        A follow-up is the user's own command, so it is the one place a shell is correct -
        the tool's guarantee is that the GATE's status is never masked, not that the
        follow-up avoids a shell.
        """
        a, b = tmp_path / "a", tmp_path / "b"
        rc = gate.main([
            "--gate", OK, "--log", str(tmp_path / "g.log"),
            "--then", f"echo one > {a} && echo two > {b}",
        ])
        assert rc == 0
        # Redirection is pure shell: with no shell, echo prints the whole rest of the line
        # as text and neither file appears. `touch A && touch B` is NOT a valid probe here -
        # touch takes many operands, so it creates a file literally named "&&" and passes
        # while the bug is still present.
        assert a.exists() and b.exists(), "a compound follow-up must run every command"
        assert not (tmp_path / "&&").exists(), "the shell operator leaked through as an argument"

    def test_a_red_gate_still_blocks_a_compound_follow_up(self, tmp_path):
        a = tmp_path / "a"
        rc = gate.main([
            "--gate", FAIL, "--log", str(tmp_path / "g.log"),
            "--then", f"touch {a} && touch {a}-2",
        ])
        assert rc == 1
        assert not a.exists(), "a red gate must block the follow-up, compound or not"

    def test_a_bare_positional_gate_does_not_swallow_later_options(self, tmp_path):
        """argparse.REMAINDER ate `--then` and its value into one nonsense gate.

        It reported FAIL rc=127 naming the whole command line, which reads like a broken gate
        rather than the mis-parse it was. The quoted form must leave later options alone: the
        gate here is `false`, so the follow-up must be BLOCKED - which proves --then was
        parsed as an option rather than glued onto the gate.

        Do NOT write this probe as a gate that shells out to pytest: with the bug present it
        spawned a RECURSIVE pytest run and the suite hung instead of failing.
        """
        marker = tmp_path / "ran"
        rc = gate.main([FAIL, "--then", f"touch {marker}", "--log", str(tmp_path / "g.log")])
        assert rc == 1
        assert not marker.exists(), "--then was swallowed into the gate instead of parsed"

    def test_a_single_bare_positional_is_still_accepted_as_a_gate(self, tmp_path):
        rc = gate.main([OK, "--log", str(tmp_path / "g.log")])
        assert rc == 0

    def test_a_dashdash_positional_gate_is_named_by_its_command_not_by_argv0(self, tmp_path, capsys):
        """Review finding (2026-07-28): `-- <cmd ...>` named the gate `args.rest[0]`, so
        `-- env -u VIRTUAL_ENV make --version` reported `[FAIL] env (rc=2)` - the report names
        the wrapper, not the thing under test. gate_spec's docstring rejects naming by argv[0]
        for exactly this reason and the single-string route already obeys it; the two routes
        must derive the name the same way, or the module's own first Run: example lies."""
        argv = [*OK_ARGV, "a-trailing-token"]
        rc = gate.main(["--log", str(tmp_path / "g.log"), "--", *argv])
        assert rc == 0
        out = capsys.readouterr().out
        # The end-to-end half asserts only that main labels the gate through derived_name.
        # It deliberately does NOT assert "argv[0] is absent": derived_name truncates at
        # _NAME_WIDTH, and on a machine where the interpreter path happens to be that long the
        # truncated name IS argv[0], so such an assertion would turn on the length of a path
        # rather than on the rule. The rule itself is pinned deterministically below.
        assert f"[PASS] {gate.derived_name(argv)} (rc=" in out

    def test_the_derived_name_is_the_whole_command_never_argv0(self):
        """The rule the report line depends on, pinned where no path length can reach it:
        `-- env -u VIRTUAL_ENV make --version` reported "[FAIL] env (rc=2)", naming the wrapper
        instead of the thing under test."""
        assert gate.derived_name(["env", "-u", "VIRTUAL_ENV", "make"]) == "env -u VIRTUAL_ENV make"
        assert gate.derived_name(["env", "-u", "VIRTUAL_ENV", "make"]) != "env"

    def test_a_dashdash_positional_token_holding_a_space_is_not_re_split(self, tmp_path, capsys):
        """Review finding (2026-07-28, round 4): `-- <cmd ...>` positionals are already real argv
        tokens, but a LONE one was handed back to shlex.split, so a path with a space in it
        (`-- '/path/my gate.sh'`) came apart into '/path/my' + 'gate.sh' and ran as '/path' -
        `[FAIL] /path (rc=127)`, a FALSE RED for a script that exits 0. That is the
        misattribution this whole tool exists to prevent, produced by the tool itself."""
        script = write_exit_zero_script(tmp_path / "my gate")
        rc = gate.main(["--log", str(tmp_path / "g.log"), "--", str(script)])
        assert rc == 0, capsys.readouterr().out
        assert "[PASS]" in capsys.readouterr().out

    def test_a_dashdash_gates_verdict_does_not_change_when_an_argument_is_added(self, tmp_path, capsys):
        """The finding's sharpest form: the SAME script passed or failed depending on whether a
        second, unrelated token followed it, because one positional took the shlex route and two
        took the argv route. A verdict must never turn on an argument the gate ignores."""
        script = write_exit_zero_script(tmp_path / "my gate")
        alone = gate.main(["--log", str(tmp_path / "g.log"), "--", str(script)])
        capsys.readouterr()
        with_arg = gate.main(["--log", str(tmp_path / "g.log"), "--", str(script), "ignored-arg"])
        capsys.readouterr()
        assert alone == with_arg == 0

    def test_both_ways_of_writing_one_command_derive_the_same_name(self, tmp_path):
        """derived_name's docstring claims the two routes cannot label the same command two ways.
        The re-split made that false in the other direction too: pin it as an assertion."""
        spec = "/opt/bin/run gate --verbose"
        from_string, argv_from_string = gate.gate_spec(spec)
        from_tokens = gate.derived_name(argv_from_string)
        assert from_string == from_tokens

    def test_a_dashdash_positional_gate_can_still_be_named_explicitly(self, tmp_path, capsys):
        """The derived name is only the default; --name still wins for the positional route."""
        rc = gate.main(["--name", "unit tests", "--log", str(tmp_path / "g.log"),
                        "--", *OK_ARGV])
        assert rc == 0
        assert "[PASS] unit tests" in capsys.readouterr().out


class TestExplicitNameOption:
    """Found in use (2026-07-28): the single-word-label rule in gate_spec (see
    test_a_multiword_head_before_equals_is_never_treated_as_a_label) is correct and must stay -
    a multi-word head before '=' is syntactically identical to an env-assignment command
    prefix, and defaulting to 'it is a command' is the safe direction. But that narrowing took
    away the only way to give a gate a label with spaces, with no replacement, and a spec that
    used to work (`unit tests=cargo test -p net_tap --lib`) now mis-splits into a broken argv
    and reports a FALSE RED - exactly the misattribution this tool exists to prevent, just
    moved to a different spec shape. --name is the replacement: it never touches the command
    string at all, so it cannot mis-split anything.
    """

    def test_name_option_gives_a_multiword_label_without_mangling_the_command(self, tmp_path, capsys):
        log = tmp_path / "g.log"
        rc = gate.main([
            "--gate", f'{sys.executable} -c "print(1)"',
            "--name", "unit tests",
            "--log", str(log),
        ])
        assert rc == 0
        out = capsys.readouterr().out
        assert "unit tests" in out
        assert "[PASS] unit tests" in out

    def test_name_option_pairs_positionally_with_multiple_gates(self, tmp_path, capsys):
        log = tmp_path / "g.log"
        rc = gate.main([
            "--gate", OK, "--name", "first gate",
            "--gate", OK, "--name", "second gate",
            "--log", str(log),
        ])
        assert rc == 0
        out = capsys.readouterr().out
        assert "[PASS] first gate" in out
        assert "[PASS] second gate" in out

    def test_more_names_than_gates_is_a_usage_error_not_a_silent_mismatch(self, tmp_path, capsys):
        """A stray extra --name would otherwise pair with nothing and hide a mismatch; fail
        loudly (a usage error) instead of mislabeling a gate.

        Asserting a bare SystemExit was not a regression test: it passed against the pre-fix
        code for the wrong reason (argparse rejecting an option it did not know, also exit 2),
        so it could not tell a working guard from a missing one. Pin the exit CODE (2, the
        argparse usage-error convention, distinct from 1 = a red gate) and the message.
        """
        with pytest.raises(SystemExit) as exc:
            gate.main([
                "--gate", OK, "--name", "one", "--name", "two",
                "--log", str(tmp_path / "g.log"),
            ])
        assert exc.value.code == 2
        assert "more --name than --gate" in capsys.readouterr().err

    def test_a_name_labels_the_gate_written_before_it_not_the_first_one(self, tmp_path, capsys):
        """Regression (2026-07-28, review round 2): argparse keeps --gate and --name in two
        INDEPENDENT lists, so the order they were written in is lost. Pairing them by list
        index made `--gate true --gate false --name smoke` label the FIRST gate 'smoke' - the
        label ends up on a gate the user never named, and on the gate with the opposite result.
        Mislabeling a result is precisely the failure mode this tool exists to prevent.
        """
        rc = gate.main([
            "--gate", OK,
            "--gate", FAIL, "--name", "smoke",
            "--log", str(tmp_path / "g.log"),
        ])
        assert rc == 1                                     # the second gate is red
        out = capsys.readouterr().out
        assert "[FAIL] smoke" in out, "the name belongs to the gate it was written after"
        assert "[PASS] smoke" not in out, "the name landed on the wrong gate"
        assert f"[PASS] {gate.gate_spec(OK)[0]}" in out, "the unnamed gate keeps its derived name"

    def test_fewer_names_than_gates_leaves_the_later_gates_with_their_derived_name(self, tmp_path, capsys):
        """A name is optional per gate; the gates after the last named one are not shifted or
        left blank, they simply keep the name derived from their command."""
        rc = gate.main([
            "--gate", OK, "--name", "first gate",
            "--gate", OK,
            "--log", str(tmp_path / "g.log"),
        ])
        assert rc == 0
        out = capsys.readouterr().out
        assert "[PASS] first gate" in out
        assert f"[PASS] {gate.gate_spec(OK)[0]}" in out

    def test_a_name_written_before_any_gate_is_a_usage_error_with_an_accurate_message(self, tmp_path, capsys):
        """Written order is the whole rule, so a --name with no --gate in front of it has
        nothing to label. Say THAT, rather than counting names against gates (which would be a
        wrong description of this mistake)."""
        with pytest.raises(SystemExit) as exc:
            gate.main([
                "--name", "orphan", "--gate", OK,
                "--log", str(tmp_path / "g.log"),
            ])
        assert exc.value.code == 2
        err = capsys.readouterr().err
        assert "AFTER" in err
        assert "more --name than --gate" not in err, "that would misdescribe the mistake"

    def test_a_positional_gate_can_be_labeled_by_a_name(self, tmp_path, capsys):
        """Found in use (2026-07-28): `gate.py --name "unit tests" -- true` exited 2 claiming
        more names than gates, although a gate WAS given - the positional form was simply not
        counted. With exactly one gate and one name there is nothing to pair ambiguously, so
        the name applies."""
        rc = gate.main(["--name", "unit tests", "--log", str(tmp_path / "g.log"), "--", *OK_ARGV])
        assert rc == 0
        assert "[PASS] unit tests" in capsys.readouterr().out

    def test_a_single_quoted_positional_gate_can_be_labeled_by_a_name(self, tmp_path, capsys):
        rc = gate.main(["--name", "unit tests", "--log", str(tmp_path / "g.log"), OK])
        assert rc == 0
        assert "[PASS] unit tests" in capsys.readouterr().out

    def test_two_names_for_one_positional_gate_is_still_a_usage_error(self, tmp_path, capsys):
        with pytest.raises(SystemExit) as exc:
            gate.main(["--name", "one", "--name", "two", "--log", str(tmp_path / "g.log"), OK])
        assert exc.value.code == 2
        assert "more --name than --gate" in capsys.readouterr().err

    def test_a_name_before_a_gate_option_is_rejected_even_with_a_positional_gate(self, tmp_path, capsys):
        """The one shape that IS ambiguous: with both a --gate and a positional gate present, a
        leading --name could plausibly mean either, so it is refused rather than guessed."""
        with pytest.raises(SystemExit) as exc:
            gate.main(["--name", "which one", "--gate", OK,
                       "--log", str(tmp_path / "g.log"), "--", *OK_ARGV])
        assert exc.value.code == 2
        assert "AFTER" in capsys.readouterr().err

    def test_an_empty_name_is_rejected_instead_of_occupying_a_pairing_slot(self, tmp_path, capsys):
        """Review finding (2026-07-28): `--name ""` was stored as the gate's name, then dropped
        again at report time by `explicit or derived`, so it labeled nothing while still filling
        the gate's one pairing slot. A following --name then failed with 'more --name than
        --gate' although exactly one effective name had been given - a message describing a
        mistake the user did not make. An empty label can never be useful, so it is refused at
        the point it is written, with a message that says so."""
        with pytest.raises(SystemExit) as exc:
            gate.main(["--gate", OK, "--name", "", "--log", str(tmp_path / "g.log")])
        assert exc.value.code == 2
        err = capsys.readouterr().err
        assert "empty" in err
        assert "more --name than --gate" not in err, "that would misdescribe the mistake"

    def test_an_empty_name_followed_by_a_real_one_reports_the_empty_name_not_a_count(self, tmp_path, capsys):
        with pytest.raises(SystemExit) as exc:
            gate.main(["--gate", OK, "--name", "", "--name", "y", "--log", str(tmp_path / "g.log")])
        assert exc.value.code == 2
        assert "empty" in capsys.readouterr().err

    def test_a_whitespace_only_name_is_rejected_too(self, tmp_path, capsys):
        """A blank label prints as a nameless gate, which is the same unreadable report."""
        with pytest.raises(SystemExit) as exc:
            gate.main(["--gate", OK, "--name", "   ", "--log", str(tmp_path / "g.log")])
        assert exc.value.code == 2
        assert "empty" in capsys.readouterr().err

    def test_gate_help_states_that_an_empty_name_is_rejected(self, capsys):
        with pytest.raises(SystemExit):
            gate.main(["--help"])
        flat = " ".join(capsys.readouterr().out.split())
        assert "empty" in flat

    def test_gate_help_documents_the_name_equals_command_form_and_its_constraint(self, capsys):
        """Before this fix, --help never mentioned the label form at all - only the module
        docstring did, which a user running --help never sees."""
        with pytest.raises(SystemExit):
            gate.main(["--help"])
        out = capsys.readouterr().out
        assert "name=command" in out
        assert "--name" in out


def emit(text: str, code: int = 0):
    """A gate that prints `text` and exits `code` - a REAL subprocess, nothing stubbed.

    The count is read off a gate's own output, so the test has to produce that output the way a
    gate does. Handing the string straight to `observed_test_count` would skip the capture, the
    decoding and the stdout/stderr join that sit between a runner's line and the verdict, and
    those are where a count gets lost.
    """
    return [sys.executable, "-c", f"print({text!r}); raise SystemExit({code})"]


def log_path_in(report_text: str) -> str:
    """The path the report says it wrote to. That line is the ONLY pointer a reader is given."""
    for line in report_text.splitlines():
        if line.startswith("log: "):
            return line[len("log: "):].strip()
    raise AssertionError(f"no 'log:' line in report:\n{report_text}")


class TestThePerInvocationDefaultLog:
    """A fixed default log is SHARED, and gates APPEND to it.

    So two runs at once - parallel agents, two worktrees, one CI matrix - interleave into a
    single file, and whoever reads it back attributes the other run's lines to the run they just
    watched. Observed 2026-07-29: a PASS was read beside another worktree's log. Nothing in the
    report shows it, because the `log:` line names the same path either way. That is the same
    "a correct exit status still proves nothing" failure this tool exists to prevent, arriving
    through the log instead of through a pipe.
    """

    @pytest.fixture(autouse=True)
    def _default_log_into_tmp(self, tmp_path, monkeypatch):
        """Keep the suite from littering the real temp dir with a file per test.

        Patches tempfile's OWN `tempdir` global rather than anything in gate: mkstemp resolves
        the directory through `gettempdir()` at call time, so this steers the real code path
        instead of replacing it, and it is a seam that exists whichever version of gate.py is
        imported - a fixture that patched a name only the FIXED gate.py defines would make this
        class error in setup against the old one, which proves the symbol is absent and not that
        the behaviour is wrong.
        """
        monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))

    def test_two_default_paths_taken_in_one_process_are_different_files(self):
        """A 'per-invocation' default that hands back the same name twice is the shared default
        again under a new name. mkstemp also CREATES each one, so these are not merely two
        strings that differ: neither run can be given a name the other already holds."""
        first, second = gate.default_log_path(), gate.default_log_path()
        assert first != second

    def test_two_runs_that_pass_no_log_option_report_two_different_paths(self, capsys):
        first_rc = gate.main(["--gate", OK])
        first = log_path_in(capsys.readouterr().out)
        second_rc = gate.main(["--gate", OK])
        second = log_path_in(capsys.readouterr().out)
        assert first_rc == 0 and second_rc == 0
        assert first != second

    def test_one_runs_log_does_not_hold_another_runs_output(self, capsys):
        """The defect itself rather than the path it hides behind.

        Asserted against the LOG FILE on purpose. `--summary` is extracted from the gate's own
        captured stdout and never reads the log, so a summary-based version of this test passes
        even against the shared default and would prove nothing - the first assertion below is
        the premise check that keeps this one honest.
        """
        gate.main(["--gate", quoted(*emit("MARKER-FROM-RUN-A"))])
        first_log = Path(log_path_in(capsys.readouterr().out))
        gate.main(["--gate", quoted(*emit("run B says nothing of interest"))])
        second_log = Path(log_path_in(capsys.readouterr().out))
        assert "MARKER-FROM-RUN-A" in first_log.read_text(encoding="utf-8"), \
            "premise: run A's output really did reach run A's log"
        assert "MARKER-FROM-RUN-A" not in second_log.read_text(encoding="utf-8"), \
            "run B's log holds run A's output, so a reader cannot tell whose result it is"


def test_an_explicit_log_option_still_pins_the_path(tmp_path, capsys):
    """Control: `--log` is how a caller reads the log afterwards, so it has to survive the
    change of default. Deliberately OUTSIDE TestThePerInvocationDefaultLog: a control belongs
    where no fixture of the thing under test can decide whether it runs."""
    wanted = tmp_path / "mine.log"
    rc = gate.main(["--gate", OK, "--log", str(wanted)])
    assert rc == 0
    assert log_path_in(capsys.readouterr().out) == str(wanted)
    assert wanted.exists()


def test_the_default_log_path_is_absolute():
    r"""'/tmp/gate.log' is DRIVE-RELATIVE on Windows, not absolute: Path reads it as
    \tmp\gate.log, so the log landed on whichever drive happened to be current and the
    'log: ...' line named a path the user could not open. Carried over from the fixed-path
    era - the default moved, and this property has to move with it."""
    assert Path(gate.default_log_path()).is_absolute()


class TestAZeroTestGateIsRefused:
    """A filter that matches NOTHING exits 0.

    `pytest -k <typo>` and `cargo test <prefix no test starts with>` each run zero tests and
    return success, so the status reports green about work that never happened - and a renamed
    or moved test quietly turns a gate into a no-op that keeps passing forever after.
    """

    def test_a_cargo_run_that_matched_no_test_is_refused_though_it_exited_zero(self, tmp_path):
        rep = gate.run_gates([("unit", emit("running 0 tests"))], tmp_path / "g.log")
        assert rep.results[0].returncode == 0, "the premise: the gate itself did succeed"
        assert rep.results[0].test_count == 0
        assert rep.ok is False

    def test_a_pytest_filter_that_deselected_everything_is_refused(self, tmp_path):
        """The number that must NOT be believed here is `collected`. On a total deselection it
        still reads 300, so anyone reading that alone calls the empty run a 300-test pass."""
        line = "collected 300 items / 300 deselected / 0 selected"
        rep = gate.run_gates([("unit", emit(line))], tmp_path / "g.log")
        assert rep.results[0].test_count == 0
        assert rep.ok is False

    def test_pytests_quiet_wording_for_an_empty_run_is_refused(self, tmp_path):
        """Under -q pytest prints no counts at all, only this sentence."""
        rep = gate.run_gates([("unit", emit("no tests ran in 0.01s"))], tmp_path / "g.log")
        assert rep.results[0].test_count == 0
        assert rep.ok is False

    def test_a_zero_test_gate_blocks_the_follow_up_and_exits_red(self, tmp_path):
        """End to end through main(): the `--then` is the thing that must not fire, since the
        whole tool exists so that a red state never gets pushed."""
        marker = tmp_path / "pushed"
        rc = gate.main(["--gate", quoted(*emit("running 0 tests")),
                        "--log", str(tmp_path / "g.log"), "--then", f"touch {marker}"])
        assert rc == 1
        assert not marker.exists(), "a gate that ran no tests let the follow-up fire"


class TestTheObservedCountIsReported:
    """A count nobody is shown cannot be sanity-checked, so it is printed for every recognised
    test run and not only for the zero that gets refused: a suite that HALVES is the next
    failure along, and the status stays green through all of it."""

    def test_the_count_appears_in_the_report_for_a_healthy_run(self, tmp_path):
        rep = gate.run_gates([("unit", emit("running 7 tests"))], tmp_path / "g.log")
        assert rep.results[0].test_count == 7
        assert rep.ok is True
        assert "7 tests" in gate.format_report(rep, tmp_path / "g.log")

    def test_a_refused_run_says_it_ran_zero_and_why(self, tmp_path):
        rep = gate.run_gates([("unit", emit("running 0 tests"))], tmp_path / "g.log")
        text = gate.format_report(rep, tmp_path / "g.log")
        assert "[FAIL]" in text
        assert "0 tests" in text

    def test_cargo_counts_sum_over_every_test_binary(self):
        """libtest prints one `running N tests` per BINARY. A workspace whose lib tests ran and
        whose integration binary matched nothing has still run tests, so these add up rather
        than the last line winning."""
        assert gate.observed_test_count("running 2 tests\nok\nrunning 3 tests\n") == 5

    def test_a_gate_that_is_not_a_test_runner_is_classified_as_having_no_count(self, tmp_path):
        """None and 0 are different answers: None is 'not a test run', judged on the exit status
        as before, while 0 is 'a test run that ran nothing'. Collapsing the two would fail every
        lint gate in every caller's pipeline."""
        rep = gate.run_gates([("lint", emit("All checks passed!"))], tmp_path / "g.log")
        assert rep.results[0].test_count is None


class TestNonTestGatesKeepPassing:
    """Controls for the over-reach this refusal could cause. Both pass BEFORE and after the
    change, which is what makes them controls rather than more of the same assertion."""

    def test_a_gate_that_is_not_a_test_runner_still_passes(self, tmp_path):
        rep = gate.run_gates([("lint", emit("All checks passed!"))], tmp_path / "g.log")
        assert rep.ok is True

    def test_a_linter_reporting_zero_errors_is_not_read_as_a_zero_test_run(self, tmp_path):
        """The false red a looser matcher would produce. `Found 0 errors.` is a linter
        SUCCEEDING, and a rule that counts any `0 <word>` as an empty test run turns every clean
        lint run into a gate failure."""
        rep = gate.run_gates([("lint", emit("Found 0 errors."))], tmp_path / "g.log")
        assert rep.ok is True


# ---- review fixes (rank-10 slice 2, group T3) ---------------------------------------------------


class TestANameAfterAPositionalGate:
    def test_a_name_written_after_a_positional_is_refused_when_a_gate_option_exists(self, tmp_path, capsys):
        """`--gate A <B> --name x` pinned x on A, the gate written BEFORE the positional."""
        with pytest.raises(SystemExit) as exc:
            gate.main(["--log", str(tmp_path / "g.log"), "--gate", FAIL, OK, "--name", "unit tests"])
        assert exc.value.code == 2
        assert "positional" in capsys.readouterr().err

    def test_an_abbreviated_name_option_after_the_positional_is_refused_too(self, tmp_path, capsys):
        with pytest.raises(SystemExit) as exc:
            gate.main(["--log", str(tmp_path / "g.log"), "--gate", FAIL, OK, "--nam", "unit tests"])
        assert exc.value.code == 2

    def test_a_name_after_its_own_gate_option_still_works_beside_a_positional(self, tmp_path, capsys):
        rc = gate.main(["--log", str(tmp_path / "g.log"), "--gate", OK, "--name", "first", OK])
        assert rc == 0
        assert "[PASS] first" in capsys.readouterr().out

    def test_the_value_taking_option_list_matches_the_parser(self, capsys):
        """The raw-argv walk skips each value-taking option's value; an option added to the
        parser but not to that list would make its value read as the positional gate."""
        with pytest.raises(SystemExit):
            gate.main(["--help"])
        declared = set(re.findall(r"(--[a-z-]+) [A-Z]+", capsys.readouterr().out))
        assert declared == set(gate._VALUED_OPTIONS)

    def test_a_name_after_a_lone_positional_labels_it(self, tmp_path, capsys):
        rc = gate.main(["--log", str(tmp_path / "g.log"), OK, "--name", "unit tests"])
        assert rc == 0
        assert "[PASS] unit tests" in capsys.readouterr().out


class TestMalformedInputIsAUsageError:
    @pytest.mark.parametrize("argv", [
        ["--gate", ""],
        pytest.param(["--gate", "pytest -k 'foo"], marks=pytest.mark.skipif(
            os.name == "nt", reason="CommandLineToArgvW accepts an unclosed quote; only shlex "
                                    "refuses one")),
        ["--summary", "(", "--gate", OK],
        [""],
    ])
    def test_exit_2_with_a_message_not_a_traceback(self, tmp_path, capsys, argv):
        with pytest.raises(SystemExit) as exc:
            gate.main(["--log", str(tmp_path / "g.log"), *argv])
        assert exc.value.code == 2
        err = capsys.readouterr().err
        assert ": error:" in err and "Traceback" not in err


class TestMoreZeroTestShapes:
    def test_a_go_run_whose_every_package_ran_nothing_is_refused(self, tmp_path):
        text = ("testing: warning: no tests to run\nPASS\n"
                "ok  \texample.com/x\t0.002s [no tests to run]")
        rep = gate.run_gates([("go", emit(text))], tmp_path / "g.log")
        assert rep.results[0].test_count == 0 and rep.ok is False

    def test_a_go_run_where_one_package_ran_tests_is_not_refused(self):
        text = ("ok  \texample.com/a\t0.010s\n"
                "ok  \texample.com/b\t0.002s [no tests to run]\n")
        assert gate.observed_test_count(text) is None

    def test_a_bare_go_test_binary_with_nothing_to_run_is_refused(self):
        assert gate.observed_test_count("testing: warning: no tests to run\nPASS\n") == 0

    def test_unittest_ran_zero_is_refused(self, tmp_path):
        text = "\n----------------------------------------------------------------------\nRan 0 tests in 0.000s\n\nOK"
        rep = gate.run_gates([("unit", emit(text))], tmp_path / "g.log")
        assert rep.results[0].test_count == 0 and rep.ok is False

    def test_unittest_counts_are_read(self):
        assert gate.observed_test_count("Ran 3 tests in 0.004s\n\nOK\n") == 3


class TestTheReportAndTheFollowUp:
    def test_the_follow_ups_own_status_is_the_runners_exit_code(self, tmp_path):
        assert gate.main(["--log", str(tmp_path / "g.log"), "--gate", OK, "--then", "exit 7"]) == 7

    def test_a_summary_line_holding_a_form_feed_is_kept_whole(self, tmp_path):
        rep = gate.run_gates([("u", emit("head\x0c3 passed"))], tmp_path / "g.log", "passed")
        assert rep.results[0].summary_lines == ["head\x0c3 passed"]

    def test_the_report_survives_a_cp1252_stdout(self, tmp_path):
        """`plain python3` on Windows leaves a piped stdout at cp1252; the crash blocked --then."""
        marker = tmp_path / "pushed"
        env = {**os.environ, "PYTHONIOENCODING": "cp1252"}
        env.pop("PYTHONUTF8", None)
        follow = quoted(sys.executable, "-c", f"open({str(marker)!r}, 'w').close()")
        # The gate writes UTF-8 bytes itself: it inherits the cp1252 setting, and a print() there
        # would crash the GATE rather than the report under test.
        check = quoted(sys.executable, "-c",
                       "import sys; sys.stdout.buffer.write('\\u2713 3 passed\\n'.encode('utf-8'))")
        done = subprocess.run([sys.executable, gate.__file__, "--log", str(tmp_path / "g.log"),
                               "--summary", "passed", "--gate", check, "--then", follow],
                              env=env, capture_output=True, timeout=120)
        assert b"Traceback" not in done.stderr, done.stderr
        assert done.returncode == 0
        assert marker.exists()


class TestBareCommandNamesOnWindows:
    def test_argv0_is_resolved_through_pathext_on_windows(self):
        """CreateProcess appends only .exe, so a bare `npm` (npm.cmd) failed rc=127 there."""
        assert gate.resolve_argv0(["npm", "test"], windows=True,
                                  which=lambda name: "C:\\node\\npm.cmd") == ["C:\\node\\npm.cmd", "test"]

    def test_an_unresolvable_name_is_left_for_the_127(self):
        assert gate.resolve_argv0(["nope", "x"], windows=True, which=lambda name: None) == ["nope", "x"]

    def test_posix_argv_is_untouched(self):
        assert gate.resolve_argv0(["npm", "test"], windows=False,
                                  which=lambda name: "/elsewhere/npm") == ["npm", "test"]

    @pytest.mark.skipif(os.name != "nt", reason="a .cmd shim only exists as a concept on Windows")
    def test_a_bare_cmd_shim_on_path_runs(self, tmp_path, monkeypatch):
        shim_dir = tmp_path / "bin"
        shim_dir.mkdir()
        (shim_dir / "gateshim.cmd").write_text("@exit /b 0\r\n", encoding="utf-8")
        monkeypatch.setenv("PATH", str(shim_dir) + os.pathsep + os.environ.get("PATH", ""))
        rep = gate.run_gates([("shim", ["gateshim"])], tmp_path / "g.log")
        assert rep.results[0].returncode == 0


# ---- LOW batch (rank-8 review follow-up) --------------------------------------------------------


class TestANameRightAfterItsOwnGateBesideAPositional:
    def test_a_name_directly_after_a_gate_option_written_after_the_positional_is_accepted(
            self, tmp_path, capsys):
        """`<A> --gate B --name x` has exactly one reading: x labels B, the gate right before it.
        Only a --name whose nearest preceding gate is the POSITIONAL is ambiguous."""
        rc = gate.main(["--log", str(tmp_path / "g.log"), OK, "--gate", FAIL, "--name", "lint"])
        out = capsys.readouterr().out
        assert rc == 1
        assert "[FAIL] lint" in out

    def test_a_name_after_the_positional_with_a_later_gate_is_still_refused(self, tmp_path, capsys):
        """`<A> --name x --gate B`: a reader means A, while written order has nothing before it."""
        with pytest.raises(SystemExit) as exc:
            gate.main(["--log", str(tmp_path / "g.log"), OK, "--name", "x", "--gate", FAIL])
        assert exc.value.code == 2
        assert "positional" in capsys.readouterr().err

    def test_a_name_after_a_second_gate_option_written_before_the_positional_is_refused(
            self, tmp_path, capsys):
        with pytest.raises(SystemExit) as exc:
            gate.main(["--log", str(tmp_path / "g.log"), "--gate", OK, "--gate", FAIL, OK,
                       "--log", str(tmp_path / "g.log"), "--name", "x"])
        assert exc.value.code == 2


class TestAnEmptyDashDashGateIsAUsageError:
    @pytest.mark.parametrize("rest", [[""], [" "], ["", "x"]])
    def test_an_empty_argv0_after_dashdash_exits_2_and_runs_nothing(self, tmp_path, capsys, rest):
        log = tmp_path / "g.log"
        with pytest.raises(SystemExit) as exc:
            gate.main(["--log", str(log), "--", *rest])
        assert exc.value.code == 2
        assert "empty gate" in capsys.readouterr().err
        assert not log.exists()


class TestSeveralGatesChainedAfterDashDash:
    def test_a_second_gate_after_an_inner_dashdash_is_refused_naming_the_gate_form(self, tmp_path, capsys):
        """`-- uv run pytest -- ruff check` ran pytest with the rest as its arguments: 0 tests."""
        log = tmp_path / "g.log"
        with pytest.raises(SystemExit) as exc:
            gate.main(["--log", str(log), "--", "uv", "run", "pytest", "-q", "--", "ruff", "check", "."])
        assert exc.value.code == 2
        err = capsys.readouterr().err
        assert '--gate "name=cmd"' in err and "ruff" in err
        assert not log.exists()

    @pytest.mark.parametrize("rest", [["cargo", "test", "--", "--nocapture"],
                                      ["python3", "tool.py", "--", "input.txt"]])
    def test_an_inner_dashdash_that_passes_arguments_is_still_one_gate(self, tmp_path, capsys, rest):
        assert gate.several_gates_after_dashdash(rest) is None

    def test_the_order_error_shows_the_working_order(self, tmp_path, capsys):
        with pytest.raises(SystemExit):
            gate.main(["--log", str(tmp_path / "g.log"), "--gate-cwd", str(tmp_path), "--gate", OK])
        assert '--gate "<cmd>" --gate-cwd' in capsys.readouterr().err

    def test_the_help_shows_the_per_gate_flags_after_their_gate(self, tmp_path, capsys):
        with pytest.raises(SystemExit):
            gate.main(["--help"])
        text = " ".join(capsys.readouterr().out.split())
        assert '--gate "make push" --gate-cwd DIR --gate-env MSG=@msgfile' in text


class TestTheFollowUpPrintsAfterTheReport:
    def test_then_output_follows_the_report_when_stdout_is_a_pipe(self, tmp_path):
        """A piped stdout is block-buffered, so the report sat in Python's buffer while the --then
        child wrote straight to the shared descriptor and appeared FIRST."""
        follow = quoted(sys.executable, "-c", "print('THEN-MARK')")
        done = subprocess.run([sys.executable, gate.__file__, "--log", str(tmp_path / "g.log"),
                               "--gate", OK, "--then", follow],
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              env={**os.environ}, timeout=120, check=False)
        assert done.returncode == 0, done.stderr
        out = done.stdout
        assert "THEN-MARK" in out and "ALL GATES PASSED" in out
        assert out.index("ALL GATES PASSED") < out.index("gates green") < out.index("THEN-MARK")


# ---- C89: a gate's working directory and environment, still with no shell ----------------------

def _writes_cwd_and_env(out_file):
    """A gate that records its own cwd and the GATE_PROBE variable into `out_file`."""
    code = ("import os, pathlib; pathlib.Path(%r).write_text(os.getcwd() + '|' + "
            "os.environ.get('GATE_PROBE', '-') + '|' + str('PATH' in os.environ), "
            "encoding='utf-8')" % str(out_file))
    return quoted(sys.executable, "-c", code)


class TestCwdAndEnv:
    def test_global_cwd_and_env_reach_every_gate(self, tmp_path):
        work = tmp_path / "work"
        work.mkdir()
        out1, out2 = tmp_path / "o1", tmp_path / "o2"
        rc = gate.main(["--cwd", str(work), "--env", "GATE_PROBE=yes",
                        "--gate", _writes_cwd_and_env(out1), "--gate", _writes_cwd_and_env(out2),
                        "--log", str(tmp_path / "g.log")])
        assert rc == 0
        for out in (out1, out2):
            cwd, probe, has_path = out.read_text(encoding="utf-8").split("|")
            assert Path(cwd).resolve() == work.resolve()
            assert probe == "yes"
            assert has_path == "True", "env= must ADD to the environment, never replace it"

    def test_per_gate_settings_apply_to_the_gate_written_before_them(self, tmp_path):
        a, b = tmp_path / "a", tmp_path / "b"
        a.mkdir()
        b.mkdir()
        out1, out2 = tmp_path / "o1", tmp_path / "o2"
        rc = gate.main(["--cwd", str(a), "--env", "GATE_PROBE=global",
                        "--gate", _writes_cwd_and_env(out1),
                        "--gate", _writes_cwd_and_env(out2), "--gate-cwd", str(b),
                        "--gate-env", "GATE_PROBE=mine",
                        "--log", str(tmp_path / "g.log")])
        assert rc == 0
        cwd1, probe1, _ = out1.read_text(encoding="utf-8").split("|")
        cwd2, probe2, _ = out2.read_text(encoding="utf-8").split("|")
        assert Path(cwd1).resolve() == a.resolve() and probe1 == "global"
        assert Path(cwd2).resolve() == b.resolve() and probe2 == "mine"

    def test_a_relative_gate_resolves_against_its_cwd(self, tmp_path):
        """The point of --cwd: `python3 -m pytest` in a sub-project with no wrapper .sh."""
        work = tmp_path / "proj"
        work.mkdir()
        (work / "marker.py").write_text("raise SystemExit(0)\n", encoding="utf-8")
        rc = gate.main(["--cwd", str(work), "--gate", quoted(sys.executable, "marker.py"),
                        "--log", str(tmp_path / "g.log")])
        assert rc == 0

    def test_then_runs_in_the_global_cwd(self, tmp_path):
        work = tmp_path / "work"
        work.mkdir()
        follow = quoted(sys.executable, "-c",
                        "import pathlib; pathlib.Path('then-ran').write_text('x')")
        rc = gate.main(["--cwd", str(work), "--gate", OK, "--then", follow,
                        "--log", str(tmp_path / "g.log")])
        assert rc == 0 and (work / "then-ran").exists()

    @pytest.mark.parametrize("argv,needle", [
        (["--cwd", "{missing}", "--gate", "{ok}"], "--cwd"),
        (["--env", "NOEQUALS", "--gate", "{ok}"], "--env"),
        (["--env", "=v", "--gate", "{ok}"], "--env"),
        (["--gate-cwd", "{tmp}", "--gate", "{ok}"], "after the --gate"),
        (["--gate", "{ok}", "--gate-env", "BAD"], "--gate-env"),
        (["--gate", "{ok}", "--gate-cwd", "{missing}"], "--gate-cwd"),
    ])
    def test_bad_settings_are_usage_errors(self, tmp_path, capsys, argv, needle):
        subst = {"{missing}": str(tmp_path / "nope"), "{ok}": OK, "{tmp}": str(tmp_path)}
        argv = [subst.get(a, a) for a in argv]
        with pytest.raises(SystemExit) as exc:
            gate.main([*argv, "--log", str(tmp_path / "g.log")])
        assert exc.value.code == 2
        assert needle in capsys.readouterr().err

    def test_a_gate_after_double_dash_still_takes_the_global_cwd(self, tmp_path):
        work = tmp_path / "work"
        work.mkdir()
        out = tmp_path / "o"
        code = ("import os, pathlib; pathlib.Path(%r).write_text(os.getcwd(), encoding='utf-8')"
                % str(out))
        rc = gate.main(["--cwd", str(work), "--log", str(tmp_path / "g.log"), "--",
                        sys.executable, "-c", code])
        assert rc == 0 and Path(out.read_text(encoding="utf-8")).resolve() == work.resolve()

    def test_a_name_beside_a_per_gate_setting_still_pairs(self, tmp_path, capsys):
        work = tmp_path / "w"
        work.mkdir()
        rc = gate.main(["--gate", OK, "--gate-cwd", str(work), "--name", "unit",
                        "--log", str(tmp_path / "g.log")])
        assert rc == 0 and "[PASS] unit" in capsys.readouterr().out


# ---- shell syntax in a --gate string reaches the program literally -----------------------------

def _writes_env(out_file, var):
    """A gate that records the value of `var` (or '-') into `out_file`, byte for byte."""
    code = ("import os, pathlib; pathlib.Path(%r).write_text(os.environ.get(%r, '-'), "
            "encoding='utf-8', newline='')" % (str(out_file), var))
    return quoted(sys.executable, "-c", code)


class TestShellSyntaxInAGate:
    """A gate runs with no shell, so `$(cat f)` in it is never expanded. Measured: a gate
    `make push MSG="$(cat msgfile)"` pushed a public commit whose subject was the literal text.
    The gate passed, so nothing about the run looked wrong."""

    @pytest.mark.parametrize("spec,token", [
        ('echo $(echo x)', "$(echo"),
        ('make push "MSG=$(cat msgfile)"', "MSG=$(cat msgfile)"),
        ('echo `date`', "`date`"),
    ])
    def test_a_command_substitution_in_a_gate_is_a_usage_error(self, tmp_path, capsys, spec,
                                                               token):
        log = tmp_path / "g.log"
        with pytest.raises(SystemExit) as exc:
            gate.main(["--gate", spec, "--log", str(log)])
        assert exc.value.code == 2
        err = capsys.readouterr().err
        assert token in err, err
        assert "file" in err and "without a shell" in err, err
        assert not log.exists() or log.read_text(encoding="utf-8") == "", \
            "a refused gate must never have been run"

    def test_the_lone_quoted_positional_is_refused_the_same_way(self, tmp_path, capsys):
        """The single quoted positional is the --gate form without the flag."""
        with pytest.raises(SystemExit) as exc:
            gate.main(["--log", str(tmp_path / "g.log"), "echo $(echo x)"])
        assert exc.value.code == 2
        assert "$(echo" in capsys.readouterr().err

    def test_tokens_after_double_dash_are_taken_verbatim(self, tmp_path):
        """After `--` the CALLING shell already split and expanded; a literal `$(` there was
        quoted on purpose, which is the documented way to pass those characters literally."""
        rc = gate.main(["--log", str(tmp_path / "g.log"), "--",
                        sys.executable, "-c", "import sys; sys.exit(0)", "$(literal)"])
        assert rc == 0

    def test_an_explicit_shell_owns_its_script_argument(self):
        """`--gate "bash -c '...'"` is the documented escape hatch for shell syntax; the
        substitution there IS expanded, by the shell the gate names."""
        assert gate.shell_syntax_token(["bash", "-c", "echo $(date)"]) is None
        assert gate.shell_syntax_token(["/usr/bin/env", "-u", "X", "sh", "-c", "`x`"]) is None
        assert gate.shell_syntax_token(["make", "push", "MSG=$(cat f)"]) == "MSG=$(cat f)"
        assert gate.shell_syntax_token(["echo", "a$b", "${HOME}"]) is None

    def test_a_normal_gate_still_passes(self, tmp_path, capsys):
        rc = gate.main(["--gate", OK, "--log", str(tmp_path / "g.log")])
        assert rc == 0 and "ALL GATES PASSED" in capsys.readouterr().out

    def test_then_keeps_its_shell(self, tmp_path):
        """--then runs through a shell by design, so a substitution there is expanded and fine."""
        if os.name == "nt":
            pytest.skip("the substitution syntax under test is POSIX sh")
        out = tmp_path / "then-out"
        rc = gate.main(["--gate", OK, "--log", str(tmp_path / "g.log"),
                        "--then", f"echo $(echo expanded) > {shlex.quote(str(out))}"])
        assert rc == 0
        assert out.read_text(encoding="utf-8").strip() == "expanded"


class TestGateEnvFromFile:
    """`--gate-env K=@path` reads the value from a file, so a commit message reaches a gate with
    no shell anywhere: `--gate "make push" --gate-env MSG=@msgfile`."""

    def test_the_value_is_read_from_the_file(self, tmp_path):
        msg = tmp_path / "msg.txt"
        msg.write_text("fix(gate): keep $(this) literal\n\nbody line\n", encoding="utf-8")
        out = tmp_path / "o"
        rc = gate.main(["--gate", _writes_env(out, "GATE_MSG"), "--gate-env", f"GATE_MSG=@{msg}",
                        "--log", str(tmp_path / "g.log")])
        assert rc == 0
        # trailing newlines dropped, as `$(cat f)` would; everything else byte for byte
        assert out.read_text(encoding="utf-8") == "fix(gate): keep $(this) literal\n\nbody line"

    def test_a_double_at_is_a_literal_at(self, tmp_path):
        """An npm scope (`@scope/pkg`) is a real value that starts with '@'."""
        out = tmp_path / "o"
        rc = gate.main(["--gate", _writes_env(out, "GATE_PKG"),
                        "--gate-env", "GATE_PKG=@@scope/pkg", "--log", str(tmp_path / "g.log")])
        assert rc == 0
        assert out.read_text(encoding="utf-8") == "@scope/pkg"

    def test_a_missing_file_is_a_usage_error_naming_it(self, tmp_path, capsys):
        missing = tmp_path / "no-such-msg.txt"
        with pytest.raises(SystemExit) as exc:
            gate.main(["--gate", OK, "--gate-env", f"MSG=@{missing}",
                       "--log", str(tmp_path / "g.log")])
        assert exc.value.code == 2
        err = capsys.readouterr().err
        assert "--gate-env" in err and "no-such-msg.txt" in err

    def test_a_plain_value_is_unchanged(self, tmp_path):
        out = tmp_path / "o"
        rc = gate.main(["--gate", _writes_env(out, "GATE_V"), "--gate-env", "GATE_V=a@b",
                        "--log", str(tmp_path / "g.log")])
        assert rc == 0 and out.read_text(encoding="utf-8") == "a@b"



class TestAStrayWordBesideAGateIsRefused:
    """`gate.py --gate make test` handed argparse `--gate make` plus a positional `test`, ran
    `make` and `test` as two gates, and the second passed trivially: a green that never ran the
    suite. A positional written WITHOUT `--` beside a --gate is accepted only when it is plainly
    one quoted command (a single token holding a space)."""

    def test_an_unquoted_multi_word_gate_is_a_usage_error_naming_the_quoting(self, tmp_path, capsys):
        log = tmp_path / "g.log"
        with pytest.raises(SystemExit) as exc:
            gate.main(["--log", str(log), "--gate", OK_ARGV[0], "stray-word"])
        assert exc.value.code == 2
        err = capsys.readouterr().err
        assert "stray-word" in err and "quote" in err, err
        assert not log.exists() or log.read_text(encoding="utf-8") == "", "nothing may run"

    def test_several_stray_words_are_refused_too(self, tmp_path, capsys):
        with pytest.raises(SystemExit) as exc:
            gate.main(["--log", str(tmp_path / "g.log"), "--gate", OK_ARGV[0], "run", "pytest"])
        assert exc.value.code == 2
        assert "quote" in capsys.readouterr().err

    def test_a_quoted_command_beside_a_gate_still_runs_as_its_own_gate(self, tmp_path, capsys):
        rc = gate.main(["--log", str(tmp_path / "g.log"), "--gate", OK, OK])
        assert rc == 0
        assert capsys.readouterr().out.count("[PASS]") == 2

    def test_a_dashdash_command_beside_a_gate_is_still_taken_verbatim(self, tmp_path, capsys):
        rc = gate.main(["--log", str(tmp_path / "g.log"), "--gate", OK, "--", *OK_ARGV])
        assert rc == 0


class TestAShellOperatorInAGateIsRefused:
    """Gates run WITHOUT a shell, so `--gate "a && b"` passed `&&` and `b` to `a` as arguments:
    measured, `--gate "true && false"` printed [PASS] rc=0 (a false green), and a chained cargo
    gate died on its own argument parsing and read as [FAIL] (a false red)."""

    @pytest.mark.parametrize("op", ["&&", "||", ";", "|"])
    def test_an_operator_token_is_a_usage_error_saying_one_command_per_gate(self, tmp_path,
                                                                            capsys, op):
        log = tmp_path / "g.log"
        with pytest.raises(SystemExit) as exc:
            gate.main(["--log", str(log), "--gate", f"{OK} {op} {FAIL}"])
        assert exc.value.code == 2
        err = capsys.readouterr().err
        assert repr(op) in err and "one command per --gate" in err, err
        assert not log.exists() or log.read_text(encoding="utf-8") == "", "nothing may run"

    def test_an_operator_inside_a_larger_token_is_left_alone(self):
        assert gate.shell_operator_token(["grep", "-E", "a|b", "x;y"]) is None

    def test_an_explicit_shell_owns_its_operators(self):
        assert gate.shell_operator_token(["bash", "-c", "a && b"]) is None
        assert gate.shell_operator_token(["sh", "-c", "a", "&&"]) is None

    @pytest.mark.skipif(os.name == "nt", reason="a backslash is not an escape on a Windows command line")
    def test_an_escaped_operator_is_an_argument_not_a_chain(self):
        """Review finding: `find ... -exec rm {} \\;` was refused - shlex turned the escaped `\\;`
        into a bare `;` token and the chain check could not tell it from a real operator."""
        _name, argv = gate.gate_spec("find . -name x -exec rm {} \\;")
        assert argv[-1] == ";"

    @pytest.mark.parametrize("op", ["&&", "||", ";", "|"])
    def test_a_double_quoted_operator_is_an_argument_not_a_chain(self, op):
        _name, argv = gate.gate_spec(f'printf "%s" "{op}"')
        assert argv[-1] == op

    def test_a_quoted_operator_does_not_hide_a_bare_one_beside_it(self):
        with pytest.raises(ValueError, match="'&&'"):
            gate.gate_spec('printf "%s" ";" && false')

    def test_tokens_after_double_dash_are_still_verbatim(self, tmp_path):
        rc = gate.main(["--log", str(tmp_path / "g.log"), "--", *OK_ARGV, "&&"])
        assert rc == 0

    @pytest.mark.parametrize("spec,token", [
        ("bash githooks/pre-push < /dev/null", "<"),
        ("make test </dev/null", "</dev/null"),
        ("make test > out.log", ">"),
        ("make test >>out.log", ">>out.log"),
        ("make test 2>&1", "2>&1"),
        ("make test &>out.log", "&>out.log"),
        ("make test &", "&"),
    ])
    def test_a_redirection_or_background_mark_is_refused(self, spec, token):
        """`bash githooks/pre-push < /dev/null` handed `<` and `/dev/null` to the hook as arguments;
        the hook then read the inherited stdin and hung ten hours without running a test."""
        with pytest.raises(ValueError, match="without a shell") as exc:
            gate.gate_spec(spec)
        assert repr(token) in str(exc.value)

    @pytest.mark.parametrize("spec", [
        'uv run --with "pytest>=8" pytest', "uv run --with pytest>=8 pytest", 'grep "<" page.html',
        'grep ">=3" x', "git log a->b",
    ])
    def test_an_angle_bracket_that_is_no_redirection_is_left_alone(self, spec):
        gate.gate_spec(spec)

    @pytest.mark.parametrize("argv", [
        ["bash", "run.sh"], ["bash", "-x", "run.sh"], ["bash", "-o", "pipefail", "run.sh"],
        ["bash", "--rcfile", "rc", "run.sh"], ["bash", "--", "run.sh"], ["busybox", "sh", "run.sh"],
        ["env", "-u", "V", "/bin/sh", "run.sh", "-c"], ["bash", "-s"], ["grep", "bash"],
    ])
    def test_a_shell_running_a_script_file_does_not_own_the_operators_after_it(self, argv):
        """Only `-c` hands the shell text to read; words after a script FILE are its arguments."""
        assert gate.shell_operator_token([*argv, "&&", "x"]) == "&&"
        assert gate.shell_syntax_token([*argv, "$(x)"]) == "$(x)"

    @pytest.mark.parametrize("argv", [
        ["bash", "-c"], ["bash", "-lc"], ["bash", "-euo", "pipefail", "-c"], ["bash", "-x", "-c"],
        ["bash", "--norc", "-c"], ["busybox", "sh", "-c"], ["env", "-u", "V", "sh", "-ec"],
        ["cmd.exe", "/c"], ["pwsh", "-Command"], ["powershell.exe"],
    ])
    def test_a_shell_given_command_text_owns_what_follows(self, argv):
        assert gate.shell_operator_token([*argv, "a", "&&", "b"]) is None
        assert gate.shell_syntax_token([*argv, "echo $(x)"]) is None


def test_the_help_says_the_verdict_lines_are_indented(capsys):
    """A caller grepping `^\\[(PASS|FAIL)\\]` matched nothing and read a pass as missing."""
    with pytest.raises(SystemExit):
        gate.main(["--help"])
    out = " ".join(capsys.readouterr().out.split())
    assert "INDENTED" in out and "ALL GATES PASSED" in out, out


class TestTheLogCarriesTheVerdictAndWhereItRan:
    """A watcher polling ``--log`` for ``ALL GATES PASSED`` ran to its deadline while the gate had
    passed in seconds: the verdict went to stdout only, so the log of a finished run read like an
    unfinished one. And with several sessions gating the same command at once, a log whose header
    named only the time and the command could not be matched to the checkout it ran in."""

    def test_a_passing_run_writes_its_verdict_lines_into_the_log(self, tmp_path, capsys):
        log = tmp_path / "g.log"
        assert gate.main(["--log", str(log), "--gate", OK]) == 0
        text = log.read_text(encoding="utf-8")
        assert re.search(r"^  \[PASS\] .*\(rc=0\)$", text, re.M), text
        assert re.search(r"^ALL GATES PASSED$", text, re.M), text
        # The log holds the same closing line stdout printed, not a paraphrase of it.
        assert "ALL GATES PASSED" in capsys.readouterr().out

    def test_a_red_run_writes_gate_red_into_the_log(self, tmp_path):
        log = tmp_path / "g.log"
        assert gate.main(["--log", str(log), "--gate", FAIL]) != 0
        text = log.read_text(encoding="utf-8")
        assert re.search(r"^  \[FAIL\] .*\(rc=1\)$", text, re.M), text
        assert re.search(r"^GATE RED - follow-up NOT run$", text, re.M), text
        assert "ALL GATES PASSED" not in text

    def test_the_verdict_comes_after_the_gate_output(self, tmp_path):
        log = tmp_path / "g.log"
        gate.main(["--log", str(log), "--gate", quoted(sys.executable, "-c", "print('OUT-LINE')")])
        text = log.read_text(encoding="utf-8")
        assert text.index("OUT-LINE") < text.index("ALL GATES PASSED")

    def test_the_last_marker_line_in_a_reused_log_is_the_run_header(self, tmp_path, capsys):
        """`grep -n "##### gate run" LOG | tail -1` must land on the LAST run's header.

        Measured: the closing trailer of a run appended to a pinned log quoted the marker itself
        ("this run starts at the last '##### gate run' line"), and the verdict is appended to the
        log too, so that grep found the trailer below the run and the failing output read empty.
        """
        log = tmp_path / "g.log"
        gate.main(["--log", str(log), "--gate", OK])
        gate.main(["--log", str(log), "--gate", OK])
        printed = capsys.readouterr().out
        lines = log.read_text(encoding="utf-8").split("\n")
        hits = [n for n, line in enumerate(lines, start=1) if gate.RUN_MARKER in line]
        assert len(hits) == 2, hits
        assert re.fullmatch(re.escape(gate.RUN_MARKER) + r" \S+ #####", lines[hits[-1] - 1]), (
            lines[hits[-1] - 1])
        # The trailer names where the run starts, so the reader needs no grep at all.
        assert f"line {hits[-1]} " in printed, printed

    @pytest.mark.skipif(os.name != "posix" or os.geteuid() == 0,
                        reason="a write-only mode needs POSIX and a non-root user")
    def test_a_log_it_may_append_to_but_not_read_still_runs_the_gate(self, tmp_path, capsys):
        """Counting the earlier lines added a READ of the log; a write-only log (mode 0200) then
        failed the run with "cannot write the log", where the gate ran fine before."""
        log = tmp_path / "g.log"
        log.write_text("earlier run\n", encoding="utf-8")
        log.chmod(0o200)
        try:
            rc = gate.main(["--log", str(log), "--gate", OK])
        finally:
            log.chmod(0o600)
        assert rc == 0
        assert "at its own run header" in capsys.readouterr().out

    def test_the_run_header_names_the_working_directory(self, tmp_path, monkeypatch):
        here = tmp_path / "checkout"
        here.mkdir()
        monkeypatch.chdir(here)
        log = tmp_path / "g.log"
        gate.main(["--log", str(log), "--gate", OK])
        text = log.read_text(encoding="utf-8")
        header = text[text.index(gate.RUN_MARKER):].splitlines()
        assert f"cwd: {here.resolve()}" in header[:4], header[:4]

    def test_the_run_header_names_the_git_toplevel_of_that_directory(self, tmp_path, monkeypatch):
        repo = tmp_path / "repo"
        sub = repo / "sub"
        sub.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        monkeypatch.chdir(sub)
        log = tmp_path / "g.log"
        gate.main(["--log", str(log), "--gate", OK])
        header = log.read_text(encoding="utf-8").splitlines()
        assert f"repo: {repo.resolve()}" in header, header[:6]

    def test_outside_a_repository_the_header_says_so(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))
        log = tmp_path / "g.log"
        gate.main(["--log", str(log), "--gate", OK])
        assert "repo: (not a git work tree)" in log.read_text(encoding="utf-8")

    def test_a_cwd_option_is_the_directory_the_header_names(self, tmp_path):
        target = tmp_path / "elsewhere"
        target.mkdir()
        log = tmp_path / "g.log"
        gate.main(["--log", str(log), "--cwd", str(target), "--gate", OK])
        assert f"cwd: {target.resolve()}" in log.read_text(encoding="utf-8").splitlines()

    def test_a_gate_cwd_is_named_under_that_gates_own_header(self, tmp_path):
        target = tmp_path / "own"
        target.mkdir()
        log = tmp_path / "g.log"
        gate.main(["--log", str(log), "--gate", OK, "--gate-cwd", str(target)])
        lines = log.read_text(encoding="utf-8").splitlines()
        at = next(i for i, ln in enumerate(lines) if ln.startswith("=== gate:"))
        assert lines[at + 1] == f"cwd: {target.resolve()}", lines[at:at + 3]


# --- a running gate's output reaches the log as it arrives, and is never held whole -------------

_WAITS_UNTIL_ITS_LINE_IS_LOGGED = (
    "import pathlib, sys, time\n"
    "flag = pathlib.Path(sys.argv[1])\n"
    "print('progress ' + 'line one', flush=True)\n"   # split: the log's header repeats argv
    "deadline = time.monotonic() + 8\n"
    "while not flag.exists():\n"
    "    if time.monotonic() > deadline:\n"
    "        sys.exit(3)\n"
    "    time.sleep(0.02)\n"
)


def test_a_running_gate_s_output_is_in_the_log_before_the_gate_ends(tmp_path):
    """A watcher polling the log of a long `make test` must see it move: the gate exits 0 only
    when its first line reached the log while it was still running, and 3 when it waited."""
    log, flag = tmp_path / "g.log", tmp_path / "flag"
    gates = [("slow", [sys.executable, "-c", _WAITS_UNTIL_ITS_LINE_IS_LOGGED, str(flag)])]
    box = {}
    runner = threading.Thread(target=lambda: box.update(rep=gate.run_gates(gates, log)))
    runner.start()
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline and not flag.exists():
        if log.exists() and "progress line one" in log.read_text(encoding="utf-8"):
            flag.write_text("seen", encoding="utf-8")
        time.sleep(0.02)
    runner.join()
    assert box["rep"].results[0].returncode == 0


_PRINTS_MEGABYTES = ("import sys\nline = 'o' * 1023 + '\\n'\n"
                     "for _ in range(int(sys.argv[1]) * 1024):\n    sys.stdout.write(line)\n"
                     "print('collected 3 items')\n")


def _peak_python_memory_of_a_gate(tmp_path, megabytes):
    gates = [("big", [sys.executable, "-c", _PRINTS_MEGABYTES, str(megabytes)])]
    tracemalloc.start()
    try:
        rep = gate.run_gates(gates, tmp_path / f"g{megabytes}.log", summary=r"collected")
        return rep, tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


def test_a_gate_s_output_is_not_held_in_memory(tmp_path):
    small, peak_small = _peak_python_memory_of_a_gate(tmp_path, 4)
    large, peak_large = _peak_python_memory_of_a_gate(tmp_path, 32)
    for rep in (small, large):
        assert rep.results[0].returncode == 0
        assert rep.results[0].test_count == 3
        assert rep.results[0].summary_lines == ["collected 3 items"]
    assert (tmp_path / "g32.log").stat().st_size > 32 << 20
    growth = peak_large - peak_small
    assert growth < 4 * (1 << 20), f"peak grew {growth >> 20} MB for 28 MB more output"


def _small_file_limit():
    import resource  # noqa: PLC0415 - POSIX only; runs in the child via preexec_fn
    import signal  # noqa: PLC0415 - same

    signal.signal(signal.SIGXFSZ, signal.SIG_IGN)            # a write past the limit then raises
    resource.setrlimit(resource.RLIMIT_FSIZE, (16384, 16384))


@pytest.mark.skipif(sys.platform == "win32", reason="RLIMIT_FSIZE is POSIX only")
def test_a_log_that_fills_mid_gate_is_a_log_failure_not_a_gate_that_could_not_start(tmp_path):
    """The log is written WHILE the gate runs now; a write failing there is still the runner's
    log failing, never reported as the gate itself not starting."""
    log = tmp_path / "g.log"
    code = "import sys; [sys.stdout.write('y' * 1000 + '\\n') for _ in range(200)]"
    script = Path(gate.__file__).resolve()
    done = subprocess.run([sys.executable, str(script), "--log", str(log), "--",
                           sys.executable, "-c", code], capture_output=True, text=True,
                          preexec_fn=_small_file_limit, timeout=60)
    assert done.returncode == 2
    assert "cannot write the log" in done.stderr
    assert "could not start" not in done.stdout


def test_an_overlong_line_still_reaches_the_log_whole(tmp_path):
    """Matching keeps a bounded head of each line; the log still gets every character."""
    log = tmp_path / "g.log"
    code = "import sys; sys.stdout.write('x' * 300000 + ' collected 2 items\\n')"
    rep = gate.run_gates([("long", [sys.executable, "-c", code])], log)
    assert ("x" * 300000 + " collected 2 items") in log.read_text(encoding="utf-8")
    assert rep.results[0].returncode == 0


# --------------------------------------------------------------------------
# A gate that rewrites the tree it checks: name what it changed beside the verdict
# --------------------------------------------------------------------------


def _git_repo(path: Path) -> Path:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    subprocess.run(["git", "init", "-q", str(path)], check=True, env=env)
    for key, value in (("user.email", "t@example.invalid"), ("user.name", "t")):
        subprocess.run(["git", "-C", str(path), "config", key, value], check=True, env=env)
    (path / "src.py").write_text("x = 1\n", encoding="utf-8")
    (path / "edited.py").write_text("y = 1\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(path), "add", "-A"], check=True, env=env)
    subprocess.run(["git", "-C", str(path), "commit", "-q", "-m", "init"], check=True, env=env)
    return path


def _rewriting_gate(*paths: str) -> str:
    body = "; ".join(f"open({p!r}, 'a').write('# formatted\\n')" for p in paths)
    return quoted(sys.executable, "-c", body)


class TestChangedByGate:
    """bmk's make test rewrote two sources; gate said ALL GATES PASSED and the push went out
    without them. The report names every path the gates left changed."""

    def test_a_gate_that_rewrites_a_clean_file_is_named(self, tmp_path, capsys):
        repo = _git_repo(tmp_path / "repo")
        rc = gate.main(["--cwd", str(repo), "--log", str(tmp_path / "g.log"),
                        "--gate", _rewriting_gate("src.py")])
        out = capsys.readouterr().out
        assert rc == 0
        line = next(ln for ln in out.splitlines() if ln.startswith("[CHANGED BY GATE]"))
        assert "src.py" in line and "edited.py" not in line
        assert out.index("[CHANGED BY GATE]") < out.index("ALL GATES PASSED")

    def test_a_file_already_dirty_and_rewritten_by_the_gate_is_named(self, tmp_path, capsys):
        repo = _git_repo(tmp_path / "repo")
        (repo / "edited.py").write_text("y = 2\n", encoding="utf-8")
        gate.main(["--cwd", str(repo), "--log", str(tmp_path / "g.log"),
                   "--gate", _rewriting_gate("edited.py")])
        assert "[CHANGED BY GATE] edited.py" in capsys.readouterr().out

    def test_a_dirty_file_the_gate_left_alone_is_not_named(self, tmp_path, capsys):
        repo = _git_repo(tmp_path / "repo")
        (repo / "edited.py").write_text("y = 2\n", encoding="utf-8")
        (repo / "new.txt").write_text("untracked\n", encoding="utf-8")
        gate.main(["--cwd", str(repo), "--log", str(repo / "g.log"), "--gate", OK])
        assert "CHANGED BY GATE" not in capsys.readouterr().out, "nor the gate's own log"

    def test_outside_a_work_tree_nothing_is_claimed(self, tmp_path, capsys, monkeypatch):
        monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))
        plain = tmp_path / "plain"
        plain.mkdir()
        (plain / "src.py").write_text("x = 1\n", encoding="utf-8")
        rc = gate.main(["--cwd", str(plain), "--log", str(tmp_path / "g.log"),
                        "--gate", _rewriting_gate("src.py")])
        assert rc == 0 and "CHANGED BY GATE" not in capsys.readouterr().out

    def test_changed_by_gates_skips_a_path_the_run_made_clean(self):
        before = {"/r": {"a.py": " M:1", "b.py": " M:2"}}
        after = {"/r": {"b.py": " M:3", "c.py": "??:4"}}
        assert gate.changed_by_gates(before, after) == ["b.py", "c.py"]


def test_name_help_says_to_write_it_after_the_gate():
    proc = subprocess.run([sys.executable, str(Path(gate.__file__)), "--help"],
                          capture_output=True, text=True, encoding="utf-8", check=False)
    flat = " ".join(proc.stdout.split())
    assert "write --name AFTER the --gate it labels" in flat


# --- the follow-up's output reaches the log too -------------------------------------------------

def _run_then(tmp_path, follow, *, gate_cmd=OK, **kw):
    """The real script in a child process, so the follow-up writes to a stdout that is a pipe."""
    log = tmp_path / "g.log"
    done = subprocess.run([sys.executable, gate.__file__, "--log", str(log), "--gate", gate_cmd,
                           "--then", follow], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=60, check=False, **kw)
    return done, log.read_text(encoding="utf-8")


def _python(code: str) -> str:
    return quoted(sys.executable, "-c", code)


class TestTheFollowUpIsLogged:
    """The log ended at ALL GATES PASSED, so a follow-up push that failed left nothing to read."""

    def test_its_command_output_and_exit_code_follow_the_verdict_in_the_log(self, tmp_path):
        follow = _python("import sys; print('THEN-OUT'); print('THEN-ERR', file=sys.stderr); "
                         "raise SystemExit(7)")
        done, log = _run_then(tmp_path, follow)
        assert done.returncode == 7
        assert "=== then: " in log
        assert log.index("ALL GATES PASSED") < log.index("=== then: ")
        body = log[log.index("=== then: "):].split("\n", 1)[1]
        assert "THEN-OUT" in body and "THEN-ERR" in body
        assert log.rstrip().endswith("=== then: rc=7 ===")

    def test_the_callers_streams_still_get_it_each_on_its_own(self, tmp_path):
        follow = _python("import sys; print('THEN-' + 'OUT'); print('THEN-' + 'ERR', file=sys.stderr)")
        done, _ = _run_then(tmp_path, follow)
        assert "THEN-OUT" in done.stdout and "THEN-ERR" not in done.stdout
        assert "THEN-ERR" in done.stderr and "THEN-OUT" not in done.stderr

    def test_a_red_gate_logs_no_follow_up(self, tmp_path):
        done, log = _run_then(tmp_path, _python("print('THEN-OUT')"), gate_cmd=FAIL)
        assert done.returncode == 1
        assert "=== then:" not in log and "THEN-OUT" not in log

    def test_a_silent_follow_up_still_records_that_it_ran(self, tmp_path):
        done, log = _run_then(tmp_path, _python(""))
        assert done.returncode == 0
        assert log.rstrip().endswith("=== then: rc=0 ===")

    def test_bytes_that_are_not_utf_8_reach_stdout_unchanged_and_leave_a_readable_log(self, tmp_path):
        log = tmp_path / "g.log"
        code = "import sys; sys.stdout.buffer.write(b'a' + bytes([0xe4]) + b'z')"
        done = subprocess.run([sys.executable, gate.__file__, "--log", str(log), "--gate", OK,
                               "--then", _python(code)], capture_output=True, timeout=60, check=False)
        assert done.stdout.endswith(b"a\xe4z")
        assert "a\ufffdz" in log.read_text(encoding="utf-8")

    def test_output_shows_while_the_follow_up_still_runs(self, tmp_path):
        """Held back until the end, a long push would read as a hang."""
        go, log, script = tmp_path / "go", tmp_path / "g.log", tmp_path / "slow.py"
        script.write_text(
            "import pathlib, sys, time\n"
            "print('EARLY', flush=True)\n"
            "end = time.monotonic() + 30\n"
            "while not pathlib.Path(sys.argv[1]).exists() and time.monotonic() < end:\n"
            "    time.sleep(0.02)\n"
            "print('SAW-GO' if pathlib.Path(sys.argv[1]).exists() else 'NO-GO')\n", encoding="utf-8")
        with subprocess.Popen([sys.executable, gate.__file__, "--log", str(log), "--gate", OK,
                               "--then", quoted(sys.executable, str(script), str(go))],
                              stdout=subprocess.PIPE, text=True, encoding="utf-8") as proc:
            for line in proc.stdout:
                if line.startswith("EARLY"):
                    break
            assert "\nEARLY" in log.read_text(encoding="utf-8")
            go.write_text("", encoding="utf-8")
            assert "SAW-GO" in proc.stdout.read()

    def test_a_long_line_arrives_whole_in_both_places(self, tmp_path):
        done, log = _run_then(tmp_path, _python("print('x' * 3000000 + 'END')"))
        assert "x" * 3000000 + "END" in done.stdout
        assert "x" * 3000000 + "END" in log

    @pytest.mark.skipif(sys.platform == "win32", reason="`cmd &` backgrounds only in a POSIX shell")
    def test_a_process_the_follow_up_leaves_behind_does_not_hold_the_gate(self, tmp_path):
        """`--then "server &"` returned at once before the log carried its output; it still does."""
        log = tmp_path / "g.log"
        started = time.monotonic()
        with (tmp_path / "out").open("w") as out:
            rc = subprocess.run([sys.executable, gate.__file__, "--log", str(log), "--gate", OK,
                                 "--then", "sleep 25 & echo DO''NE"],
                                stdout=out, stderr=out, timeout=60, check=False).returncode
        assert rc == 0
        assert time.monotonic() - started < 15
        assert "DONE" in log.read_text(encoding="utf-8")

    @pytest.mark.skipif(sys.platform == "win32", reason="RLIMIT_FSIZE is POSIX only")
    def test_a_log_that_fills_does_not_change_the_follow_ups_result(self, tmp_path):
        """The push already happened: a full disk under the log must not report it as failed."""
        done = subprocess.run([sys.executable, gate.__file__, "--log", str(tmp_path / "g.log"),
                               "--gate", OK, "--then", _python("print('y' * 60000); raise SystemExit(5)")],
                              capture_output=True, text=True, preexec_fn=_small_file_limit,
                              timeout=60, check=False)
        assert done.returncode == 5
        assert "y" * 60000 in done.stdout
        assert "could not append the follow-up's output" in done.stderr

    @pytest.mark.skipif(sys.platform == "win32", reason="a pty is POSIX only")
    def test_on_a_terminal_the_follow_up_keeps_the_terminal(self, tmp_path):
        """An editor or a password prompt needs the tty, so there the log says where it went."""
        import pty  # noqa: PLC0415 - POSIX only

        log = tmp_path / "g.log"
        master, slave = pty.openpty()
        try:
            rc = subprocess.run([sys.executable, gate.__file__, "--log", str(log), "--gate", OK,
                                 "--then", _python("import sys; sys.exit(3 if sys.stdout.isatty() else 4)")],
                                stdout=slave, stderr=slave, timeout=60, check=False).returncode
        finally:
            os.close(slave)
            os.close(master)
        assert rc == 3
        text = log.read_text(encoding="utf-8")
        assert "went to the terminal" in text and text.rstrip().endswith("=== then: rc=3 ===")


# --- who may read the log -----------------------------------------------------------------------

def _mode(path: Path) -> int:
    return path.stat().st_mode & 0o777


@pytest.fixture
def usual_umask():
    """The umask most accounts have, under which a plainly created file is readable by everyone."""
    before = os.umask(0o022)
    yield
    os.umask(before)


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX file modes")
class TestWhoMayReadTheLog:
    def test_a_new_pinned_log_is_readable_by_its_owner_only(self, tmp_path, usual_umask):
        log = tmp_path / "new" / "g.log"
        assert gate.main(["--log", str(log), "--gate", OK, "--then", _python("print('OUT')")]) == 0
        assert _mode(log) == 0o600
        assert "OUT" in log.read_text(encoding="utf-8")

    def test_a_log_the_gate_deleted_comes_back_owner_only(self, tmp_path, usual_umask):
        """A gate that cleans its output dir removes the log; the verdict then creates it anew."""
        log = tmp_path / "g.log"
        remove = _python(f"import os; os.unlink({str(log)!r})")
        assert gate.main(["--log", str(log), "--gate", remove]) == 0
        assert _mode(log) == 0o600

    def test_an_existing_log_keeps_its_mode_and_its_content(self, tmp_path, usual_umask):
        log = tmp_path / "g.log"
        log.write_text("earlier\n", encoding="utf-8")
        log.chmod(0o644)
        assert gate.main(["--log", str(log), "--gate", OK]) == 0
        assert _mode(log) == 0o644
        assert log.read_text(encoding="utf-8").startswith("earlier\n")

    def test_dev_null_is_still_a_log(self):
        assert gate.main(["--log", "/dev/null", "--gate", OK, "--then", _python("")]) == 0

    def test_a_fifo_is_still_a_log(self, tmp_path):
        fifo = tmp_path / "log.fifo"
        os.mkfifo(fifo)
        # Held open for reading, so no open of the writer blocks; the output fits the pipe buffer.
        reader = os.open(fifo, os.O_RDONLY | os.O_NONBLOCK)
        try:
            done = subprocess.run([sys.executable, gate.__file__, "--log", str(fifo), "--gate", OK],
                                  capture_output=True, text=True, timeout=60, check=False)
            assert done.returncode == 0, done.stderr
            assert "ALL GATES PASSED" in os.read(reader, 65536).decode("utf-8")
        finally:
            os.close(reader)


def test_the_help_says_the_log_is_not_masked(capsys):
    with pytest.raises(SystemExit):
        gate.main(["--help"])
    assert "keep secrets off the command line" in " ".join(capsys.readouterr().out.split())


# --- a gate that never ends is ended, and reported as timed out ---------------------------------

_SLEEPS = "import time\nprint('gate ' + 'is up', flush=True)\ntime.sleep(60)\n"
_LEAVES_A_CHILD_ON_THE_PIPE = (
    "import subprocess, sys\n"
    "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'],"
    " start_new_session=True)\n"
    "open(sys.argv[1], 'w').write(str(child.pid))\n"
)


class TestAGateThatNeverEndsIsEnded:
    """A gate waiting on a stdin nobody writes to ran for ten hours, and a background job that
    never ends sends no completion notice. Each test bounds the elapsed time: a mutant that waits
    for the 60-second sleeper still returns the same report."""

    def test_it_is_reported_as_timed_out_and_red_within_the_limit(self, tmp_path):
        began = time.monotonic()
        report = gate.run_gates([("hangs", [sys.executable, "-c", _SLEEPS])], tmp_path / "g.log",
                                limit_s=6)
        assert time.monotonic() - began < 30
        assert not report.ok
        assert report.results[0].timed_out_after == 6
        text = gate.format_report(report, "g.log")
        assert "  [FAIL] hangs (rc=124, timed out after 0.1 min" in text
        assert "--timeout" in text

    def test_the_log_keeps_the_output_and_says_why_it_ends(self, tmp_path):
        log = tmp_path / "g.log"
        gate.run_gates([("hangs", [sys.executable, "-c", _SLEEPS])], log, limit_s=6)
        written = log.read_text(encoding="utf-8")
        assert written.index("gate is up") < written.index("timed out after 0.1 min")

    def test_a_process_the_gate_started_is_ended_too(self, tmp_path):
        pid_file = tmp_path / "beat"
        beats = ("import pathlib, sys, time\n"
                 "while True:\n"
                 "    pathlib.Path(sys.argv[1]).write_text(str(time.time()))\n"
                 "    time.sleep(0.1)\n")
        starts_it = ("import subprocess, sys\n"
                     "subprocess.run([sys.executable, '-c', sys.argv[1], sys.argv[2]])\n")
        gate.run_gates([("tree", [sys.executable, "-c", starts_it, beats, str(pid_file)])],
                       tmp_path / "g.log", limit_s=8)
        last = pid_file.read_text(encoding="utf-8")         # it did run
        time.sleep(1)
        assert pid_file.read_text(encoding="utf-8") == last

    @pytest.mark.skipif(sys.platform == "win32", reason="an orphan in its own session is POSIX")
    def test_an_orphan_holding_the_output_open_does_not_hold_the_runner(self, tmp_path, monkeypatch):
        """The gate itself exits 0 at once; its orphan is out of reach and keeps the pipe."""
        import signal  # noqa: PLC0415 - SIGKILL is POSIX only

        monkeypatch.setattr(gate, "_DRAIN_S", 1)
        pid_file = tmp_path / "pid"
        began = time.monotonic()
        try:
            report = gate.run_gates(
                [("orphan", [sys.executable, "-c", _LEAVES_A_CHILD_ON_THE_PIPE, str(pid_file)])],
                tmp_path / "g.log", limit_s=3)
            assert time.monotonic() - began < 25
            assert report.results[0].timed_out_after == 3
        finally:
            with contextlib.suppress(ProcessLookupError):  # gone: the runner waited for it
                os.kill(int(pid_file.read_text(encoding="utf-8")), signal.SIGKILL)

    def test_later_gates_still_run_and_the_follow_up_does_not(self, tmp_path, capsys):
        mark = tmp_path / "followed"
        code = gate.main(["--log", str(tmp_path / "g.log"), "--timeout", "0.05",
                          "--gate", quoted(sys.executable, "-c", "import time; time.sleep(60)"),
                          "--gate", OK, "--name", "after",
                          "--then", quoted(sys.executable, "-c", f"open({str(mark)!r}, 'w')")])
        assert code == 124
        assert "  [PASS] after (rc=0)" in capsys.readouterr().out
        assert not mark.exists()

    def test_a_gate_that_exits_124_itself_is_not_called_timed_out(self, tmp_path):
        report = gate.run_gates([("own", [sys.executable, "-c", "raise SystemExit(124)"])],
                                tmp_path / "g.log")
        assert report.results[0].timed_out_after is None
        assert "timed out" not in gate.format_report(report, "g.log")

    @pytest.mark.parametrize(("argv", "seconds"), [
        ([], 3600), (["--timeout", "90"], 5400), (["--timeout", "0.5"], 30), (["--timeout", "0"], None),
    ])
    def test_the_option_is_minutes_with_an_hour_as_the_default(self, tmp_path, monkeypatch, argv,
                                                               seconds):
        seen = []
        real = gate.run_gates

        def spy(*args, **kwargs):
            seen.append(kwargs["limit_s"])
            return real(*args, **kwargs)

        monkeypatch.setattr(gate, "run_gates", spy)
        assert gate.main(["--log", str(tmp_path / "g.log"), *argv, "--gate", OK]) == 0
        assert seen == [seconds]

    def test_no_limit_really_waits_for_the_gate(self, tmp_path):
        report = gate.run_gates([("ok", [sys.executable, "-c", "import time; time.sleep(1)"])],
                                tmp_path / "g.log", limit_s=None)
        assert report.ok

    @pytest.mark.parametrize("value", ["-1", "nan", "inf", "soon", "10081"])
    def test_a_limit_that_is_no_usable_number_is_a_usage_error(self, tmp_path, capsys, value):
        with pytest.raises(SystemExit) as stop:
            gate.main(["--log", str(tmp_path / "g.log"), f"--timeout={value}", "--gate", OK])
        assert stop.value.code == 2
        err = capsys.readouterr().err
        assert "--timeout" in err and "unrecognized" not in err
