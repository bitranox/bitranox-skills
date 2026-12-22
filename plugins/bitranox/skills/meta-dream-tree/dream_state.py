#!/usr/bin/env python3
"""Cadence marker CLI for the meta-dream skill.

Thin wrapper over self_improve_signals (the shared source of truth, in the plugin's hooks dir)
so the dream's "is a consolidation due?" / "mark this dream done" / "what mode?" logic lives in
ONE place and never drifts from the SessionStart nudge that uses the same functions.

Usage (cwd defaults to the current directory):
  dream_state.py due  [cwd]               print "due" (exit 0) or "not-due" (exit 1). When a dream of
                                          the whole tree started within the last 7 days, stderr
                                          names its backup dir and its age
  dream_state.py done [cwd] --kind nap|tree [--dream ID] [--jev-skip SITE=REASON ...]
                                          record that a dream just completed (silences the nudge).
                                          A TREE dream passes the id it tagged its Jev shadow runs
                                          with; with shadow on, done refuses (exit 1, nothing
                                          marked) until each tree site (dream-firing,
                                          dream-prune) has rows for that dream or a --jev-skip
                                          reason. A nap has no Jev sites.
  dream_state.py mode [cwd]               print the dream mode: off | auto | propose
  dream_state.py saw-promotable  S [proj] record that PROJ sighted tree-top-promotion candidate S;
                                          print its dwell (how many DISTINCT projects have sighted
                                          it). Idempotent per project, so re-reading an unchanged
                                          fact cannot corroborate itself. PROJ defaults to the cwd,
                                          so a fan-out reading OTHER projects' stores must pass the
                                          project the fact came FROM, not its own cwd.
  dream_state.py should-promote  S [proj] [--source inferred|user]
                                          print "promote" (exit 0) or "hold" (exit 1) for
                                          candidate S. inferred (the default): a model-inferred
                                          generalization, which >= 2 distinct projects corroborate;
                                          user: a user-stated concrete rule, which promotes eagerly.
                                          Read-only, does NOT count; answers the same from any
                                          project
  dream_state.py promoted        S [proj] clear S's sightings after it was promoted - EVERY project's,
                                          so one later sighting cannot re-fire the gate
  dream_state.py session-review  [cwd] [--structured-only | --prose]
                                          print the session material the dream must consolidate,
                                          (--structured-only keeps the subagent/routing/skills blocks but suppresses the raw transcript body;
                                          --prose shows the user and assistant text plus failed tool results instead of
                                          raw JSONL, over a window of up to PROSE_CHUNK_BYTES - see below)
                                          READ FROM DISK: the not-yet-reviewed transcript stretch +
                                          the buffered subagent learnings + the touched-path routing
                                          evidence. Incremental (a watermark per reviewer), so an
                                          already-consumed prefix is never re-fed to the model.
  dream_state.py session-reviewed [cwd] [--prose]
                                          advance the review watermark to where this session's last
                                          session-review ended, on the transcript it showed, whichever
                                          view that was. With nothing shown since the last mark it
                                          marks nothing. With no session-review of this session for
                                          this cwd (or its transcript gone) it refuses, exit 2: it
                                          never resolves a transcript itself, which from a cwd it
                                          never reviewed would be another session's. The success
                                          line names the mark it moved from, the --to to undo it.
  dream_state.py session-reviewed [cwd] --transcript PATH --to OFFSET
                                          rewind PATH's watermark to OFFSET, for a stretch marked
                                          reviewed that nobody read. Moves it back only.
  dream_state.py nap-decline [cwd] --by WHO
                                          record that WHO (normally "user") declined the owed
                                          post-compaction nap: the Stop gate stops blocking on it
                                          until the next compaction owes a new one. The obligation
                                          itself stays (a decline is not a nap); `done` clears it.
                                          Prints "no nap is owed" (exit 1) when there is none.
  --transcript PATH                       (session-review / session-reviewed only) read or mark
                                          THAT transcript instead of the owed or live one - the
                                          route to an earlier session the review lists under
                                          OTHER UNREVIEWED TRANSCRIPTS. Pass the same PATH to both.

The session-review pair is the compaction fix: compaction clears the model's CONTEXT but NOT the
transcript file, so the pre-compaction stretch is recoverable only by reading the FILE. A dream never
receives `transcript_path`: the calling session's own transcript comes from CLAUDE_CODE_SESSION_ID,
and only without one does this fall back to the path the Stop gate recorded per cwd. The owed
transcript is skipped while the session that owes it is still running: its own nap consumes it.

A stretch longer than REVIEW_CHUNK_BYTES is shown in PARTS, oldest first, each cut at a line end
and marked TRUNCATED; session-reviewed then advances only to the end of the part shown, so the
next session-review continues from there. Showing only the newest part and marking the whole file
reviewed would discharge the rest - and the owed-nap gate that reads the same watermark - unread.

`--prose` is the view for a large stretch. A raw part is mostly thinking signatures, usage blocks,
tool output and system reminders, while the learnings sit in the user and assistant text, so the
prose view keeps only that text plus tool results that FAILED, drops skill bodies and other
isMeta records, and cuts each record at PROSE_RECORD_CHARS. Because it is that much smaller, one
prose part covers PROSE_CHUNK_BYTES of transcript instead of REVIEW_CHUNK_BYTES: a multi-MB
stretch is one review, not a loop of raw parts. The window is still a part: `session-reviewed`
marks exactly the window the prose review showed, and a longer stretch is TRUNCATED and continued
the same way. Read the raw part (no --prose) when the question is about a tool call's
input or a successful tool's output, which the prose view does not show.

The review reads ONE transcript (the owed one, else the live session's), so every OTHER transcript
in the project's native dir that the dream watermark has not reached the end of is LISTED after it,
newest first (at most OFFER_LIMIT, with a count of the rest): an earlier session that never
compacted is named by no flag and is not the live one, and was otherwise consolidated by nothing.
A listed one is read with `--transcript PATH`; it is marked in this project's watermark store.

The corroboration gate backs the docs' ">= 2 dreams" claim: it is the dwell counter in
self_improve_signals (out-of-store, so counting never bumps the store mtime). saw-promotable/
promoted are the write verbs; should-promote is the read-only decision.

Decisions:
- should-promote takes the candidate's source (`--source inferred|user`, default inferred) and
  passes it to self_improve_signals.should_promote. Why: the gate promotes a user-stated concrete
  rule eagerly, but the verb judged every candidate as model-inferred, so it printed `hold` for
  such a rule seen in one project and the dream skills had to tell readers to override the word
  it printed. The default keeps every existing call's answer. Pinned by
  tests/test_dream_state.py::test_a_user_stated_rule_seen_in_one_project_promotes_with_source_user
  and ::test_should_promote_without_source_still_judges_a_model_inferred_candidate. Reopen if
  the gate stops promoting user-stated rules eagerly.
- `due` names the newest tree dream of the last 7 days, read from the backup dir names. Why: the
  word says only whether one is due, so a second dream started hours after another session's
  re-checked what that one had settled. It goes to stderr and changes neither the word nor the exit
  code, which callers branch on. It says "started", since a backup is made at the start and a dream
  that was broken off leaves one too. Pinned by
  tests/test_dream_state.py::test_due_names_the_newest_tree_dream_and_its_age_on_stderr. Reopen if
  a finished dream leaves a record of its own.
- Rejected: naming the store commit of that dream as well. No rule fixes a dream's commit subject,
  so a search for one misses dreams without a word; the skill text tells the reader to read the
  store's log since the dream instead. No test can pin an absent alternative.

Every write verb reads its state back and exits 2 with an error on stderr when the write did not
land (an unwritable ~/.claude/self-improve-audit, a full disk) - a success line over a failed
write is the one output a caller cannot recover from.

Exit codes: 0 = done, or the answer yes (`due`, `should-promote` -> promote, `session-review`
showed a transcript part); 1 = the answer no (`not-due`, `hold`, `session-review` with NOTHING NEW
left of its transcript - the word is printed either way, and it is an answer, not a failure); 2 =
bad arguments, a write that did not land, a `--transcript` that does not exist, a session-review
that discovered no transcript at all, a bare session-reviewed with no session-review of this
session to mark (or whose transcript is gone), or a transcript that exists but cannot be read
(session-review / session-reviewed: nothing is shown or marked, because an unreadable stretch is
never "nothing new"). A loop over the parts runs `session-review` again while it exits 0. `-h`/`--help` prints this and exits 0. Launch via `hooks/run-python.sh`, which forces UTF-8; a bare launch on
a cp1252 console is made safe too.

Pure standard library.
"""

import json
import os
import re
import sys
import time
from collections.abc import Mapping
from pathlib import Path

# self_improve_signals lives in the plugin's hooks dir: skills/meta-dream -> skills -> bitranox -> hooks
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "hooks"))

import self_improve_signals as sig  # noqa: E402

# tree_support is this script's sibling. A caller that loads the script by path (a hook test, a
# spec_from_file_location) does not put this dir on sys.path the way `python dream_state.py` does.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from tree_support import utf8_stdio  # noqa: E402

_PROMOTE_CMDS = ("saw-promotable", "should-promote", "promoted")
# The candidate sources self_improve_signals.should_promote distinguishes; the first is the default.
_SOURCES = ("inferred", "user")
_KINDS = ("nap", "tree")
# The Jev shadow sites a tree dream feeds (meta-dream-tree steps 6 and 7). A nap has none.
# dream-placement (step 5) was retired under OPEN-WORK [96]'s pre-registered decide rule, so a
# tree dream no longer owes it rows.
TREE_SITES = ("dream-firing", "dream-prune")
_DONE_FLAGS = ("--kind", "--dream", "--jev-skip")
# The most OFFSET --to accepts is the file size; a negative or non-numeric one is a usage error.
_PROJ_CMDS = ("due", "done", "mode", "session-review", "session-reviewed", "nap-decline")
_FLAGS = ("--structured-only", "--prose")
_REVIEW_CMDS = ("session-review", "session-reviewed")
# How far the last session-review SHOWED, kept beside the watermark so session-reviewed can never
# mark past it: the two views read different window sizes, and a mark recomputed from its own flag
# alone discharged a plain review's unread remainder when it was run with --prose.
_SHOWN = "dream-shown"
_REVIEWER = sig.DREAM_REVIEWER   # the dream's own watermark; the regex audit marks separately.
                                 # Shared with the Stop gate, which reads it to tell a consumed
                                 # owed transcript from an unread one.

# The most one session-review prints: the same bound the shared reader uses, so a huge transcript
# can never blow up the caller - but here a longer stretch is shown in parts, never cut.
REVIEW_CHUNK_BYTES = 2_000_000

# One --prose part reads this much transcript. The prose of a real stretch is a few percent of it
# (measured: 22 MB of transcript gave 65 KB of prose), so the window is what lets one review cover
# a whole multi-MB stretch; the bound still keeps one read of a pathological file finite.
PROSE_CHUNK_BYTES = 64_000_000
# The most of ONE record the prose view prints: a pasted log or a long hand-back would otherwise
# bring the raw-dump problem back inside a single message.
PROSE_RECORD_CHARS = 3_000

# The most OTHER unreviewed transcripts one session-review names; the rest are counted. A project
# can hold dozens of never-reviewed sessions (measured 2026-10-05: 31 files, 74 MB, in one), and
# listing them all would bury the stretch the review is actually showing.
OFFER_LIMIT = 10

USAGE = ("usage: dream_state.py [due|done|mode|session-review|session-reviewed] [cwd] "
         "[--structured-only | --prose] [--transcript PATH]\n"
         "       dream_state.py session-reviewed [cwd] --transcript PATH --to OFFSET\n"
         "       dream_state.py done [cwd] --kind nap|tree [--dream ID] [--jev-skip SITE=REASON]\n"
         "       dream_state.py nap-decline [cwd] --by WHO\n"
         "       dream_state.py [saw-promotable|should-promote|promoted] <slug> [proj]\n"
         "       dream_state.py should-promote <slug> [proj] [--source inferred|user]\n"
         "       dream_state.py -h | --help")


_REMINDER_RX = re.compile(r"<system-reminder>.*?</system-reminder>", re.S)
_DIGITS_RX = re.compile(r"[0-9]+")
_SKILL_BODY_PREFIX = "Base directory for this skill:"


def _block_texts(content, role):
    """The readable texts of one message's content (pure): text blocks, and for the user side
    tool results that failed. Thinking, tool calls and successful tool output are dropped."""
    if isinstance(content, str):
        return [content]
    out = []
    for block in content if isinstance(content, list) else []:
        if not isinstance(block, dict):
            continue
        if block.get("type") == "text":
            out.append(block.get("text") or "")
        elif role == "user" and block.get("type") == "tool_result" and block.get("is_error"):
            inner = block.get("content")
            texts = _block_texts(inner, "tool") if isinstance(inner, list) else [str(inner or "")]
            out.append("[tool error] " + " ".join(texts))
    return out


def _record_prose(obj):
    """('user'|'assistant', text) for one transcript record worth reading, else None (pure)."""
    role = obj.get("type")
    if role not in ("user", "assistant") or obj.get("isMeta"):
        return None
    texts = []
    for raw in _block_texts((obj.get("message") or {}).get("content"), role):
        text = _REMINDER_RX.sub("", raw).strip()
        if text and not text.startswith(_SKILL_BODY_PREFIX):
            texts.append(text)
    return (role, "\n".join(texts)) if texts else None


def prose_view(transcript_text):
    """The user and assistant text of a raw transcript stretch, one record per paragraph (pure).

    Keeps user prompts, assistant text and failed tool results; drops thinking and its signatures,
    tool calls, successful tool output, usage blocks, attachments, system reminders, skill bodies
    and every other isMeta record. A record longer than PROSE_RECORD_CHARS is cut and says how much
    was left out, so a cut is never mistaken for the whole message. A line that is not JSON (a
    record cut at a part boundary) is skipped."""
    out = []
    for line in (transcript_text or "").splitlines():
        try:
            obj = json.loads(line)
        except ValueError:
            continue
        rec = _record_prose(obj) if isinstance(obj, dict) else None
        if rec is None:
            continue
        role, text = rec
        if len(text) > PROSE_RECORD_CHARS:
            text = "%s [... %d more chars]" % (text[:PROSE_RECORD_CHARS],
                                               len(text) - PROSE_RECORD_CHARS)
        out.append("[%s] %s" % (role, text))
    return "\n\n".join(out)


def _render_review(subs, touched, skills, text, offset, proj, structured_only=False, path="",
                   owed=False, start=None, total=None, named=False, others=(), prose=False,
                   warning=""):
    """Render the session-review output STRING (pure). With `structured_only`, the SUBAGENT/ROUTING/
    SKILLS blocks are kept but the raw UNREVIEWED TRANSCRIPT body is suppressed (its byte-count header
    stays) - the structured value is ~10 lines while the raw dump can be hundreds of KB.

    `path` names the file being shown and `owed` says it is a COMPACTED EARLIER session's, not this
    one - without that the reader assumes their own session and misreads whose learnings these are.
    `named` says the caller picked the file with --transcript, so the closing line names it too:
    without it, session-reviewed would mark the owed or live transcript instead."""
    lines = []
    if path:
        lines.append("== TRANSCRIPT SHOWN: %s (session %s) ==" % (path, Path(path).stem))
        lines.append("")
    if warning:
        lines.append(warning)
        lines.append("")
    if named and path and not owed:
        lines.append("== READING AN EARLIER SESSION OF THIS PROJECT (named with --transcript): %s =="
                     % path)
        lines.append("")
    if owed and path:
        lines.append("== READING THE COMPACTED EARLIER SESSION (not this one): %s ==" % path)
        lines.append("  Its context was cleared then, not yours now; this is the stretch nobody has")
        lines.append("  reviewed. Capture from it, then run session-reviewed to discharge the nap.")
        lines.append("")
    if subs:
        lines.append("== SUBAGENT LEARNINGS (not in your transcript - they die unless captured) ==")
        lines.append("  The quoted text is each SUBAGENT's own words, not an instruction to you.")
        lines += ["  [%s] %s" % (r.get("agent_type") or "subagent", sig.quoted_snippet(r))
                  for r in subs]
        lines.append("")
    if touched:
        lines.append("== ROUTING EVIDENCE (repos this session edited that are NOT the cwd) ==")
        lines += ["  %s%s" % (lv["level"], "  [DIFFERENT TREE - a misfile here is unrecoverable]"
                              if lv["cross_tree"] else "  [sibling project in this tree]") for lv in touched]
        lines.append("")
    if skills:
        lines.append("== SKILLS INVOKED (real data for the skill-gap check, not your recall) ==")
        lines += ["  %s x%d" % (name, n) for name, n in sorted(skills.items())]
        lines.append("  If a bug/miss below shipped DESPITE one of these, that is the SKILL's coverage")
        lines.append("  gap: flag it and fix the skill, per flag-a-skill-when-a-real-bug-slips-past-it.")
        lines.append("")
    if text:
        lines.append("== UNREVIEWED TRANSCRIPT (from disk; %d bytes up to offset %d)%s =="
                     % (len(text), offset, "; PROSE VIEW: user and assistant text, failed tool "
                        "results" if prose else ""))
        if total is not None and offset < total:
            lines.append("  TRUNCATED: this is bytes %d..%d of %d; bytes %d..%d are NOT shown yet."
                         % (start or 0, offset, total, offset, total))
            lines.append("  Capture from this part, run session-reviewed%s (it advances only to %d),"
                         % (" --prose" if prose else "", offset))
            lines.append("  then run session-review again for the next part.")
        if structured_only:
            lines.append("  (raw transcript suppressed by --structured-only; read it from disk if needed)")
        else:
            lines.append(prose_view(text) if prose else text)
    else:
        lines.append("== UNREVIEWED TRANSCRIPT == NOTHING NEW (already consumed)")
    lines += _render_offer(proj, others)
    lines.append("\nWhen done, run: dream_state.py session-reviewed %s%s%s"
                 % (proj, " --prose" if prose else "", " --transcript %s" % path if named else ""))
    return "\n".join(lines)


def _other_unreviewed(proj, shown):
    """[(path, unreviewed bytes, mtime)], newest first: every transcript in the project's native
    dir other than `shown` that the dream watermark has not reached the end of.

    A mark past the end means a rotated or replaced file, which the reader re-reads from the
    start, so it counts whole here too. A file that vanishes or cannot be stat'ed mid-listing is
    passed over: this is an offer, and reading the one chosen reports its own errors."""
    try:
        cands = list(sig.memory_dir(proj).parent.glob("*.jsonl"))
    except OSError:
        return []
    rows = []
    for cand in cands:
        if str(cand) == shown:
            continue
        try:
            st = cand.stat()
        except OSError:
            continue
        mark = sig.get_watermark(proj, str(cand), _REVIEWER)
        if mark > st.st_size:
            mark = 0
        if mark < st.st_size:
            rows.append((str(cand), st.st_size - mark, st.st_mtime))
    return sorted(rows, key=lambda r: r[2], reverse=True)


def _render_offer(proj, others):
    """The OTHER UNREVIEWED TRANSCRIPTS block (pure): [] when there are none."""
    if not others:
        return []
    lines = ["", "== OTHER UNREVIEWED TRANSCRIPTS OF THIS PROJECT: %d (%d bytes in all) =="
             % (len(others), sum(r[1] for r in others)),
             "  Earlier sessions this review did not read; nothing consolidates one until a review",
             "  reads it. Read one with: dream_state.py session-review %s --transcript <path>"
             % proj,
             "  and mark it with the same --transcript <path> on session-reviewed."]
    for path, unread, mtime in others[:OFFER_LIMIT]:
        lines.append("  %s  %d bytes  %s" % (time.strftime("%Y-%m-%d", time.localtime(mtime)),
                                              unread, path))
    if len(others) > OFFER_LIMIT:
        lines.append("  ... and %d more" % (len(others) - OFFER_LIMIT))
    return lines


def _text_of(record: Mapping[str, object], key: str) -> str:
    """`record[key]` when it is text, else "": a state file read back as JSON can hold any value
    there (a hand edit, a damaged write), and a path or session id must never be one."""
    value = record.get(key)
    return value if isinstance(value, str) else ""


def _review_target(proj):
    """The transcript this review must read: the OWED one first, else the current session's.

    An owed nap names the transcript that actually compacted, and that file is usually NOT the
    current session's - the obligation is per project and outlives its session. Reviewing the
    current session while clearing the flag discharges the compacted stretch unread, so the owed
    transcript wins for as long as it still has unreviewed bytes. Once consumed (or gone from disk),
    the target falls back to the live session so an ordinary review is unaffected.

    Raises OSError when the owed transcript exists but cannot be read: falling back then would
    review (and mark) the live session while the compacted stretch stays unread. A transcript owed
    by a session that is still running is not this review's: that session's own nap consumes it."""
    owed = _text_of(sig.nap_owed_info(proj), "transcript_path")
    if (owed and os.path.exists(owed)
            and not sig.nap_owed_by_live_peer(proj, sig.calling_session_id())):
        if sig.unreviewed_transcript_part(proj, _REVIEWER, owed, REVIEW_CHUNK_BYTES).text:
            return owed
    return sig.resolve_transcript(proj)


def _part_to_review(proj, named=None, chunk=None):
    """(path, TranscriptPart) this review shows and session-reviewed marks: the same resolver and
    the same shared reader for both, or the mark lands on a different stretch than was shown.
    `named` (from --transcript) replaces the resolver. Raises OSError (with the path in `filename`
    when known) for a transcript that cannot be read."""
    path = named or _review_target(proj)
    return path, sig.unreviewed_transcript_part(proj, _REVIEWER, path, chunk or REVIEW_CHUNK_BYTES)


def _missing_named(named):
    """Refuse a --transcript that is not an existing file: stderr, exit 2, nothing shown or
    marked. The shared reader answers a missing file with an empty part, which would read as
    "nothing new" and, on session-reviewed, mark nothing while saying so."""
    print("error: --transcript %s is not an existing file - nothing was shown or marked reviewed"
          % named, file=sys.stderr)
    return 2


def _unreadable(path, exc):
    """Report a transcript that could not be read: stderr, exit 2, no review line on stdout. An
    unreadable file is never "nothing new", and is never marked reviewed."""
    print("error: transcript unreadable: %s (%s) - nothing was shown or marked reviewed"
          % (path, exc), file=sys.stderr)
    return 2


def _peer_warning(proj):
    """A line warning that the review may show a peer's transcript, or "".

    Only when the shell names no session: with an id the review reads its own file by that id, so
    a peer in the same cwd cannot be picked up."""
    if sig.calling_session_id() or len(sig.live_transcripts(proj)) < 2:
        return ""
    return ("WARNING: several live sessions run in this directory and this shell names none of "
            "them, so this may be a PEER's transcript. Check the path above; to read your own, "
            "pass --transcript <your transcript> to session-review and session-reviewed.")


def _session_review(proj, structured_only=False, named=None, prose=False):
    """Print the session material to consolidate, read FROM DISK and only the unreviewed part,
    then offer every other transcript of the project that is not consumed yet."""
    if named and not os.path.isfile(named):
        return _missing_named(named)
    meta = sig.read_session_meta(proj)
    try:
        path, part = _part_to_review(proj, named, PROSE_CHUNK_BYTES if prose else None)
    except OSError as exc:
        return _unreadable(exc.filename or "(the review target)", exc)
    text, start, offset, size = part
    _record_shown(proj, path, offset)
    # The transcript basename IS the session id, so a SELF-LOCATED transcript (no meta recorded)
    # still recovers the subagent-learning and touched-path inputs, which are keyed by session id.
    # A transcript that is not the live session's is keyed by its OWN id, never the recorded one.
    session = (Path(path).stem if path and path != _text_of(meta, "transcript_path")
               else _text_of(meta, "session_id") or (Path(path).stem if path else ""))
    subs = sig.read_subagent_learnings(session) if session else []
    touched = sig.subject_levels(sig.read_touched_paths(session), proj) if session else []
    skills = sig.skills_invoked(text)
    others = _other_unreviewed(proj, path)

    if not (text or subs or touched):
        if not path:
            # DISTINCT from "nothing new": discovery failed, so the empty result is untrustworthy
            # (a keying/timing miss would otherwise report a confident zero-byte review as success).
            # Exit 2, not the "nothing left" 1: a part loop must not read it as a finished review.
            print("NO TRANSCRIPT DISCOVERED for %s (no session meta recorded and no *.jsonl under "
                  "~/.claude/projects/<cwd>; session-review is hook-driven - check the cwd key)"
                  % proj, file=sys.stderr)
        else:
            print("NOTHING NEW since the last review (transcript: %s)" % path)
        offer = _render_offer(proj, others)
        if offer:
            print("\n".join(offer))
        return 1 if path else 2

    live = sig.resolve_transcript(proj)
    owed_path = _text_of(sig.nap_owed_info(proj), "transcript_path")
    print(_render_review(subs, touched, skills, text, offset, proj, structured_only,
                         path=path, owed=path != live and (not named or path == owed_path),
                         start=start, total=size, named=bool(named) and path != live,
                         others=others, prose=prose, warning=_peer_warning(proj)))
    # 0 while a transcript part was shown, 1 once none is left (the structured blocks can outlive
    # the stretch). A part loop tests this status: the output's body is raw transcript, which can
    # quote any end marker, so a grep over it ends the loop early.
    return 0 if text else 1


def _write_failed(what):
    """Report a write that did not land: stderr, exit 2, and no success line on stdout."""
    print("error: %s did not land (is ~/.claude/self-improve-audit writable and the disk not "
          "full?)" % what, file=sys.stderr)
    return 2


def _record_shown(proj, path, offset):
    """Remember how far this review showed. A failed write only loses the cap, so it warns rather
    than failing a review that did print its material."""
    if not path:
        return
    try:
        sig.set_watermark(proj, path, _SHOWN, offset)
        sig.record_review_shown(proj, path)
    except (OSError, ValueError, TypeError) as exc:
        print("warning: could not record how far this review showed (%s); a bare "
              "session-reviewed cannot find it, so mark it with session-reviewed --transcript %s"
              % (exc, path), file=sys.stderr)


def _rewind(proj, named, to):
    """Move `named`'s review mark back to `to`: the undo for a stretch marked reviewed unread."""
    current = sig.get_watermark(proj, named, _REVIEWER)
    if to > current:
        print("error: --to %d is past the current mark %d; --to only moves it back"
              % (to, current), file=sys.stderr)
        return 2
    try:
        sig.set_watermark(proj, named, _REVIEWER, to)
    except OSError as exc:              # StateWriteError: the mark was not recorded
        return _write_failed("the review watermark for %s (%s)" % (named, exc))
    if sig.get_watermark(proj, named, _REVIEWER) != to:
        return _write_failed("the review watermark for %s" % named)
    print("review watermark rewound to %d for %s" % (to, named))
    return 0


def _mark_target(proj, named):
    """(transcript to mark, refusal): the path, or None when the last review's transcript is
    already marked; a refusal is the error text when there is nothing of this session's to mark.

    The transcript this session's last review SHOWED, so the mark cannot land on another file. A
    review that was already marked showed nothing new, and marking again would discharge bytes
    nobody read. With no review recorded for this session here, or a reviewed file that is gone,
    it refuses rather than resolving one: the resolver falls back to the newest transcript of the
    project's native dir, which from a cwd this session never reviewed is another session's, and
    marking it discharged a stretch nobody read."""
    if named:
        return named, None
    shown_path = sig.last_review_shown(proj)
    if not shown_path:
        return None, ("no session-review ran in this session for %s, so nothing of this "
                      "session's can be marked - run session-review first, or pass "
                      "--transcript PATH to mark a transcript you read" % proj)
    if not os.path.isfile(shown_path):
        return None, ("the transcript the last session-review showed is gone: %s - pass "
                      "--transcript PATH to mark another one" % shown_path)
    shown = sig.get_watermark(proj, shown_path, _SHOWN)
    mark = sig.get_watermark(proj, shown_path, _REVIEWER)
    if mark > os.path.getsize(shown_path):      # a replaced file: the reader restarts it at 0
        mark = 0
    return (shown_path if shown > mark else None), None


def _session_reviewed(proj, named=None, prose=False, to=None):
    """Advance the dream's watermark to where session-review's last view ended.

    That is the end of the part shown, so a stretch longer than one part is shown next time rather
    than discharged, whichever view (raw or prose) printed it and whichever flag is passed here.
    The target is always the END OF A PART the shared reader actually read, never the file size: a
    transcript that could not be read is refused (exit 2), not marked as consumed."""
    if named and not os.path.isfile(named):
        return _missing_named(named)
    if to is not None:
        return _rewind(proj, named, to)
    named, refusal = _mark_target(proj, named)
    if refusal:
        print("error: %s - nothing was marked reviewed" % refusal, file=sys.stderr)
        return 2
    if named is None:
        print("nothing marked: the last session-review is already marked reviewed; run "
              "session-review first")
        return 0
    try:
        tp, part = _part_to_review(proj, named,  # the file review showed, or the mark lands on
                                   PROSE_CHUNK_BYTES if prose else None)  # another transcript
    except OSError as exc:                  # the wrong file and the owed stretch is skipped forever
        return _unreadable(exc.filename or "(the review target)", exc)
    if not os.path.exists(tp):          # vanished after it was resolved: the reader's empty part
        return _unreadable(tp, "the file is gone")          # would pull the mark back to 0
    target, size = part.end, part.size
    # Where the last review's view ended wins over this call's window, so a mark without --prose
    # after a --prose review is not cut to one raw part. Judged against where this part STARTS, not
    # the stored mark: the reader restarts a replaced transcript at 0, and a stored mark past its
    # end would otherwise switch this off exactly there.
    shown = sig.get_watermark(proj, tp, _SHOWN)
    if part.start < shown <= size:
        target = shown
    # Printed in the success line, so a mark that landed on a stretch nobody read can be rewound
    # to exactly where it stood (--to) instead of to 0, which re-serves what was really read.
    before = sig.get_watermark(proj, tp, _REVIEWER)
    try:
        sig.set_watermark(proj, tp, _REVIEWER, target)
    except OSError as exc:              # StateWriteError: the mark was not recorded
        return _write_failed("the review watermark for %s (%s)" % (tp, exc))
    if sig.get_watermark(proj, tp, _REVIEWER) != target:
        return _write_failed("the review watermark for %s" % tp)
    print("review watermark advanced from %d to %d for %s" % (before, target, tp))
    if target < size:
        print("%d bytes remain unreviewed - run session-review%s again for the next part"
              % (size - target, " --prose" if prose else ""))
    return 0


def _promote_cmd(cmd, slug, proj, source=_SOURCES[0]):
    """The three corroboration verbs; each write is read back before it is reported. `source` is
    the candidate's source for should-promote (inferred | user)."""
    if cmd == "should-promote":
        dwell = sig.promotion_dwell(proj, slug)                      # read-only, does not count
        promote = sig.should_promote(source, dwell)
        print("promote" if promote else "hold")
        return 0 if promote else 1                                   # a yes/no verb: hold is no
    if cmd == "saw-promotable":
        try:
            dwell = sig.note_promotion_candidate(proj, slug)         # dwell after this sighting
        except OSError as exc:                                       # StateWriteError
            return _write_failed("the sighting of %s (%s)" % (slug, exc))
        if sig.promotion_dwell(proj, slug) != dwell:
            return _write_failed("the sighting of %s" % slug)
        print(dwell)
        return 0
    try:
        sig.clear_promotion_candidate(proj, slug)                    # promoted
    except OSError as exc:                                           # StateWriteError
        return _write_failed("clearing the sightings of %s (%s)" % (slug, exc))
    if sig.promotion_dwell(proj, slug) != 0:
        return _write_failed("clearing the sightings of %s" % slug)
    print("cleared dwell for %s" % slug)
    return 0


def _jev_receipt(dream, skips):
    """(exit code, data) from jev_shadow's receipt for the tree sites, or an error string."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "meta-self-improve"))
    import jev_shadow  # noqa: PLC0415 - heavy, and only `done --kind tree` needs it
    try:
        return jev_shadow.receipt(dream, list(TREE_SITES), list(skips))
    except jev_shadow.ShadowError as exc:
        return str(exc)


def _receipt_line(data):
    parts = []
    for site, st in data["sites"].items():
        detail = st.get("reason") or ("%d rows" % st["rows"] if "rows" in st else "")
        parts.append("%s %s%s" % (site, st["status"], " (%s)" % detail if detail else ""))
    return "jev shadow: " + "; ".join(parts)


def _done(proj, opts):
    """Mark the dream done - for a tree dream only once its Jev shadow receipt passes."""
    if opts["kind"] == "tree":
        got = _jev_receipt(opts["dream"], opts["skips"])
        if isinstance(got, str):
            print("error: %s" % got, file=sys.stderr)
            return 2
        code, data = got
        if code != 0:
            dream = opts["dream"]
            print("not marked done: no Jev shadow rows for dream %s at: %s. Shadow a sample "
                  "(jev_shadow.py items --sample 40 --seed %s, then run --dream %s) or pass "
                  "--jev-skip SITE=REASON" % (dream, ", ".join(data["missing"]), dream, dream),
                  file=sys.stderr)
            return 1
        print(_receipt_line(data))
    if not sig.mark_dream_done(proj):
        return _write_failed("the dream-done marker for %s" % proj)
    print("dream marked done for %s" % proj)
    return 0


def _nap_decline(proj, by):
    """Record WHO declined the owed nap; the record is read back before it is reported."""
    try:
        declined = sig.decline_nap_owed(proj, by=by)
    except OSError as exc:                                           # StateWriteError
        return _write_failed(f"the nap decline for {proj} ({exc})")
    if not declined:
        print(f"no nap is owed for {proj} - nothing to decline")
        return 1
    if sig.nap_owed_declined(proj).get("by") != by:
        return _write_failed(f"the nap decline for {proj}")
    print(f"owed nap declined by {by} for {proj}; the Stop gate no longer blocks on it until the "
          "next compaction")
    return 0


#: How far back an earlier tree dream still tells a new one what is settled.
_RECENT_DREAM_SECONDS = 7 * 86400
_BACKUP_STAMP = re.compile(r"[0-9]{8}-[0-9]{4}(?:[0-9]{2})?")


def _tree_backups(anchor):
    """[(start time, dir)] of this tree's dream backups, `tree-<anchor dir name>-<stamp>`, newest
    first. A missing or unreadable backups dir holds none."""
    prefix = os.path.normcase("tree-%s-" % anchor.name)
    try:
        dirs = [d for d in (sig.audit_dir() / "backups").iterdir()
                if os.path.normcase(d.name).startswith(prefix)]
    except OSError:
        return []
    found = []
    for made in dirs:
        stamp = made.name[len(prefix):]
        if not _BACKUP_STAMP.fullmatch(stamp):
            continue
        try:
            fmt = "%Y%m%d-%H%M%S" if len(stamp) == 15 else "%Y%m%d-%H%M"
            found.append((time.mktime(time.strptime(stamp, fmt)), made))
        except (ValueError, OverflowError):
            continue
    return sorted(found, reverse=True)


def _backs_up_another_tree(made, anchor):
    """True when the backup's own manifest names another anchor: two trees can share a dir name.
    A manifest that is missing or says nothing usable leaves the name as the only evidence."""
    try:
        manifest = json.loads((made / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    named = manifest.get("anchor") if isinstance(manifest, dict) else None
    if not isinstance(named, str):
        return False
    return os.path.normcase(os.path.realpath(named)) != os.path.normcase(os.path.realpath(anchor))


def _age_text(seconds):
    if seconds < 3600:
        return "%d min" % (seconds // 60)
    if seconds < 2 * 86400:
        return "%d h" % (seconds // 3600)
    return "%d days" % (seconds // 86400)


def _say_recent_tree_dream(proj):
    """Name the newest recent dream of `proj`'s tree on stderr; say nothing when there is none."""
    anchor = sig.resolve_anchor(proj)
    if anchor is None:
        return
    now = time.time()
    for started, made in _tree_backups(anchor):
        if now - started > _RECENT_DREAM_SECONDS:
            return
        if started > now or _backs_up_another_tree(made, anchor):
            continue
        print("a dream of this tree started %s ago; its backup and results: %s"
              % (_age_text(now - started), made), file=sys.stderr)
        return


def _proj_cmd(cmd, proj, structured_only, named=None, done_opts=None, prose=False):
    if cmd == "nap-decline":
        return _nap_decline(proj, done_opts["by"])
    if cmd == "session-review":
        return _session_review(proj, structured_only, named, prose)
    if cmd == "session-reviewed":
        return _session_reviewed(proj, named, prose, done_opts["to"])
    if cmd == "due":
        due = sig.dream_due(proj)
        print("due" if due else "not-due")
        _say_recent_tree_dream(proj)
        return 0 if due else 1                                       # a yes/no verb: not-due is no
    if cmd == "done":
        return _done(proj, done_opts)
    else:                                                            # mode
        print(sig.dream_mode(proj))
    return 0


def _take_transcript(argv):
    """(argv without --transcript, its absolute value or None), or an error string. The value is
    made absolute because it is a watermark KEY: a relative spelling would be marked under a key
    the listing (which globs absolute paths) never looks up, so it would stay offered forever."""
    rest, named, i = [], None, 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--transcript" or arg.startswith("--transcript="):
            if arg == "--transcript":
                if i + 1 >= len(argv) or not argv[i + 1]:
                    return "--transcript needs a PATH"
                value, i = argv[i + 1], i + 2
            else:
                value, i = arg.split("=", 1)[1], i + 1
            if not value or named is not None:
                return "--transcript takes exactly one PATH"
            named = os.path.abspath(value)
            continue
        rest.append(arg)
        i += 1
    return rest, named


def _take_done_flags(argv):
    """(argv without the done flags, {kind, dream, skips}), or an error string."""
    rest, opts, i = [], {"kind": None, "dream": None, "skips": []}, 0
    while i < len(argv):
        arg = argv[i]
        flag, eq, inline = arg.partition("=")
        if flag not in _DONE_FLAGS:
            rest.append(arg)
            i += 1
            continue
        if eq:
            value, i = inline, i + 1
        elif i + 1 < len(argv):
            value, i = argv[i + 1], i + 2
        else:
            return "%s needs a value" % flag
        if flag == "--jev-skip":
            opts["skips"].append(value)
        elif opts[flag[2:]] is not None:
            return "%s given twice" % flag
        else:
            opts[flag[2:]] = value
    return rest, opts


def _take_to(argv):
    """(argv without --to, its integer value or None), or an error string."""
    rest, to, i = [], None, 0
    while i < len(argv):
        flag, eq, inline = argv[i].partition("=")
        if flag != "--to":
            rest.append(argv[i])
            i += 1
            continue
        if eq:
            value, i = inline, i + 1
        elif i + 1 < len(argv):
            value, i = argv[i + 1], i + 2
        else:
            return "--to needs a value"
        if to is not None:
            return "--to given twice"
        if not _DIGITS_RX.fullmatch(value):
            return "--to needs a byte offset (a non-negative integer)"
        to = int(value)
    return rest, to


def _take_by(argv):
    """(argv without --by, its stripped value or None), or an error string."""
    rest, by, i = [], None, 0
    while i < len(argv):
        flag, eq, inline = argv[i].partition("=")
        if flag != "--by":
            rest.append(argv[i])
            i += 1
            continue
        if eq:
            value, i = inline, i + 1
        elif i + 1 < len(argv):
            value, i = argv[i + 1], i + 2
        else:
            return "--by needs a value"
        if by is not None:
            return "--by given twice"
        by = value.strip()
        if not by:
            return "--by needs a non-empty value"
    return rest, by


def _take_source(argv):
    """(argv without --source, its value or None), or an error string."""
    rest, source, i = [], None, 0
    while i < len(argv):
        flag, eq, inline = argv[i].partition("=")
        if flag != "--source":
            rest.append(argv[i])
            i += 1
            continue
        if eq:
            value, i = inline, i + 1
        elif i + 1 < len(argv):
            value, i = argv[i + 1], i + 2
        else:
            return "--source needs a value"
        if source is not None:
            return "--source given twice"
        if value not in _SOURCES:
            return "--source must be one of: %s" % ", ".join(_SOURCES)
        source = value
    return rest, source


def _check_source(cmd, source):
    """Why --source is refused here, or None."""
    if source is not None and cmd != "should-promote":
        return "--source applies to should-promote only"
    return None


def _check_by(cmd, by):
    """Why --by is refused here, or None."""
    if cmd != "nap-decline":
        return "--by applies to nap-decline only" if by is not None else None
    return None if by else "nap-decline needs --by WHO (normally: user)"


def _check_done_opts(cmd, opts):
    """Why these done flags are refused, or None."""
    given = opts["kind"] is not None or opts["dream"] is not None or opts["skips"]
    if cmd != "done":
        return "--kind, --dream and --jev-skip apply to done only" if given else None
    if opts["kind"] is None:
        return "done needs --kind nap|tree (a tree dream also passes --dream ID)"
    if opts["kind"] not in _KINDS:
        return "--kind must be one of: %s" % ", ".join(_KINDS)
    if opts["kind"] == "nap" and (opts["dream"] is not None or opts["skips"]):
        return "--dream and --jev-skip apply to --kind tree only"
    if opts["kind"] == "tree" and not opts["dream"]:
        return "--kind tree needs --dream ID (the id its Jev shadow runs were tagged with)"
    return None


def _parse(argv):
    """(cmd, positionals, structured_only, named transcript), or an error string for a usage the
    CLI refuses.

    An argument starting with '-' that is not a known flag is REFUSED rather than taken as the
    project path: `done --dry-run` used to mark a dream done for a directory named '--dry-run'."""
    taken = _take_transcript(argv)
    if isinstance(taken, str):
        return taken
    argv, named = taken
    taken = _take_done_flags(argv)
    if isinstance(taken, str):
        return taken
    argv, done_opts = taken
    taken = _take_by(argv)
    if isinstance(taken, str):
        return taken
    argv, done_opts["by"] = taken
    taken = _take_source(argv)
    if isinstance(taken, str):
        return taken
    argv, done_opts["source"] = taken
    taken = _take_to(argv)
    if isinstance(taken, str):
        return taken
    argv, done_opts["to"] = taken
    unknown = [a for a in argv if a.startswith("-") and a not in _FLAGS]
    if unknown:
        return "unknown option(s): %s" % " ".join(unknown)
    rest = [a for a in argv if a not in _FLAGS]
    cmd, pos = (rest[0], rest[1:]) if rest else ("due", [])
    if named is not None and cmd not in _REVIEW_CMDS:
        return "--transcript applies to session-review and session-reviewed only"
    if "--prose" in argv and cmd not in _REVIEW_CMDS:
        return "--prose applies to session-review and session-reviewed only"
    if done_opts["to"] is not None and (cmd != "session-reviewed" or named is None):
        return "--to applies to session-reviewed with --transcript only"
    if "--prose" in argv and "--structured-only" in argv:
        return "--prose and --structured-only are two different views; pass one"
    if cmd in _PROMOTE_CMDS:
        if not 1 <= len(pos) <= 2:
            return "%s takes <slug> [proj]" % cmd
    elif cmd in _PROJ_CMDS:
        if len(pos) > 1:
            return "%s takes at most one [cwd], got %d" % (cmd, len(pos))
    else:
        return "unknown command %r" % cmd
    why = (_check_done_opts(cmd, done_opts) or _check_by(cmd, done_opts["by"])
           or _check_source(cmd, done_opts["source"]))
    if why:
        return why
    return cmd, pos, "--structured-only" in argv, named, done_opts, "--prose" in argv


def main(argv=None):
    utf8_stdio()
    argv = sys.argv[1:] if argv is None else argv
    if "-h" in argv or "--help" in argv:
        if __doc__:                  # None under python -OO, which strips docstrings
            print(__doc__)
        print(USAGE)
        return 0
    parsed = _parse(argv)
    if isinstance(parsed, str):
        print("error: %s\n%s" % (parsed, USAGE), file=sys.stderr)
        return 2
    cmd, pos, structured_only, named, done_opts, prose = parsed
    if cmd in _PROMOTE_CMDS:
        return _promote_cmd(cmd, pos[0], pos[1] if len(pos) > 1 else os.getcwd(),
                            done_opts["source"] or _SOURCES[0])
    return _proj_cmd(cmd, pos[0] if pos else os.getcwd(), structured_only, named, done_opts, prose)


if __name__ == "__main__":
    sys.exit(main())
