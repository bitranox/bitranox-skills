#!/usr/bin/env python3
"""Make sure this Windows PC lets an ordinary user create symbolic links.

The repo's test suite creates symlinks. Windows refuses them to a user without the right (WinError
1314) unless Developer Mode is on, so the push gate goes red there on tests no change touched.

`check` reports whether a symlink can be created. `ensure` turns Developer Mode on when it cannot:
the setting is machine-wide, so Windows shows one UAC prompt and the user decides there. It takes
effect at once, with no new login. Both do nothing on other systems.

Exit codes: 0 symlinks work (or not Windows), 1 they do not, 2 wrong usage.

Decisions:
- The right is probed by creating a symlink, never read from the registry: an account can hold the
  right without Developer Mode, and a policy can withhold it with the value set.
- The elevated process is reg.exe with one fixed value, never this script: nothing a checkout holds
  runs as administrator.
- Rejected: turning it on from a hook every install runs. Only the test suite needs symlinks, so
  only a person who runs the push gate is asked.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
from collections.abc import Callable, Sequence
from pathlib import Path

KEY = r"HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\AppModelUnlock"
VALUE = "AllowDevelopmentWithoutDevLicense"
#: Windows closes an unanswered UAC prompt after two minutes; this only bounds a hang beyond that.
PROMPT_TIMEOUT_S = 300


def can_symlink() -> bool:
    """Whether this process can create a symbolic link, found out by creating one."""
    with tempfile.TemporaryDirectory(prefix="symlink-probe-") as tmp:
        try:
            os.symlink(Path(tmp) / "target", Path(tmp) / "link")
        except OSError:
            return False
    return True


def elevation_argv(system_root: str) -> list[str]:
    """The command that sets Developer Mode through one UAC prompt and exits with reg.exe's code."""
    system32 = system_root + "\\System32"
    script = (
        "$ErrorActionPreference = 'Stop'; "
        f"$p = Start-Process -FilePath '{system32}\\reg.exe' -Verb RunAs -Wait -PassThru "
        f"-WindowStyle Hidden -ArgumentList 'add {KEY} /v {VALUE} /t REG_DWORD /d 1 /f'; "
        "exit $p.ExitCode"
    )
    return [system32 + "\\WindowsPowerShell\\v1.0\\powershell.exe",
            "-NoProfile", "-NonInteractive", "-Command", script]


def elevate() -> int:
    """Ask for the setting; non-zero when the prompt was declined, timed out or could not open."""
    argv = elevation_argv(os.environ.get("SystemRoot", r"C:\Windows"))
    try:
        return subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, check=False,
                              timeout=PROMPT_TIMEOUT_S).returncode
    except (OSError, subprocess.TimeoutExpired):
        return 1


def ensure(*, platform: str, probe: Callable[[], bool], elevate: Callable[[], int]) -> int:
    """Exit code 0 once symlinks work, asking for Developer Mode at most once; 1 if they still do not."""
    if platform != "win32" or probe():
        return 0
    print("windows_symlinks: the tests need symbolic links, which Windows allows only with Developer "
          "Mode on. Turning it on for this PC: confirm the Windows prompt.", file=sys.stderr)
    code = elevate()
    if code == 0 and probe():
        print("windows_symlinks: Developer Mode is on, symbolic links work.", file=sys.stderr)
        return 0
    print("windows_symlinks: symbolic links are still refused (prompt declined, or a policy on this PC "
          "overrides the setting). Turn Developer Mode on by hand (start ms-settings:developers) and "
          "run this again.", file=sys.stderr)
    return 1


def main(argv: Sequence[str] | None = None) -> int:
    """Command line entry point."""
    parser = argparse.ArgumentParser(description="Let this Windows PC create symbolic links.")
    parser.add_argument("command", choices=("check", "ensure"),
                        help="check: report only; ensure: turn Developer Mode on when it is missing")
    if parser.parse_args(argv).command == "ensure":
        return ensure(platform=sys.platform, probe=can_symlink, elevate=elevate)
    allowed = sys.platform != "win32" or can_symlink()
    print("symbolic links: " + ("allowed" if allowed else "refused"))
    return 0 if allowed else 1


if __name__ == "__main__":
    sys.exit(main())
