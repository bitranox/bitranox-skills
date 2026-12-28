#!/usr/bin/env python3
"""PostToolUse(Bash|PowerShell): hide credentials a command printed; warn when it failed.

A command that prints a config section, a process list or a remote URL can print a password with
it. The value then sits in the model's context and in the transcript file for good, and has to be
rotated. `block-env-dump.py` refuses the commands known to do that; this hook covers the rest by
reading what actually came out.

On PostToolUse it answers with `updatedToolOutput`: the tool's own response object with the values
replaced by `[REDACTED]`. Measured on Claude Code 2.1.358: neither the model nor the transcript
file gets the original. An output over 30000 characters is also saved whole under the session's
`tool-results/` (`persistedOutputPath`), so that file is redacted in place as well.

What it does not reach:
- a FAILED command. Claude Code ignores `updatedToolOutput` on PostToolUseFailure (measured on
  2.1.358), so there the hook can only say that a credential was shown and needs rotating.
- background commands, whose output is read from a file later, and every other tool.
- a password under a name that does not say so, or a word-like value under `token` or `pass`.

It is a safety net, not a barrier: it reads text by patterns, and a form nobody thought of passes.
A command known to print secrets still has to be refused or narrowed before it runs.

What counts as a credential is `secret_patterns.redact_credentials`.

Decisions:
- Read is not covered. Its text is what the next Edit has to match exactly, so a hidden value
  would break the edit or be written back into the file as `[REDACTED]`. No test: no registration.
- The response is rebuilt from the raw payload, not from `hook_event`, which keeps only the
  fields it declares; pinned by
  test_a_printed_password_is_replaced_and_every_other_field_is_kept.
- The saved copy is written only when it is a regular file directly in a `tool-results`
  directory; pinned by test_a_path_outside_tool_results_is_never_written and
  test_a_symlink_in_tool_results_is_not_followed.
- Rejected: `secret_patterns.redact` as it is. Over 64590 recorded results it fired on 1.99 %,
  mostly on code and `watch_pass.py:` in grep output; `redact_credentials` fired on 0.30 %.
"""

import json
import os
import stat
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from lazy_load import lazy_module
from secret_patterns import redact_credentials

if TYPE_CHECKING:
    import tempfile
else:
    tempfile = lazy_module("tempfile")

# About two seconds of scanning; a longer copy is named as unscanned instead of delaying the turn.
MAX_SAVED_BYTES = 4_000_000
_STREAMS = ("stdout", "stderr")


def _redact_saved_copy(name: str) -> tuple[int, bool]:
    """Redact the saved output in place; return (values replaced, False when it was not scanned)."""
    path = Path(name)
    if path.parent.name != "tool-results":
        return 0, True
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode):
        return 0, True
    if info.st_size > MAX_SAVED_BYTES:
        return 0, False
    text, count = redact_credentials(path.read_bytes().decode("utf-8", "surrogateescape"))
    if count:
        handle, draft = tempfile.mkstemp(dir=path.parent)
        try:
            with os.fdopen(handle, "wb") as out:
                out.write(text.encode("utf-8", "surrogateescape"))
            os.chmod(draft, stat.S_IMODE(info.st_mode))
            os.replace(draft, path)
        except OSError:
            os.unlink(draft)
            raise
    return count, True


def _after_success(response: dict[str, object]) -> dict[str, object] | None:
    updated = dict(response)
    count = 0
    for stream in _STREAMS:
        value = response.get(stream)
        if isinstance(value, str):
            updated[stream], found = redact_credentials(value)
            count += found
    saved, scanned = 0, True
    name = response.get("persistedOutputPath")
    if isinstance(name, str):
        try:
            saved, scanned = _redact_saved_copy(name)
        except OSError:
            scanned = False
    unscanned = "The saved full output was not scanned and may still hold a credential."
    if not count and not saved:
        return None if scanned else {"additionalContext": unscanned}
    note = (f"{count} value(s) in this output looked like a credential and were replaced with "
            "[REDACTED] before you saw it; the command itself printed the real value. Never write "
            "[REDACTED] into a file as if it were the value, and do not print it another way: to "
            "use it, pass it on inside the command (a file, a pipe, an environment variable).")
    if saved:
        note += f" The saved full output had {saved} such value(s), replaced as well."
    if not scanned:
        note += " " + unscanned
    answer: dict[str, object] = {"additionalContext": note}
    if count:
        answer["updatedToolOutput"] = updated
    return answer


def _after_failure(error: object) -> dict[str, object] | None:
    if not isinstance(error, str) or not redact_credentials(error)[1]:
        return None
    return {"additionalContext": (
        "The output of this failed command shows what looks like a credential, and output of a "
        "failed command cannot be redacted: it is in this conversation and its transcript file. "
        "Do not repeat the value. Tell the user which credential was shown, without its value, "
        "and that they should rotate it.")}


def main() -> int:
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return 0
    if not isinstance(event, dict):
        return 0
    name = event.get("hook_event_name")
    if name == "PostToolUseFailure":
        specific = _after_failure(event.get("error"))
    else:
        response = event.get("tool_response")
        specific = _after_success(response) if isinstance(response, dict) else None
    if specific:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": name, **specific}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
