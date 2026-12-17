"""The validators in the Bash architecture examples, run as shipped.

Each function is cut out of the Markdown and executed: a pattern that reads right can still accept
a number Bash wraps, a leading zero it reads as octal, or a letter the caller's locale sorts into
`A-Z`.
"""

import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SKILL_DIR = (
    Path(__file__).resolve().parents[2] / "skills" / "coding-bash-clean-architecture"
)
WRAPS_TO_80 = str(2**64 + 80)
NON_ASCII_LETTER = "h" + chr(0xF6) + "st.example"

pytestmark = pytest.mark.skipif(
    sys.platform == "win32" or shutil.which("bash") is None, reason="needs a POSIX bash"
)


def _function(page: str, name: str) -> str:
    text = (SKILL_DIR / page).read_text(encoding="utf-8")
    found = re.findall(rf"^{name}\(\) \{{\n.*?^\}}$", text, re.MULTILINE | re.DOTALL)
    assert len(found) == 1, (page, name, len(found))
    return found[0]


def _run(page: str, name: str, *args: str, locale: str = "C.UTF-8") -> tuple[int, str]:
    script = f'set -Eeuo pipefail\n{_function(page, name)}\n{name} "$@"\n'
    done = subprocess.run(
        [shutil.which("bash") or "bash", "-c", script, "_", *args],
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        env={"LC_ALL": locale, "PATH": "/usr/bin:/bin"},
        check=False,
    )
    return done.returncode, done.stdout.strip()


def _locale_that_sorts_letters() -> str | None:
    """An installed locale whose `A-Za-z` holds the non-ASCII letter, or None."""
    probe = '[[ "$1" =~ ^[A-Za-z]$ ]]'
    for name in ("en_US.UTF-8", "de_AT.UTF-8", "de_DE.UTF-8"):
        done = subprocess.run(
            [shutil.which("bash") or "bash", "-c", probe, "_", chr(0xF6)],
            env={"LC_ALL": name, "PATH": "/usr/bin:/bin"},
            capture_output=True,
            check=False,
        )
        if done.returncode == 0:
            return name
    return None


@pytest.mark.parametrize(
    ("port", "expected"), [("80", "80"), ("080", "80"), ("65535", "65535")]
)
def test_a_valid_port_comes_back_in_base_10(port: str, expected: str) -> None:
    assert _run("SKILL.md", "domain__validate_port", port) == (0, expected)
    assert _run(
        "canonical-example.md", "domain__validate_service_def", f"web:a.example:{port}"
    ) == (
        0,
        f"web:a.example:{expected}",
    )


@pytest.mark.parametrize(
    "port", [WRAPS_TO_80, "0", "65536", "", "8o", "-1", "a[$(echo 1)]"]
)
def test_a_bad_port_is_refused(port: str) -> None:
    assert _run("SKILL.md", "domain__validate_port", port) == (1, "")
    assert _run(
        "canonical-example.md", "domain__validate_service_def", f"web:a.example:{port}"
    ) == (1, "")


@pytest.mark.parametrize(
    ("threshold", "expected"),
    [("0250", (0, "c:-:250")), (WRAPS_TO_80, (1, "")), ("2s", (1, ""))],
)
def test_the_threshold_is_bounded_and_base_10(
    threshold: str, expected: tuple[int, str]
) -> None:
    args = ("--config", "c", "--threshold", threshold)
    assert _run("canonical-example.md", "adapter__parse_args", *args) == expected


def test_a_host_is_ascii_in_every_locale() -> None:
    locale = _locale_that_sorts_letters()
    if locale is None:
        pytest.skip("no installed locale sorts a non-ASCII letter into A-Z")
    page = "canonical-example.md"
    assert _run("SKILL.md", "domain__validate_host", "a.example", locale=locale) == (
        0,
        "a.example",
    )
    assert _run(
        "SKILL.md", "domain__validate_host", NON_ASCII_LETTER, locale=locale
    ) == (1, "")
    definition = f"web:{NON_ASCII_LETTER}:80"
    assert _run(page, "domain__validate_service_def", definition, locale=locale) == (
        1,
        "",
    )
