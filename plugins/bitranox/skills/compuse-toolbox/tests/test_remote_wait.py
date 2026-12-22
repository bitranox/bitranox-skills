"""Tests for remote_wait.py - poll a remote file over ssh until a marker shows.

The remote side is reached through the `--ssh` program seam: a fake ssh (written per test) runs
the remote command LOCALLY - `sh -c` for a POSIX host, the local `pwsh` for an -EncodedCommand -
so the read command the tool builds is executed for real. On Windows the fake is started through
a .cmd launcher, since CreateProcess cannot start a shebang script. The loop's timing goes through
the injected `clock` and `sleep`, the only other seam.
"""

from __future__ import annotations

import base64
import getpass
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import cast

import pytest
import remote_wait as R

FAKE_SSH = """import json, os, subprocess, sys
from pathlib import Path
args = sys.argv[1:]
if args[:1] == ["-G"]:
    user = os.environ.get("FAKE_SSH_CONFIG_USER")
    if not user:
        sys.exit(255)
    print("user " + user)
    print("hostname " + args[1])
    sys.exit(0)
state = Path({state!r})
calls = int(state.read_text()) if state.exists() else 0
state.write_text(str(calls + 1))
if calls < int(os.environ.get("FAKE_SSH_FAIL_FIRST", "0")):
    sys.stderr.write("ssh: connect to host guest port 22: Connection refused\\n")
    sys.exit(255)
with open({argv_log!r}, "a", encoding="utf-8") as log:
    log.write(json.dumps(args) + "\\n")
host = next(arg for arg in args if arg.split("@")[-1] == "guest")
remote = args[args.index(host) + 1:]
if "-EncodedCommand" in remote:
    done = subprocess.run(["pwsh", "-NoProfile", "-NonInteractive", "-EncodedCommand", remote[-1]])
else:
    done = subprocess.run(["sh", "-c", remote[-1]])
sys.exit(done.returncode)
"""

# The POSIX read command is run by a local `sh` with base64, head and tail over a native path;
# a Windows host is reached with --windows instead, which the pwsh tests cover.
posix_read = pytest.mark.skipif(os.name == "nt", reason="the POSIX read command needs a local sh")
needs_pwsh = pytest.mark.skipif(
    shutil.which("pwsh") is None, reason="needs a local pwsh to run the Windows read command"
)


def fake_ssh(tmp_path: Path) -> Path:
    script = tmp_path / "fake_ssh.py"
    script.write_text(
        FAKE_SSH.format(state=str(tmp_path / "calls"), argv_log=str(tmp_path / "argv.log")),
        encoding="utf-8",
    )
    if os.name == "nt":
        launcher = tmp_path / "fake_ssh.cmd"
        launcher.write_text(f'@"{sys.executable}" "{script}" %*\r\n', encoding="utf-8")
        return launcher
    launcher = tmp_path / "fake_ssh"
    launcher.write_text(
        f"#!{sys.executable}\n" + script.read_text(encoding="utf-8"), encoding="utf-8"
    )
    launcher.chmod(0o755)
    return launcher


def ssh_calls(tmp_path: Path) -> list[list[str]]:
    log = tmp_path / "argv.log"
    if not log.exists():
        return []
    return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]


def no_sleep(_: float) -> None:
    return None


def run_cli(tmp_path: Path, *argv: str) -> int:
    # A poll cap on every call, so a regression that never matches fails instead of polling for
    # an hour.
    cap = [] if "--max-polls" in argv else ["--max-polls", "20"]
    return R.main(
        ["guest", *argv, *cap, "--ssh", str(fake_ssh(tmp_path)), "--key", "/nonexistent/k"],
        sleep=no_sleep,
    )


# ---- matching ----


@posix_read
def test_waits_until_the_marker_line_appears(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    log = tmp_path / "job.log"
    log.write_text("START\nworking\n", encoding="utf-8")
    appended = iter(["step 2\n", "DONE rc=0\n"])

    def grow(_: float) -> None:
        with log.open("a", encoding="utf-8") as out:
            out.write(next(appended))

    code = R.main(
        [
            "guest",
            str(log),
            "--marker",
            r"^DONE rc=\d+$",
            "--max-polls",
            "5",
            "--ssh",
            str(fake_ssh(tmp_path)),
            "--key",
            "/k",
        ],
        sleep=grow,
    )
    out, err = capsys.readouterr()
    assert code == 0
    assert out.splitlines()[-1] == "DONE rc=0"
    assert "matched after 3 poll(s)" in err


@posix_read
def test_without_a_marker_any_content_ends_the_wait(tmp_path: Path) -> None:
    log = tmp_path / "out.txt"
    log.write_text("anything\n", encoding="utf-8")
    assert run_cli(tmp_path, str(log)) == 0


@posix_read
def test_an_empty_file_is_not_a_match(tmp_path: Path) -> None:
    log = tmp_path / "out.txt"
    log.write_text("", encoding="utf-8")
    assert run_cli(tmp_path, str(log), "--max-polls", "2") == 1


@posix_read
def test_a_missing_file_keeps_waiting_and_is_not_an_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = run_cli(tmp_path, str(tmp_path / "not-yet.log"), "--max-polls", "3", "--json")
    doc = json.loads(capsys.readouterr().out)
    data = doc["data"]
    assert code == 1
    assert doc["ok"] is True  # the wait ran; only exit 2 is ok false
    assert data["outcome"] == "timeout"
    assert data["reads"] == 3


@posix_read
def test_the_fail_marker_ends_the_wait_as_a_failure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    log = tmp_path / "job.log"
    log.write_text("START\nVERDICT=FAILED 0x800f0915\n", encoding="utf-8")
    code = run_cli(
        tmp_path,
        str(log),
        "--marker",
        "^VERDICT=OK",
        "--fail-marker",
        "^VERDICT=FAILED.*$",
        "--json",
    )
    data = json.loads(capsys.readouterr().out)["data"]
    assert code == 1
    assert data["outcome"] == "failed"
    assert data["matched"] == "VERDICT=FAILED 0x800f0915"


@posix_read
def test_new_only_ignores_a_marker_left_by_an_earlier_run(tmp_path: Path) -> None:
    log = tmp_path / "job.log"
    log.write_text("START\nDONE\n", encoding="utf-8")  # the previous run's, same marker
    appended = iter(["START\n", "DONE\n"])

    def grow(_: float) -> None:
        with log.open("a", encoding="utf-8") as out:
            out.write(next(appended))

    argv = [
        "guest",
        str(log),
        "--marker",
        "^DONE$",
        "--ssh",
        str(fake_ssh(tmp_path)),
        "--key",
        "/k",
    ]
    assert R.main([*argv, "--max-polls", "1"], sleep=no_sleep) == 0  # the trap, without the flag
    assert R.main([*argv, "--new-only", "--max-polls", "1"], sleep=no_sleep) == 1
    assert R.main([*argv, "--new-only", "--max-polls", "5"], sleep=grow) == 0


@posix_read
def test_new_only_reads_a_truncated_log_from_its_start(tmp_path: Path) -> None:
    log = tmp_path / "job.log"
    log.write_text("old run line one\nold run line two\n", encoding="utf-8")

    def rotate(_: float) -> None:
        log.write_text("DONE\n", encoding="utf-8")

    argv = [
        "guest",
        str(log),
        "--marker",
        "^DONE$",
        "--new-only",
        "--ssh",
        str(fake_ssh(tmp_path)),
        "--key",
        "/k",
    ]
    assert R.main([*argv, "--max-polls", "2"], sleep=rotate) == 0


# ---- transient ssh failures ----


@posix_read
def test_ssh_failures_are_retried_not_read_as_no_marker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("FAKE_SSH_FAIL_FIRST", "3")
    log = tmp_path / "job.log"
    log.write_text("DONE\n", encoding="utf-8")
    code = run_cli(tmp_path, str(log), "--marker", "^DONE$", "--json")
    data = json.loads(capsys.readouterr().out)["data"]
    assert code == 0
    assert data["transient_failures"] == 3
    assert data["polls"] == 4


def test_max_transient_gives_up_as_unreachable_with_exit_2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("FAKE_SSH_FAIL_FIRST", "99")
    code = run_cli(tmp_path, str(tmp_path / "x.log"), "--max-transient", "2", "--json")
    doc = json.loads(capsys.readouterr().out)
    data = doc["data"]
    assert code == 2
    assert doc["ok"] is False
    assert data["outcome"] == "unreachable"
    assert data["polls"] == 3
    assert "Connection refused" in data["last_error"]


def test_a_host_never_reached_before_the_deadline_is_unreachable(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("FAKE_SSH_FAIL_FIRST", "99")
    assert run_cli(tmp_path, str(tmp_path / "x.log"), "--max-polls", "3") == 2


def test_a_read_error_other_than_ssh_is_an_error() -> None:
    replies = iter([R.Reply(1, b"", "base64: read error: Is a directory")])
    result = R.wait_for_marker(
        R.Transport("guest"), R.WaitSpec(path="p"), run=lambda argv: next(replies), sleep=no_sleep
    )
    assert result.outcome == "error"
    assert result.exit_code == 2


# ---- the deadline ----


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds


def test_the_deadline_bounds_the_number_of_reads() -> None:
    clock = FakeClock()
    absent = R.Reply(R.ABSENT, b"", "")
    result = R.wait_for_marker(
        R.Transport("guest"),
        R.WaitSpec(path="p", timeout=60, interval=15),
        run=lambda argv: absent,
        clock=clock,
        sleep=clock.sleep,
    )
    assert result.outcome == "timeout"
    assert result.polls == 5  # t=0, 15, 30, 45, 60; the next read would land past t=60
    assert result.elapsed == 60.0


# ---- the read command and decoding ----


@posix_read
def test_posix_read_quotes_a_path_with_spaces_and_quotes(tmp_path: Path) -> None:
    log = tmp_path / "it's a log.txt"
    log.write_text("DONE\n", encoding="utf-8")
    assert run_cli(tmp_path, str(log), "--marker", "^DONE$") == 0


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "utf-16"])
def test_decode_text_reads_powershell_encodings(encoding: str) -> None:
    text = "START\r\nfertig " + chr(0x00E4) + "\r\nDONE\r\n"
    assert R.decode_text(text.encode(encoding)) == text


@needs_pwsh
def test_windows_read_command_runs_under_powershell_and_decodes_a_utf16_log(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    log = tmp_path / "it's marker.log"
    log.write_bytes("START\r\nDONE token-1\r\n".encode("utf-16"))
    code = run_cli(tmp_path, str(log), "--windows", "--marker", r"^DONE token-1\r?$", "--json")
    data = json.loads(capsys.readouterr().out)["data"]
    assert code == 0, data
    assert data["tail"] == ["START", "DONE token-1"]


@needs_pwsh
def test_windows_read_command_reports_a_missing_file_as_absent(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = run_cli(
        tmp_path, str(tmp_path / "missing.log"), "--windows", "--max-polls", "1", "--json"
    )
    data = json.loads(capsys.readouterr().out)["data"]
    assert code == 1
    assert data["outcome"] == "timeout"
    assert data["reads"] == 1


def test_encoded_powershell_round_trips_the_script() -> None:
    argv = R.encoded_powershell("Write-Output 'a & b | c'")
    assert argv[:4] == ["powershell", "-NoProfile", "-NonInteractive", "-EncodedCommand"]
    assert base64.b64decode(argv[4]).decode("utf-16-le").endswith("\nWrite-Output 'a & b | c'")


def test_ps_literal_doubles_single_quotes() -> None:
    assert R.ps_literal("C:\\it's") == "'C:\\it''s'"


@pytest.mark.parametrize("quote", ["'", *map(chr, (0x2018, 0x2019, 0x201A, 0x201B))])
def test_ps_literal_doubles_every_character_powershell_reads_as_a_single_quote(quote) -> None:
    assert R.ps_literal(f"a{quote}; whoami") == f"'a{quote * 2}; whoami'"


@pytest.mark.skipif(shutil.which("pwsh") is None, reason="needs a local pwsh")
@pytest.mark.parametrize("quote", ["'", *map(chr, (0x2018, 0x2019, 0x201A, 0x201B))])
def test_a_quote_in_a_path_never_runs_as_powershell(quote) -> None:
    path = f"a{quote}; Write-Output INJECTED; {quote}b"
    argv = R.encoded_powershell(f"$p = {R.ps_literal(path)}; $p.Length")
    done = subprocess.run(["pwsh", *argv[1:]], capture_output=True, text=True, check=True)
    assert done.stdout.split() == [str(len(path))]


# ---- keys and argv ----


def test_ssh_argv_offers_every_key_alone_with_batch_mode() -> None:
    argv = R.Transport("admin@h", ("/a", "/b")).ssh_argv("cmd")
    assert argv[0] == "ssh"
    assert "BatchMode=yes" in argv
    assert argv[argv.index("IdentitiesOnly=yes") - 1] == "-o"
    assert argv[argv.index("/a") - 1] == "-i"
    assert argv[argv.index("/b") - 1] == "-i"
    assert argv[-2:] == ["admin@h", "cmd"]


def test_without_a_key_ssh_argv_leaves_ssh_its_own_identities() -> None:
    argv = R.Transport("admin@h").ssh_argv("cmd")
    assert "BatchMode=yes" in argv
    assert "IdentitiesOnly=yes" not in argv
    assert "-i" not in argv


def test_explicit_keys_win_and_no_fleet_key_is_looked_up(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fleet = tmp_path / "alice.key"
    fleet.write_text("key", encoding="utf-8")
    monkeypatch.setenv("FLEET_SSH_KEY_CANDIDATES", str(tmp_path / "{user}.key"))

    def no_ssh(argv: object) -> R.Reply:
        raise AssertionError(f"ssh was asked: {argv}")

    keys = R.resolve_keys("alice@h", ["/opt/k1", "/opt/k2", "/opt/k1"], run=no_ssh)
    assert keys == ("/opt/k1", "/opt/k2")


def test_the_fleet_key_template_from_the_environment_is_resolved_for_the_host_user(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fleet = tmp_path / "alice.key"
    fleet.write_text("key", encoding="utf-8")
    missing = tmp_path / "missing-{user}.key"
    monkeypatch.setenv(
        "FLEET_SSH_KEY_CANDIDATES", os.pathsep.join([str(missing), str(tmp_path / "{user}.key")])
    )
    assert R.resolve_keys("alice@h", []) == (os.path.normpath(str(fleet)),)


def test_no_fleet_key_found_is_no_key_and_no_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FLEET_SSH_KEY_CANDIDATES", str(tmp_path / "{user}.key"))
    assert R.resolve_keys("alice@h", []) == ()


def test_a_bare_host_takes_its_user_from_ssh_config_through_the_ssh_program(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_SSH_CONFIG_USER", "bob")
    assert R.key_user("guest", ssh=str(fake_ssh(tmp_path))) == "bob"


def test_a_bare_host_with_no_configured_user_falls_back_to_this_account(tmp_path: Path) -> None:
    def refuses(argv: object) -> R.Reply:
        return R.Reply(255, b"", "no config")

    assert R.key_user("guest", run=refuses) == getpass.getuser()


@posix_read
def test_the_fleet_key_for_the_login_user_is_offered_alone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    log = tmp_path / "out.txt"
    log.write_text("DONE\n", encoding="utf-8")
    fleet = tmp_path / "bob.key"
    fleet.write_text("key", encoding="utf-8")
    monkeypatch.setenv("FLEET_SSH_KEY_CANDIDATES", str(tmp_path / "{user}.key"))
    monkeypatch.setenv("FAKE_SSH_CONFIG_USER", "bob")
    code = R.main(
        ["guest", str(log), "--max-polls", "2", "--ssh", str(fake_ssh(tmp_path))], sleep=no_sleep
    )
    assert code == 0
    (argv,) = ssh_calls(tmp_path)
    assert argv[argv.index("-i") + 1] == os.path.normpath(str(fleet))
    assert argv.count("-i") == 1
    assert "IdentitiesOnly=yes" in argv


@posix_read
def test_with_no_key_resolved_ssh_keeps_its_own_identities(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    log = tmp_path / "out.txt"
    log.write_text("DONE\n", encoding="utf-8")
    monkeypatch.setenv("FLEET_SSH_KEY_CANDIDATES", str(tmp_path / "{user}.key"))
    code = R.main(
        ["admin@guest", str(log), "--max-polls", "2", "--json", "--ssh", str(fake_ssh(tmp_path))],
        sleep=no_sleep,
    )
    doc = json.loads(capsys.readouterr().out)
    assert (code, doc["ok"], doc["data"]["keys"]) == (0, True, [])
    (argv,) = ssh_calls(tmp_path)
    assert "-i" not in argv
    assert "IdentitiesOnly=yes" not in argv
    assert "BatchMode=yes" in argv


def test_an_ssh_program_that_cannot_start_is_exit_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = R.main(
        [
            "admin@guest",
            "/x",
            "--key",
            "/opt/k",
            "--max-polls",
            "1",
            "--json",
            "--ssh",
            str(tmp_path / "no-such-ssh"),
        ],
        sleep=no_sleep,
    )
    doc = json.loads(capsys.readouterr().out)
    assert (code, doc["ok"]) == (2, False)
    assert doc["error"].startswith("cannot run ")


def test_a_bad_regex_is_a_usage_error_with_exit_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run_cli(tmp_path, "/x", "--marker", "(", "--json") == 2
    assert json.loads(capsys.readouterr().out)["ok"] is False


def test_an_unknown_option_answers_in_json_with_exit_2(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as raised:
        R.main(["guest", "/x", "--bogus", "--json"])
    assert raised.value.code == 2
    doc = json.loads(capsys.readouterr().out)
    assert (doc["ok"], doc["command"]) == (False, "remote_wait")
    assert "--bogus" in doc["error"]


# ---- each poll ships only what is new, not the whole file ----
# A marker log that grows to tens of MB, polled every 30 s for two hours, would otherwise ship
# the whole file as base64 on every poll (240 x 26.7 MB for a 20 MB log).


class CountingRun:
    """The real runner, counting the stdout bytes every read brings back."""

    def __init__(self) -> None:
        self.bytes: list[int] = []

    def __call__(self, argv):
        reply = R.run_process(argv)
        self.bytes.append(len(reply.stdout))
        return reply


def _bytes_shipped(
    tmp_path: Path, *, windows: bool, size: int, polls: int
) -> tuple[list[int], int]:
    log = tmp_path / "big.log"
    line = "x" * 99 + "\n"
    payload = line * (size // len(line))
    log.write_bytes(payload.encode("utf-16" if windows else "utf-8"))

    def grow(_: float) -> None:
        with log.open("ab") as out:
            out.write("tick\n".encode("utf-16-le" if windows else "utf-8"))

    counting = CountingRun()
    argv = [
        "guest",
        str(log),
        "--marker",
        "^NEVER$",
        "--max-polls",
        str(polls),
        "--ssh",
        str(fake_ssh(tmp_path)),
        "--key",
        "/k",
        "--json",
    ]
    if windows:
        argv.append("--windows")
    assert R.main(argv, run=counting, sleep=grow) == 1
    return counting.bytes, log.stat().st_size


@posix_read
def test_later_polls_ship_only_the_appended_bytes_posix(tmp_path: Path) -> None:
    shipped, size = _bytes_shipped(tmp_path, windows=False, size=200_000, polls=6)
    assert shipped[0] >= size  # the first read must see the existing content
    assert max(shipped[1:]) < 1000  # each later read carries only the 5 new bytes
    assert sum(shipped) < 2 * size * 4 // 3  # total ~ one base64 copy, not one per poll


@needs_pwsh
def test_later_polls_ship_only_the_appended_bytes_windows(tmp_path: Path) -> None:
    shipped, size = _bytes_shipped(tmp_path, windows=True, size=200_000, polls=4)
    assert shipped[0] >= size
    assert max(shipped[1:]) < 1000
    assert sum(shipped) < 2 * size * 4 // 3


@posix_read
def test_new_only_does_not_ship_the_old_content(tmp_path: Path) -> None:
    log = tmp_path / "big.log"
    log.write_text(("y" * 99 + "\n") * 2000, encoding="utf-8")  # 200 KB of an earlier run
    counting = CountingRun()
    code = R.main(
        [
            "guest",
            str(log),
            "--marker",
            "^NEVER$",
            "--new-only",
            "--max-polls",
            "3",
            "--ssh",
            str(fake_ssh(tmp_path)),
            "--key",
            "/k",
            "--json",
        ],
        run=counting,
        sleep=no_sleep,
    )
    assert code == 1
    assert max(counting.bytes) < 200_000 // 2


@posix_read
def test_a_marker_line_written_across_two_polls_still_matches(tmp_path: Path) -> None:
    log = tmp_path / "job.log"
    log.write_text("START\nDO", encoding="utf-8")
    appended = iter(["NE rc=0\n"])

    def grow(_: float) -> None:
        with log.open("a", encoding="utf-8") as out:
            out.write(next(appended))

    code = R.main(
        [
            "guest",
            str(log),
            "--marker",
            r"^DONE rc=\d+$",
            "--max-polls",
            "3",
            "--ssh",
            str(fake_ssh(tmp_path)),
            "--key",
            "/k",
        ],
        sleep=grow,
    )
    assert code == 0


@posix_read
def test_a_multibyte_character_split_across_polls_decodes_whole(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    log = tmp_path / "job.log"
    umlaut = chr(0x00E4).encode("utf-8")
    log.write_bytes(b"fertig " + umlaut[:1])
    appended = iter([umlaut[1:] + b"\nDONE\n"])

    def grow(_: float) -> None:
        with log.open("ab") as out:
            out.write(next(appended))

    code = R.main(
        [
            "guest",
            str(log),
            "--marker",
            "^DONE$",
            "--max-polls",
            "3",
            "--json",
            "--ssh",
            str(fake_ssh(tmp_path)),
            "--key",
            "/k",
        ],
        sleep=grow,
    )
    data = json.loads(capsys.readouterr().out)["data"]
    assert code == 0
    assert data["tail"] == ["fertig " + chr(0x00E4), "DONE"]


@needs_pwsh
def test_a_growing_utf16_log_matches_and_tails_across_polls(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    log = tmp_path / "job.log"
    log.write_bytes("START\r\n".encode("utf-16"))
    appended = iter(["step\r\n", "DONE token-2\r\n"])

    def grow(_: float) -> None:
        with log.open("ab") as out:
            out.write(next(appended).encode("utf-16-le"))

    code = R.main(
        [
            "guest",
            str(log),
            "--windows",
            "--marker",
            r"^DONE token-2\r?$",
            "--max-polls",
            "4",
            "--json",
            "--ssh",
            str(fake_ssh(tmp_path)),
            "--key",
            "/k",
        ],
        sleep=grow,
    )
    data = json.loads(capsys.readouterr().out)["data"]
    assert code == 0, data
    assert data["tail"] == ["START", "step", "DONE token-2"]


@posix_read
def test_new_only_still_tails_the_end_of_the_old_content(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    log = tmp_path / "job.log"
    log.write_text("".join(f"line {i}\n" for i in range(5000)), encoding="utf-8")
    code = R.main(
        [
            "guest",
            str(log),
            "--marker",
            "^NEVER$",
            "--new-only",
            "--max-polls",
            "1",
            "--tail",
            "3",
            "--json",
            "--ssh",
            str(fake_ssh(tmp_path)),
            "--key",
            "/k",
        ],
        sleep=no_sleep,
    )
    data = json.loads(capsys.readouterr().out)["data"]
    assert code == 1
    assert data["tail"] == ["line 4997", "line 4998", "line 4999"]


@pytest.mark.parametrize("outcome", ["matchd", "Matched", ""])
def test_a_mistyped_outcome_is_refused_never_read_as_exit_2(outcome: str) -> None:
    """exit 2 means 'could not tell'; a typo must not turn a decided wait into that silently."""
    result = R.WaitResult(R.WaitOutcome.MATCHED)
    result.outcome = cast("R.WaitOutcome", outcome)  # a caller that bypasses the enum
    with pytest.raises(ValueError, match="outcome"):
        _ = result.exit_code


def test_every_outcome_has_an_exit_code_and_the_summary_prints_the_wire_string(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert {o: R.WaitResult(o).exit_code for o in R.WaitOutcome} == {
        R.WaitOutcome.MATCHED: 0,
        R.WaitOutcome.FAILED: 1,
        R.WaitOutcome.TIMEOUT: 1,
        R.WaitOutcome.UNREACHABLE: 2,
        R.WaitOutcome.ERROR: 2,
    }
    R.report(R.WaitResult(R.WaitOutcome.TIMEOUT, polls=3), as_json=True)
    captured = capsys.readouterr()
    assert '"outcome": "timeout"' in captured.out
    assert captured.err.startswith("remote_wait: timeout after 3 poll(s)")
