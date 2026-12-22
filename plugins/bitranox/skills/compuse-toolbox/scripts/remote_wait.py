# /// script
# requires-python = ">=3.14"
# ///
"""Wait over ssh until a file on a remote host shows a marker, then print its tail.

The chore this ends: "poll that log on the remote host until it says DONE (or VERDICT=, or
anything at all), cap the wait, and show me the end of it", hand-rolled again for every launch,
verdict, reboot and marker watch, each copy re-deriving the same ssh, poll and cap logic and
carrying the same defects:

* an ssh failure (exit 255: the host is rebooting, the network blipped) read as "no marker yet"
  or aborted the wait, when it is neither; here it is TRANSIENT, retried until the deadline or
  until `--max-transient` consecutive failures, and never confused with a missing file;
* a log that survives from an EARLIER run already holds the marker, so the wait "finished" at
  once; `--new-only` matches only text appended after the first successful read;
* a Windows log written by `Add-Content -Encoding UTF8` (BOM) or by PowerShell 5.1 `>` (UTF-16)
  is unreadable as plain text over ssh; the file is fetched as BASE64 and decoded by its BOM;
* a wait that never reached the host at all must not read like a wait that simply ran out of time.

markerwatch.py follows a log on the machine it runs on; this one reads a file on another host
over ssh, a poll at a time.

    uv run scripts/remote_wait.py admin@host /var/log/job.log --marker '^DONE rc=\\d+$'
    uv run scripts/remote_wait.py admin@winhost 'C:\\ProgramData\\job\\marker.log' --windows \\
        --marker '^\\S+ DONE ' --fail-marker '^\\S+ ERROR ' --timeout 7200 --interval 30
    uv run scripts/remote_wait.py host /tmp/out.txt                 # no --marker: any content

Without `--marker` the file only has to exist and be non-empty. `--fail-marker` ends the wait
early as a failure (a verdict line saying FAILED). The regexes are Python `re` with MULTILINE, so
`^`/`$` anchor each line; make the marker unique to completion (a decorative `====` also matches
the start banner).

Keys: every `--key` given (repeatable), else the first READABLE key fleet_ssh.py resolves for the
login user (its FLEET_SSH_KEY_CANDIDATES templates, or its built-in default), else none, and ssh
uses its own identities. The login user is the one written in `user@host`, else the `User` ssh's
config gives the host (`ssh -G`, which does not connect), else the local account. A key that is
given or resolved is offered with `IdentitiesOnly=yes`, so ssh tries no other; BatchMode is
always on, so a refused key fails instead of prompting.

Exit codes: 0 the marker matched; 1 the fail-marker matched, or the deadline or poll cap passed
without a match; 2 error (a usage error, a read that failed for a reason other than ssh itself,
ssh that cannot be started, or a host that never answered once). `--json` prints
{ok, command, data, skipped} on every exit, ok being false only on exit 2; diagnostics go to
stderr.

Decisions:
    - A host that never answered once is exit 2 (`unreachable`), never a timeout. Why: a timeout
      says the file never showed the marker, which nobody looked at. Evidence: argued. Reopen if:
      never. Pinned by:
      tests/test_remote_wait.py::test_a_host_never_reached_before_the_deadline_is_unreachable
    - Without --key, ONE key is offered, the one fleet_ssh.py resolves, and with no such key
      none, leaving ssh its own identities. Why: the key paths belong to whoever deploys the
      tool, so they are configured in one place (FLEET_SSH_KEY_CANDIDATES) for both jigs, and
      IdentitiesOnly without a key would turn off the agent and default keys a user relies on.
      Evidence: argued. Reopen if: a fleet needs several fallback keys per user. Pinned by:
      tests/test_remote_wait.py::test_with_no_key_resolved_ssh_keeps_its_own_identities,
      tests/test_remote_wait.py::test_the_fleet_key_for_the_login_user_is_offered_alone
"""

from __future__ import annotations

import argparse
import base64
import codecs
import functools
import getpass
import re
import shlex
import subprocess
import sys
import time
from collections import deque
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, field
from enum import StrEnum
from typing import Any

import fleet_ssh
from _cli_envelope import EXIT_ERROR, EnvelopeArgumentParser, emit, run_guarded

__all__ = [
    "ABSENT",
    "Reply",
    "Transport",
    "WaitError",
    "WaitOutcome",
    "WaitResult",
    "WaitSpec",
    "decode_text",
    "encoded_powershell",
    "key_user",
    "main",
    "ps_literal",
    "read_command",
    "resolve_keys",
    "run_process",
    "wait_for_marker",
]

COMMAND = "remote_wait"
SSH_OPTIONS = (
    "-o",
    "BatchMode=yes",
    "-o",
    "PreferredAuthentications=publickey",
    "-o",
    "ConnectTimeout=15",
    "-o",
    "ServerAliveInterval=15",
    "-o",
    "ServerAliveCountMax=2",
)
SSH_FAILED = 255
# The remote read exits this when the file does not exist yet, so "absent" is never mistaken for
# an ssh failure (255) or a read error (anything else).
ABSENT = 3


class WaitError(Exception):
    """A refusal or a failure to answer; its message is the whole story (exit 2)."""


@dataclass(frozen=True)
class Reply:
    """What one remote command returned."""

    returncode: int
    stdout: bytes
    stderr: str


Runner = Callable[[Sequence[str]], Reply]


def run_process(argv: Sequence[str], *, timeout: float = 120) -> Reply:
    """Run argv and capture its bytes; a local timeout reads as an ssh failure (it is transient).

    Raises WaitError when the program cannot be started at all.
    """
    try:
        done = subprocess.run(list(argv), capture_output=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired:
        return Reply(SSH_FAILED, b"", f"timed out after {timeout:.0f}s")
    except OSError as exc:
        raise WaitError(f"cannot run {argv[0]}: {exc}") from None
    return Reply(done.returncode, done.stdout, done.stderr.decode("utf-8", "replace"))


# ---- ssh ----


@dataclass(frozen=True)
class Transport:
    """How to reach one host: the ssh program, the keys and the target."""

    host: str
    keys: tuple[str, ...] = ()
    ssh: str = "ssh"

    def _key_options(self) -> list[str]:
        if not self.keys:
            return []
        # Only with a key: on its own IdentitiesOnly would leave ssh no identity at all.
        return ["-o", "IdentitiesOnly=yes", *(part for key in self.keys for part in ("-i", key))]

    def ssh_argv(self, *remote: str) -> list[str]:
        return [self.ssh, *SSH_OPTIONS, *self._key_options(), self.host, *remote]


def _config_runner(ssh: str, run: Runner) -> Callable[..., subprocess.CompletedProcess[str]]:
    """fleet_ssh.ssh_config_user's runner, answered by the --ssh program through `run`."""

    def call(argv: Sequence[str], **_: object) -> subprocess.CompletedProcess[str]:
        reply = run([ssh, *argv[1:]])
        return subprocess.CompletedProcess(
            list(argv), reply.returncode, reply.stdout.decode("utf-8", "replace"), reply.stderr
        )

    return call


def key_user(host: str, *, ssh: str = "ssh", run: Runner = run_process) -> str | None:
    """Whom ssh will log in as: the user in `user@host`, else ssh's config, else this account.

    None when none of the three can say; that only means no fleet key is looked up.
    """
    if "@" in host:
        return host.split("@", 1)[0] or None
    configured = fleet_ssh.ssh_config_user(host, run=_config_runner(ssh, run))
    if configured:
        return configured
    try:
        return getpass.getuser()
    except OSError:
        return None


def resolve_keys(
    host: str, given: Sequence[str], *, ssh: str = "ssh", run: Runner = run_process
) -> tuple[str, ...]:
    """Every --key given, else the fleet key fleet_ssh resolves for the login user, else none."""
    if given:
        return tuple(dict.fromkeys(given))
    user = key_user(host, ssh=ssh, run=run)
    key = fleet_ssh.resolve_key(user) if user else None
    return (key,) if key else ()


def encoded_powershell(script: str) -> list[str]:
    """A remote command running `script` in Windows PowerShell with nothing for cmd.exe to parse.

    Windows OpenSSH hands the command to cmd.exe, which eats quotes, pipes and ampersands before
    PowerShell sees anything; -EncodedCommand carries the script as base64 of UTF-16LE.
    """
    # Progress records would otherwise reach stderr as CLIXML and bury a real error message.
    script = "$ProgressPreference = 'SilentlyContinue'\n" + script
    payload = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    return ["powershell", "-NoProfile", "-NonInteractive", "-EncodedCommand", payload]


_PS_QUOTES = re.compile("['\\u2018\\u2019\\u201a\\u201b]")


def ps_literal(text: str) -> str:
    """A single-quoted PowerShell string literal, every character that could end it doubled.

    PowerShell takes the typographic single quotes for the plain one, so a path holding one would
    otherwise end the string there and the rest of the path would run as code.
    """
    return "'" + _PS_QUOTES.sub(r"\g<0>\g<0>", text) + "'"


# The first read under --new-only fetches only this much of the old content, for the printed tail;
# none of it is matched. Even, so a UTF-16 file is never cut between the two bytes of a code unit.
TAIL_WINDOW_BYTES = 64 * 1024
# How much already-searched text stays in front of the next read's text, so a marker whose line
# was written across two polls still matches. A marker spanning more than this is not seen.
CARRY_CHARS = 64 * 1024
_HEAD_BYTES = 4


def read_command(path: str, *, windows: bool, offset: int = 0) -> list[str]:
    """The remote command printing the file from `offset` as base64, or exiting ABSENT.

    Why an offset: a marker log can grow to tens of MB and is polled for hours, so each poll
    ships only the bytes appended since the last one. A negative `offset` means that many bytes
    back from the end (rounded down to even). An offset past the end means the file was
    truncated or replaced, so it is read from its start again. The output is three parts, one
    per line group: the byte offset the data starts at, base64 of the file's first bytes (its
    BOM decides the decoding), a line `-`, then base64 of the data.
    """
    if windows:
        script = (
            f"$p = {ps_literal(path)}\n"
            f"if (-not (Test-Path -LiteralPath $p -PathType Leaf)) {{ exit {ABSENT} }}\n"
            f"$off = [long]{offset}\n"
            # Share read AND write: the job appends to this log while it is read, and a reader that
            # locks it out (ReadAllBytes shares read only) fails the writer's Add-Content.
            "$fs = [IO.File]::Open($p, 'Open', 'Read', 'ReadWrite, Delete')\n"
            "try {\n"
            "  $size = $fs.Length\n"
            "  if ($off -lt 0) {\n"
            "    $start = [Math]::Max([long]0, $size + $off); $start -= $start % 2\n"
            "  }\n"
            "  elseif ($off -gt $size) { $start = [long]0 } else { $start = $off }\n"
            f"  $head = New-Object byte[] ([Math]::Min([long]{_HEAD_BYTES}, $size))\n"
            "  $got = $fs.Read($head, 0, $head.Length)\n"
            "  $fs.Position = $start\n"
            "  $ms = New-Object IO.MemoryStream; $fs.CopyTo($ms)\n"
            "  \"$start\"; [Convert]::ToBase64String($head, 0, $got); '-'\n"
            "  [Convert]::ToBase64String($ms.ToArray())\n"
            "} finally { $fs.Dispose() }\n"
        )
        return encoded_powershell(script)
    quoted = shlex.quote(path)
    command = (
        f"test -f {quoted} || exit {ABSENT}; off={int(offset)}; "
        # wc pads its count with spaces on macOS.
        f"size=$(wc -c < {quoted} | tr -d ' '); "
        'if [ "$off" -lt 0 ]; then start=$((size + off)); [ "$start" -lt 0 ] && start=0; '
        "start=$((start / 2 * 2)); "
        'elif [ "$off" -gt "$size" ]; then start=0; else start=$off; fi; '
        f'echo "$start"; head -c {_HEAD_BYTES} {quoted} | base64; echo -; '
        f"tail -c +$((start + 1)) {quoted} | base64"
    )
    return [command]


def decode_text(data: bytes) -> str:
    """Bytes to text by BOM: UTF-8 (with or without BOM), else UTF-16 LE/BE."""
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", "replace")
    return data.decode("utf-8-sig", "replace")


@dataclass(frozen=True)
class Chunk:
    """One read: the bytes from `start` to the end of the file, and the file's first bytes."""

    start: int
    head: bytes
    data: bytes


def parse_chunk(stdout: bytes) -> Chunk:
    """The three parts of read_command's output; ValueError when it is not that shape."""
    lines = stdout.decode("ascii").splitlines()
    if "-" not in lines[1:]:
        raise ValueError("no '-' separator line")
    split = lines.index("-", 1)
    start = int(lines[0])
    if start < 0:
        raise ValueError(f"negative start offset {start}")
    head = base64.b64decode("".join(lines[1:split]), validate=True)
    data = base64.b64decode("".join(lines[split + 1 :]), validate=True)
    return Chunk(start, head, data)


def fetch(
    transport: Transport, path: str, *, windows: bool, run: Runner, offset: int = 0
) -> Reply | Chunk:
    """One read from `offset`; a Chunk on success, else the failing Reply."""
    reply = run(transport.ssh_argv(*read_command(path, windows=windows, offset=offset)))
    if reply.returncode != 0:
        return reply
    try:
        return parse_chunk(reply.stdout)
    except (ValueError, UnicodeDecodeError) as exc:
        return Reply(1, b"", f"remote read returned no valid offset and base64: {exc}")


class _Text:
    """Incremental decoding of a file read in pieces: picks the codec from the file's BOM once,
    and keeps a character split across two reads whole."""

    def __init__(self, head: bytes) -> None:
        if head.startswith(b"\xff\xfe"):
            codec, self.bom = "utf-16-le", 2
        elif head.startswith(b"\xfe\xff"):
            codec, self.bom = "utf-16-be", 2
        elif head.startswith(b"\xef\xbb\xbf"):
            codec, self.bom = "utf-8", 3
        else:
            codec, self.bom = "utf-8", 0
        self._decoder = codecs.getincrementaldecoder(codec)("replace")

    def decode(self, chunk: Chunk) -> str:
        data = (
            chunk.data[max(0, self.bom - chunk.start) :] if chunk.start < self.bom else chunk.data
        )
        return self._decoder.decode(data)


class _Tail:
    """The last `count` lines seen, kept as they arrive, so the whole file is never held."""

    def __init__(self, count: int) -> None:
        self.lines: deque[str] = deque(maxlen=max(count, 0))
        self.partial = ""

    def feed(self, text: str) -> None:
        pieces = (self.partial + text).splitlines(keepends=True)
        self.partial = ""
        for i, piece in enumerate(pieces):
            line = piece.splitlines()[0]
            ended = line != piece
            # A trailing lone CR may be the first half of a CRLF the next read completes.
            if not ended or (i == len(pieces) - 1 and piece.endswith("\r")):
                self.partial = piece
            else:
                self.lines.append(line)

    def last(self, count: int) -> list[str]:
        lines = [*self.lines, *self.partial.splitlines()]
        return lines[-count:] if count > 0 else []


# ---- the wait ----


@dataclass(frozen=True)
class WaitSpec:
    path: str
    marker: str | None = None
    fail_marker: str | None = None
    windows: bool = False
    new_only: bool = False
    timeout: float = 3600.0
    interval: float = 15.0
    max_polls: int | None = None
    max_transient: int | None = None
    tail: int = 40


class WaitOutcome(StrEnum):
    MATCHED = "matched"
    FAILED = "failed"
    TIMEOUT = "timeout"
    UNREACHABLE = "unreachable"
    ERROR = "error"


# 2 is "could not tell": a wait that never read the file, or broke, must not pass for a quiet one.
EXIT_CODES = {
    WaitOutcome.MATCHED: 0,
    WaitOutcome.FAILED: 1,
    WaitOutcome.TIMEOUT: 1,
    WaitOutcome.UNREACHABLE: 2,
    WaitOutcome.ERROR: 2,
}


@dataclass
class WaitResult:
    outcome: WaitOutcome
    polls: int = 0
    reads: int = 0
    transient_failures: int = 0
    elapsed: float = 0.0
    matched: str | None = None
    tail: list[str] = field(default_factory=lambda: list[str]())
    last_error: str | None = None

    @property
    def exit_code(self) -> int:
        """Raises ValueError for an outcome outside WaitOutcome rather than reading it as 2."""
        try:
            return EXIT_CODES[WaitOutcome(self.outcome)]
        except ValueError:
            raise ValueError(f"unknown wait outcome {self.outcome!r}") from None


def _compile(pattern: str | None, flag: str) -> re.Pattern[str] | None:
    if pattern is None:
        return None
    try:
        return re.compile(pattern, re.MULTILINE)
    except re.error as exc:
        raise WaitError(f"{flag} is not a valid regex: {exc}") from None


@dataclass
class _Poller:
    """The wait's state between reads. Memory is bounded: the next byte offset, the decoder, the
    last `tail` lines and at most CARRY_CHARS of already-searched text, never the whole file."""

    spec: WaitSpec
    marker: re.Pattern[str] | None
    fail: re.Pattern[str] | None
    result: WaitResult = field(default_factory=lambda: WaitResult(WaitOutcome.TIMEOUT))
    # The byte offset the next read starts at; None until a read has said where the file stands.
    offset: int | None = None
    consecutive: int = 0
    decoder: _Text | None = None
    carry: str = ""
    tail: _Tail = field(default_factory=lambda: _Tail(0))

    def __post_init__(self) -> None:
        self.tail = _Tail(self.spec.tail)

    def next_offset(self) -> int:
        """Where the next read starts: the end of what was read, else the whole file, else (under
        --new-only, before anything was read) only a tail window of the old content."""
        if self.offset is not None:
            return self.offset
        return -TAIL_WINDOW_BYTES if self.spec.new_only else 0

    def judge(self, reply: Reply | Chunk, *, asked: int = 0) -> bool:
        """Account for one read made from offset `asked`; True when the wait is decided."""
        if isinstance(reply, Chunk):
            return self._take(reply, asked=asked)
        if reply.returncode == SSH_FAILED:
            self.result.transient_failures += 1
            self.consecutive += 1
            self.result.last_error = reply.stderr.strip()[-300:] or "ssh failed (255)"
            limit = self.spec.max_transient
            if limit is not None and self.consecutive > limit:
                self.result.outcome = WaitOutcome.UNREACHABLE
                return True
            return False
        self.consecutive = 0
        if reply.returncode == ABSENT:
            self.result.reads += 1
            # A file that appears later is new text from its first byte, --new-only or not.
            self.offset = 0 if self.offset is None else self.offset
            return False
        self.result.outcome = WaitOutcome.ERROR
        exited = f"remote read exited {reply.returncode}"
        self.result.last_error = reply.stderr.strip()[-300:] or exited
        return True

    def _take(self, chunk: Chunk, *, asked: int) -> bool:
        self.result.reads += 1
        window_only = asked < 0
        if self.decoder is None or (not window_only and chunk.start != asked):
            # First read, or truncated or replaced since the last one: all of it is new text.
            self.decoder, self.carry, self.tail = _Text(chunk.head), "", _Tail(self.spec.tail)
        text = self.decoder.decode(chunk)
        self.offset = chunk.start + len(chunk.data)
        if window_only:
            # --new-only's first read: the old content's end, for the tail only; none of it counts.
            self.tail.feed(text.split("\n", 1)[-1] if chunk.start > 0 else text)
            return False
        self.tail.feed(text)
        window = self.carry + text
        decided = self._match(window)
        self.carry = _keep_from_a_line_start(window, CARRY_CHARS)
        return decided

    def _match(self, fresh: str) -> bool:
        if self.fail is not None and (hit := self.fail.search(fresh)):
            self.result.outcome = WaitOutcome.FAILED
            self.result.matched = hit.group(0).rstrip("\r")
            return True
        if self.marker is None:
            if fresh.strip():
                self.result.outcome = WaitOutcome.MATCHED
                return True
            return False
        if hit := self.marker.search(fresh):
            self.result.outcome = WaitOutcome.MATCHED
            self.result.matched = hit.group(0).rstrip("\r")
            return True
        return False


def _keep_from_a_line_start(text: str, limit: int) -> str:
    """At most `limit` trailing characters of `text`, cut forward to a line start when one is in
    them, so a `^`-anchored marker sees the carried text as starting a line."""
    if len(text) <= limit:
        return text
    tail = text[-limit:]
    newline = tail.find("\n")
    return tail[newline + 1 :] if newline >= 0 else tail


def wait_for_marker(
    transport: Transport,
    spec: WaitSpec,
    *,
    run: Runner = run_process,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> WaitResult:
    """Poll until the marker matches, the fail-marker matches, or a cap is reached."""
    poller = _Poller(
        spec, _compile(spec.marker, "--marker"), _compile(spec.fail_marker, "--fail-marker")
    )
    start = clock()
    deadline = start + spec.timeout
    while True:
        poller.result.polls += 1
        asked = poller.next_offset()
        reply = fetch(transport, spec.path, windows=spec.windows, run=run, offset=asked)
        decided = poller.judge(reply, asked=asked)
        capped = spec.max_polls is not None and poller.result.polls >= spec.max_polls
        if decided or capped or clock() + spec.interval > deadline:
            break
        sleep(spec.interval)
    result = poller.result
    result.elapsed = round(clock() - start, 1)
    if result.outcome == WaitOutcome.TIMEOUT and result.reads == 0:
        result.outcome = WaitOutcome.UNREACHABLE
    result.tail = poller.tail.last(spec.tail)
    return result


# ---- CLI ----


def _parser() -> EnvelopeArgumentParser:
    parser = EnvelopeArgumentParser(
        prog=COMMAND, envelope_command=COMMAND, description=(__doc__ or "").splitlines()[0]
    )
    parser.add_argument("host", help="[user@]host")
    parser.add_argument("path", help="the remote file")
    parser.add_argument(
        "--key",
        action="append",
        default=[],
        help="ssh key (repeatable); default: the key fleet_ssh.py resolves",
    )
    parser.add_argument("--ssh", default="ssh", help="ssh program (default: ssh)")
    parser.add_argument(
        "--marker", help="regex that ends the wait as a success (default: any content)"
    )
    parser.add_argument("--fail-marker", help="regex that ends the wait as a failure")
    parser.add_argument(
        "--windows",
        action="store_true",
        help="the remote host is Windows (read through PowerShell)",
    )
    parser.add_argument(
        "--new-only",
        action="store_true",
        help="match only text appended after the first successful read",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=3600.0,
        help="give up after this many seconds (default 3600)",
    )
    parser.add_argument(
        "--interval", type=float, default=15.0, help="seconds between reads (default 15)"
    )
    parser.add_argument("--max-polls", type=int, help="give up after this many reads")
    parser.add_argument(
        "--max-transient",
        type=int,
        help="give up after this many CONSECUTIVE ssh failures (default: retry until --timeout)",
    )
    parser.add_argument(
        "--tail", type=int, default=40, help="lines of the file to print at the end (default 40)"
    )
    parser.add_argument(
        "--json", action="store_true", help="emit the {ok, command, data, skipped} envelope"
    )
    return parser


def spec_from(args: argparse.Namespace) -> WaitSpec:
    if args.interval <= 0 or args.timeout <= 0:
        raise WaitError("--interval and --timeout must be positive")
    return WaitSpec(
        path=args.path,
        marker=args.marker,
        fail_marker=args.fail_marker,
        windows=args.windows,
        new_only=args.new_only,
        timeout=args.timeout,
        interval=args.interval,
        max_polls=args.max_polls,
        max_transient=args.max_transient,
        tail=args.tail,
    )


def report(result: WaitResult, *, as_json: bool, extra: dict[str, object] | None = None) -> int:
    code = result.exit_code
    if as_json:
        emit(code, COMMAND, {**asdict(result), **(extra or {})})
    elif result.tail:
        print("\n".join(result.tail))
    summary = (
        f"{COMMAND}: {WaitOutcome(result.outcome)} after {result.polls} poll(s), {result.elapsed}s"
    )
    if result.matched:
        summary += f"; matched {result.matched!r}"
    if result.transient_failures:
        summary += f"; {result.transient_failures} ssh failure(s)"
    if result.last_error and result.outcome != WaitOutcome.MATCHED:
        summary += f"; last error: {result.last_error}"
    print(summary, file=sys.stderr)
    return code


def _main(argv: Sequence[str] | None, *, run: Runner, sleep: Callable[[float], None]) -> int:
    args = _parser().parse_args(argv)
    try:
        spec = spec_from(args)
        keys = resolve_keys(args.host, args.key, ssh=args.ssh, run=run)
        result = wait_for_marker(Transport(args.host, keys, args.ssh), spec, run=run, sleep=sleep)
    except WaitError as exc:
        if args.json:
            emit(EXIT_ERROR, COMMAND, error=str(exc))
        print(f"{COMMAND}: {exc}", file=sys.stderr)
        return EXIT_ERROR
    extra: dict[str, Any] = {"path": args.path, "host": args.host, "keys": list(keys)}
    return report(result, as_json=args.json, extra=extra)


def main(
    argv: Sequence[str] | None = None,
    *,
    run: Runner = run_process,
    sleep: Callable[[float], None] = time.sleep,
) -> int:
    """Wait and report. run and sleep are the seams a test drives; a crash exits 2, never 1."""
    return run_guarded(functools.partial(_main, run=run, sleep=sleep), argv, command=COMMAND)


if __name__ == "__main__":
    sys.exit(main())
