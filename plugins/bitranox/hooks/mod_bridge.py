"""One JSON request in on stdin, one JSON envelope out on stdout: the Claude Code mod's way in.

hooks/mods/register.ts registers the model-callable tools and hands each call here, so every rule
those tools obey lives in tested Python and the TypeScript only relays. Exit 0 on success, 1 when
the request was refused (the envelope names the kind), 2 when the bridge could not run it at all -
including an OSError (a permission, a missing file), which is the environment failing, not a
judgement on the request.
Output is ASCII-escaped JSON, so no console code page can mangle it.
"""
import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from lazy_load import lazy_module
import approval_claims as AC
import memory_engine as ME
import open_work as ow
import self_improve_signals as sig
from decision_claims import Entry, decision_logs

if TYPE_CHECKING:
    import traceback
else:
    traceback = lazy_module("traceback")

MEMORY_TYPES = (None, "user", "feedback", "project", "reference")


class BadInput(ValueError):
    """A tool input the bridge refuses before calling anything."""


class ApprovalClaimRefused(ValueError):
    """A backlog item claiming a user approval without the user's words (see approval_claims)."""


class BadRequest(ValueError):
    """A request the bridge cannot run: not JSON, not an object, an unknown tool. `tool` is the
    tool name when it was parsed and is known, so the envelope can still name it."""

    def __init__(self, message, tool=None):
        super().__init__(message)
        self.tool = tool


# ME.ADD_REFUSALS is what the CLI `add` reports as a refusal; taken whole so the two cannot drift.
REFUSALS = (ow.BacklogError, BadInput, ApprovalClaimRefused, *ME.ADD_REFUSALS, ME.ExcludedLevel, sig.MemoryWritesOff)


@dataclass(frozen=True)
class Caller:
    """Who the call came from: the session's working directory and its session id ("" unknown).

    The session id comes from the request, beside the tool's input (`Request.session_id`), never
    from the input itself: the input is the model's to fill.
    """

    cwd: Path
    session_id: str


@dataclass(frozen=True)
class Request:
    """One parsed request: the tool, the model's input, and the session id the mod passed."""

    tool: str
    input: dict
    session_id: str


@dataclass(frozen=True)
class MemoryAdded:
    """What memory_add reports: `to_data` is the envelope's `data`, keys in the order relayed."""

    slug: str
    level: str
    created: bool
    warnings: list[str]

    def to_data(self):
        return {"slug": self.slug, "level": self.level,
                "action": "created" if self.created else "updated", "warnings": self.warnings}


@dataclass(frozen=True)
class ContribQueued:
    """What contrib_add reports; `reason` says why nothing was queued and is absent when it was;
    `note` is present only for a skill of the caller's own repository (`local_skill_note`)."""

    queued: bool
    reason: str | None = None
    note: str | None = None

    def to_data(self):
        data: dict[str, object] = {"queued": True} if self.queued else {
            "queued": False, "reason": self.reason}
        if self.note:
            data["note"] = self.note
        return data


def _repo(inp, cwd):
    # The work of a session often lands in a repo other than its cwd; without this every backlog
    # call answered for the cwd's repo and an item for the work repo was a hand edit there. A
    # relative path is read against the session cwd, never the bridge's own working directory.
    value = inp.get("repo")
    if value is None:
        return cwd
    if not isinstance(value, str) or not value.strip():
        raise BadInput("repo must be a non-empty string (a directory inside the repository), or "
                       "absent for the session cwd")
    return Path(cwd) / Path(value).expanduser()


def _backlog_list(inp, caller):
    path = ow.backlog_path(_repo(inp, caller.cwd))
    state = inp.get("state", "open")
    items = ow.list_items(path, state=state)
    data = {"path": str(path)}
    due = ow.due_notice(items)
    if due:
        data["due"] = due       # before the items, so a long list does not bury it
    data["items"] = [it.to_data() for it in items]
    if not path.is_file():
        data["note"] = "no OPEN-WORK.md at %s yet; backlog_add creates it" % path.parent
    unranked = ow.unranked_lines(path, state=state)
    if unranked:
        data["unranked"] = unranked
        data["note"] = ("%d checkbox line(s) carry no [rank], so they are in `unranked`, not "
                        "`items`: this backlog is not empty, its lines are in an older format"
                        % len(unranked))
    return data


def _where(data, path, cwd):
    # The caller reports the change to a person who may look at another copy of the file: name the
    # one written, and in a linked worktree say the main checkout's copy does not have it yet.
    data["path"] = str(path)
    main = ow.main_checkout_of(cwd)
    if main is not None:
        data["note"] = ("written in a linked worktree; %s does not have this change until the "
                        "commit reaches the main checkout" % (main / ow.FILENAME))
    return data


def _refuse_a_second_backlog(path, inp):
    # The session's cwd can sit in a nested repo after a cd, and a fresh file there splits the
    # backlog while the tool still answers ok; only an explicit create_new starts one on purpose.
    if inp.get("create_new") is True:
        return
    enclosing = ow.enclosing_backlog(path.parent)
    if enclosing is not None:
        raise ow.BacklogElsewhere(
            "%s has no OPEN-WORK.md, but %s exists above it; a new file here would split the "
            "backlog. Run from that repository, or pass create_new: true to start a separate "
            "backlog here" % (path.parent, enclosing))


def _approval_advice(inp, caller):
    """Refuse an approval claim without the user's words; return the advisory for one with them.

    The tool writes OPEN-WORK.md itself, and Claude Code runs no PreToolUse hook for a mod's tool
    (probed on CLI 2.1.329: a settings hook matching the tool name never fired while a Bash hook
    in the same settings did), so decision-claim-guard cannot see this write: the rule is applied
    here. The bridge gets no transcript_path; the transcript is found by the session id the mod
    passes on stdin (`$.session.id()`), since the claude process the bridge inherits its
    environment from carries no CLAUDE_CODE_SESSION_ID (only its Bash-tool children do).
    """
    text = "\n".join(str(inp.get(k) or "") for k in ("what", "open", "next"))
    if not AC.APPROVAL.search(text):
        return None
    logs = decision_logs(caller.cwd)
    words = AC.WordSource(AC.transcript_for_session(caller.session_id), logs)
    verdict = AC.judge(Entry(1, tuple(text.splitlines())), logs, words)
    if verdict.problem is not None:
        raise ApprovalClaimRefused(AC.explain(verdict, logs, "backlog_add"))
    found = AC.concerns(verdict)
    return AC.advice_text(verdict, found, "backlog_add") if found else None


def _backlog_add(inp, caller):
    advice = _approval_advice(inp, caller)
    where = _repo(inp, caller.cwd)
    path = ow.backlog_path(where)
    created = not path.is_file()
    if created:
        _refuse_a_second_backlog(path, inp)
    data = _where(ow.add_item(path, inp.get("rank"), inp.get("origin"), inp.get("what"),
                              inp.get("size"), inp.get("open"), inp.get("next"),
                              raised=inp.get("raised"), due=inp.get("due")).to_data(), path, where)
    if created:
        data["created"] = True
    if advice:
        data["advice"] = advice
    return data


def _backlog_close(inp, caller):
    where = _repo(inp, caller.cwd)
    path = ow.backlog_path(where)
    return _where(ow.close_item(path, inp.get("rank"), inp.get("reason")).to_data(), path, where)


def _optional_text(inp, name):
    # memory_add may omit the body on an update: the engine keeps the stored one and refuses a
    # body-less create itself (EmptyBody), so the bridge only checks the type.
    value = inp.get(name)
    if value is not None and not isinstance(value, str):
        raise BadInput("%s must be a string" % name)
    return value or ""


def _text(inp, name):
    value = inp.get(name)
    if not isinstance(value, str) or not value.strip():
        raise BadInput("%s must be a non-empty string" % name)
    return value


def _level(inp, cwd):
    value = inp.get("level")
    if value is None:
        return cwd
    if not isinstance(value, str) or not value.strip():
        raise BadInput("level must be a non-empty string (a directory), or absent for the session cwd")
    return Path(value)


def _memory_add(inp, caller):
    level = _level(inp, caller.cwd)
    if not level.is_dir():
        raise BadInput("level is not a directory: %s" % level)
    type_ = inp.get("type")
    if type_ not in MEMORY_TYPES:
        raise BadInput("type must be one of user, feedback, project, reference, got %r" % (type_,))
    slug, created, advice = ME.add_with_advice(
        str(level), title=_text(inp, "title"), hook=_text(inp, "hook"), body=_optional_text(inp, "body"),
        type_=type_, slug=inp.get("slug"), skill=inp.get("skill"))
    return MemoryAdded(slug=slug, level=str(level.resolve()), created=bool(created),
                       warnings=advice).to_data()


def _contrib_add(inp, caller):
    # the CLI queues the text as given, so the same text dedupes to the same key either way
    what = ow.require_one_line(inp.get("what"), "what")
    target = ow.require_one_line(inp.get("target"), "target")
    why = ow.require_one_line(inp.get("why"), "why")
    proj = str(caller.cwd)
    queued = sig.add_contribution(proj, {"what": what, "target": target, "why": why,
                                         "source": "mod:contrib_add"}, strict=True)
    note = sig.local_skill_note(proj, target)
    if queued:
        return ContribQueued(queued=True, note=note).to_data()
    return ContribQueued(queued=False, reason=sig.why_not_queued(proj, what, target),
                         note=note).to_data()


TOOLS = {"backlog_list": _backlog_list, "backlog_add": _backlog_add,
         "backlog_close": _backlog_close, "memory_add": _memory_add, "contrib_add": _contrib_add}


def _request(raw):
    try:
        req = json.loads(raw)
    except (ValueError, RecursionError) as exc:
        raise BadRequest("stdin is not JSON: %s" % exc) from None
    tool = req.get("tool") if isinstance(req, dict) else None
    known = tool if isinstance(tool, str) and tool in TOOLS else None
    if not isinstance(req, dict) or not isinstance(req.get("input", {}), dict):
        raise BadRequest("the request must be {\"tool\": <name>, \"input\": {...}}", known)
    if known is None:
        raise BadRequest("unknown tool %r; known: %s" % (tool, ", ".join(sorted(TOOLS))))
    return Request(known, req.get("input", {}), _session_id(req))


def _session_id(req):
    """The calling session's id: the mod's `session_id` when it sent a non-empty string, else the
    environment's (a Bash-tool child running the bridge by hand carries CLAUDE_CODE_SESSION_ID).

    A malformed id is passed on as given: transcript_for_session refuses anything that is not an
    id, so it finds no transcript and the approval check judges the claim without one.
    """
    sid = req.get("session_id")
    return sid if isinstance(sid, str) and sid else sig.calling_session_id()


def _decode(raw):
    """The request text; invalid UTF-8 is refused, never turned into U+FFFD that lands on disk."""
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise BadRequest("stdin is not valid UTF-8: %s" % exc) from None


def _emit(envelope, rc):
    sys.stdout.write(json.dumps(envelope, ensure_ascii=True) + "\n")
    sys.stdout.flush()
    return rc


def _internal(tool, exc):
    traceback.print_exc()
    return _emit({"ok": False, "tool": tool,
                  "error": {"kind": "Internal",
                            "message": "%s: %s" % (type(exc).__name__, exc)}}, 2)


def main():
    try:
        req = _request(_decode(sys.stdin.buffer.read()))
    except BadRequest as exc:
        return _emit({"ok": False, "tool": exc.tool,
                      "error": {"kind": "BadRequest", "message": str(exc)}}, 2)
    except Exception as exc:  # noqa: BLE001 - the relay must always get an envelope
        return _internal(None, exc)
    tool = req.tool
    try:
        data = TOOLS[tool](req.input, Caller(Path(os.getcwd()), req.session_id))
    except REFUSALS as exc:
        return _emit({"ok": False, "tool": tool,
                      "error": {"kind": type(exc).__name__, "message": str(exc)}}, 1)
    except Exception as exc:  # noqa: BLE001 - the relay must always get an envelope, never a bare traceback
        return _internal(tool, exc)
    return _emit({"ok": True, "tool": tool, "data": data}, 0)


if __name__ == "__main__":
    sys.exit(main())
