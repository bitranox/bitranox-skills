"""Tests for dream_state.py (meta-dream cadence-marker CLI). ASCII only."""
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest

import dream_state as D


@pytest.fixture
def home(tmp_path, monkeypatch):
    h = tmp_path / "home"
    (h / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(h))
    monkeypatch.setenv("USERPROFILE", str(h))
    return h


def _mem(proj="/p/x"):
    d = D.sig.memory_dir(proj)
    d.mkdir(parents=True, exist_ok=True)
    (d / "a.md").write_text("x", encoding="utf-8")


def test_due_reports_not_due_without_memory(home, capsys):
    # a yes/no verb: "not-due" is the answer no, so exit 1 (the word is still printed)
    assert D.main(["due", "/p/x"]) == 1
    assert capsys.readouterr().out.strip() == "not-due"


def test_due_reports_due_with_fresh_memory(home, capsys):
    _mem()
    assert D.main(["due", "/p/x"]) == 0
    assert capsys.readouterr().out.strip() == "due"


def test_done_marks_and_silences(home, capsys):
    _mem()
    assert D.main(["done", "/p/x", "--kind", "nap"]) == 0
    capsys.readouterr()
    D.main(["due", "/p/x"])
    assert capsys.readouterr().out.strip() == "not-due"  # just dreamed -> not due


def test_mode_default_and_off(home, capsys):
    assert D.main(["mode", "/p/x"]) == 0
    assert capsys.readouterr().out.strip() == "propose"
    D.sig.save_config({"dream_mode": "off"})
    D.main(["mode", "/p/x"])
    assert capsys.readouterr().out.strip() == "off"


def test_unknown_command_errors(home):
    assert D.main(["frobnicate", "/p/x"]) == 2


# ---- session-review: the dream reads the session from DISK, incrementally --------------------

def _session(home, proj, tmp_path, text):
    tp = tmp_path / "sess.jsonl"
    # Bytes, not write_text: a real transcript is LF-only JSONL on every platform, and text mode
    # on Windows writes CRLF, which moves every byte offset a reader test asserts.
    tp.write_bytes(text.encode("utf-8"))
    D.sig.record_session_meta(proj, "sid1", str(tp))
    return tp


def test_session_review_prints_unreviewed_transcript_then_reviewed_advances(home, tmp_path, capsys):
    # This is the compaction fix: the dream reads the FILE (which survives compaction), not its
    # context - and never re-reads what it already consumed.
    proj = "/p/x"
    _session(home, proj, tmp_path, '{"type":"user","message":{"content":"the flag is --check-tree"}}\n')
    assert D.main(["session-review", proj]) == 0
    out = capsys.readouterr().out
    assert "--check-tree" in out                      # the on-disk content came back

    assert D.main(["session-reviewed", proj]) == 0    # advance the mark
    capsys.readouterr()
    D.main(["session-review", proj])
    out2 = capsys.readouterr().out
    assert "--check-tree" not in out2                 # already consumed -> not re-fed to the model


def test_session_review_surfaces_buffered_subagent_learnings_and_touched_paths(home, tmp_path, capsys):
    # routing evidence is about LEVELS, so the touched path must live under a real CLAUDE.md-bearing
    # dir (a path under no level is not routable and is correctly not surfaced)
    tree = tmp_path / "tree"
    (tree / ".claude-memory").mkdir(parents=True)
    (tree / "CLAUDE.md").write_text("top\n", encoding="utf-8")
    for p in ("cwdproj", "otherproj"):
        (tree / p).mkdir()
        (tree / p / "CLAUDE.md").write_text("proj\n", encoding="utf-8")
    proj = str(tree / "cwdproj")
    _session(home, proj, tmp_path, '{"type":"user","message":{"content":"hi"}}\n')
    D.sig.record_session_meta(proj, "sidZ", str(tmp_path / "sess.jsonl"))
    D.sig.buffer_subagent_learning("sidZ", {"agent_type": "Explore", "snippet": "rehome over-promotes"})
    D.sig.record_touched_path("sidZ", str(tree / "otherproj" / "x.py"))
    D.main(["session-review", proj])
    out = capsys.readouterr().out
    assert "rehome over-promotes" in out              # subagent findings are a dream input
    assert str(tree / "otherproj") in out             # so is the routing evidence


def test_session_review_targets_the_transcript_that_actually_compacted(home, tmp_path, capsys):
    # The obligation is per-PROJECT, the material per-SESSION. Reviewing only the CURRENT session
    # while clearing the flag discharges the compacted session's stretch unread - measured
    # 2026-08-10, where 5.6 MB of an earlier session sat unreviewed behind a 3-day-old flag.
    proj = "/p/x"
    old = tmp_path / "compacted.jsonl"
    old.write_text('{"type":"user","message":{"content":"the OLD lesson"}}\n', encoding="utf-8")
    _session(home, proj, tmp_path, '{"type":"user","message":{"content":"the NEW turn"}}\n')
    D.sig.mark_nap_owed(proj, session_id="sid-old", transcript_path=str(old))

    assert D.main(["session-review", proj]) == 0
    out = capsys.readouterr().out
    assert "the OLD lesson" in out                    # the owed transcript is what comes back
    assert str(old) in out                            # and it says which file it is showing


def test_an_owed_transcript_whose_tail_is_one_huge_line_is_still_the_target(home, tmp_path, capsys):
    # The "does the owed transcript still have unreviewed bytes?" probe read the NEWEST 2 MB and
    # dropped the partial first line - so an unreviewed stretch that was one line over 2 MB read as
    # "nothing new", and the review fell back to the live session with the owed stretch unread.
    proj = "/p/x"
    old = tmp_path / "compacted.jsonl"
    old.write_bytes(b'{"type":"user","message":{"content":"the OLD lesson ' + b"x" * 2_100_000
                    + b'"}}\n')
    _session(home, proj, tmp_path, '{"type":"user","message":{"content":"the NEW turn"}}\n')
    D.sig.mark_nap_owed(proj, session_id="sid-old", transcript_path=str(old))
    assert D._review_target(proj) == str(old)


def test_session_reviewed_marks_the_owed_transcript_it_showed(home, tmp_path, capsys):
    # review and reviewed must agree on the file, or the watermark advances on the wrong one and
    # the owed stretch is skipped forever.
    proj = "/p/x"
    old = tmp_path / "compacted.jsonl"
    old.write_text('{"type":"user","message":{"content":"the OLD lesson"}}\n', encoding="utf-8")
    _session(home, proj, tmp_path, '{"type":"user","message":{"content":"the NEW turn"}}\n')
    D.sig.mark_nap_owed(proj, session_id="sid-old", transcript_path=str(old))

    D.main(["session-review", proj])
    capsys.readouterr()
    assert D.main(["session-reviewed", proj]) == 0
    assert str(old) in capsys.readouterr().out
    assert D.sig.get_watermark(proj, str(old), "dream") == old.stat().st_size

    D.main(["session-review", proj])                  # owed one consumed -> back to this session
    out = capsys.readouterr().out
    assert "the NEW turn" in out


def test_session_review_ignores_an_owed_transcript_that_is_gone(home, tmp_path, capsys):
    # a deleted or rotated transcript must not strand the review on a path that cannot be read
    proj = "/p/x"
    _session(home, proj, tmp_path, '{"type":"user","message":{"content":"the NEW turn"}}\n')
    D.sig.mark_nap_owed(proj, session_id="sid-old", transcript_path=str(tmp_path / "gone.jsonl"))
    assert D.main(["session-review", proj]) == 0
    assert "the NEW turn" in capsys.readouterr().out


def test_session_review_reads_a_non_string_owed_transcript_as_none_owed(home, tmp_path, capsys):
    # The marker is JSON on disk, so a damaged one can hold any value where the path goes: a list
    # there made os.path.exists raise TypeError and the whole review died.
    proj = "/p/x"
    _session(home, proj, tmp_path, '{"type":"user","message":{"content":"the NEW turn"}}\n')
    D.sig.mark_nap_owed(proj, session_id="sid-old", transcript_path=str(tmp_path / "x.jsonl"))
    marker = D.sig.nap_owed_file(proj)
    data = json.loads(marker.read_text(encoding="utf-8"))
    data["transcript_path"] = ["not", "a", "path"]
    marker.write_text(json.dumps(data), encoding="utf-8")
    assert D.main(["session-review", proj]) == 0
    assert "the NEW turn" in capsys.readouterr().out


def test_session_review_is_quiet_when_nothing_new(home, tmp_path, capsys):
    proj = "/p/x"
    _session(home, proj, tmp_path, '{"type":"user","message":{"content":"x"}}\n')
    D.main(["session-review", proj])
    capsys.readouterr()
    D.main(["session-reviewed", proj])
    capsys.readouterr()
    # Exit 1 is the answer "nothing left", the same 0/1 split `due` uses: a part loop tests the
    # exit status instead of grepping a file whose body is raw transcript and can quote the marker.
    assert D.main(["session-review", proj]) == 1
    assert "NOTHING NEW" in capsys.readouterr().out.upper()


def test_session_review_exits_0_while_transcript_bytes_are_shown(home, tmp_path, capsys):
    # The body quoting the end marker must not change the verdict: only the exit status decides.
    proj = "/p/x"
    _session(home, proj, tmp_path, '{"type":"user","message":{"content":"grep NOTHING NEW"}}\n')
    assert D.main(["session-review", proj]) == 0
    assert "grep NOTHING NEW" in capsys.readouterr().out


def test_session_review_exits_1_when_only_routing_evidence_is_left(home, tmp_path, capsys):
    # The structured blocks (routing evidence, subagent learnings) outlive the transcript stretch,
    # so the consumed case renders the full review: it must still exit 1 and say NOTHING NEW,
    # or a part loop never ends there (measured: it printed "(none - already consumed)" and 0).
    tree = tmp_path / "tree"
    (tree / ".claude-memory").mkdir(parents=True)
    (tree / "CLAUDE.md").write_text("top\n", encoding="utf-8")
    for p in ("cwdproj", "otherproj"):
        (tree / p).mkdir()
        (tree / p / "CLAUDE.md").write_text("proj\n", encoding="utf-8")
    proj = str(tree / "cwdproj")
    _session(home, proj, tmp_path, '{"type":"user","message":{"content":"hi"}}\n')
    D.sig.record_session_meta(proj, "sidZ", str(tmp_path / "sess.jsonl"))
    D.sig.record_touched_path("sidZ", str(tree / "otherproj" / "x.py"))
    assert D.main(["session-review", proj]) == 0
    capsys.readouterr()
    assert D.main(["session-reviewed", proj]) == 0
    capsys.readouterr()
    assert D.main(["session-review", proj]) == 1
    out = capsys.readouterr().out
    assert str(tree / "otherproj") in out              # the routing evidence is still shown
    assert "NOTHING NEW" in out


def test_session_review_part_loop_ends_on_the_exit_status(home, tmp_path, capsys, monkeypatch):
    # The loop the docs prescribe: review, mark, repeat while session-review exits 0. Three parts,
    # each line quoting the marker, so a grep-based loop would stop after the first.
    proj = "/p/x"
    line = '{"type":"user","message":{"content":"NOTHING NEW %s"}}\n' % ("x" * 60)
    _session(home, proj, tmp_path, line * 3)
    monkeypatch.setattr(D, "REVIEW_CHUNK_BYTES", len(line))
    rounds = 0
    while D.main(["session-review", proj]) == 0:
        rounds += 1
        assert D.main(["session-reviewed", proj]) == 0
        assert rounds < 10
    assert rounds == 3
    assert "NOTHING NEW" in capsys.readouterr().out


def test_session_review_without_a_known_transcript_reports_discovery_failure(home, capsys):
    # "couldn't find a transcript" must be DISTINCT from "nothing new" - collapsing them silently
    # reviews zero bytes on a keying/timing miss while reporting success. Exit 2, not the
    # "nothing left" 1, so a part loop never reads a failed discovery as a finished review.
    assert D.main(["session-review", "/unknown/proj"]) == 2
    cap = capsys.readouterr()
    assert "NO TRANSCRIPT DISCOVERED" in cap.err          # an exit-2 error goes to stderr
    assert "NOTHING NEW" not in (cap.out + cap.err).upper()


def _place_native_transcript(proj, text):
    """Write a *.jsonl under the project's native dir WITHOUT recording session meta (the
    post-/clear manual-run case: no Stop hook has recorded the transcript path yet)."""
    d = D.sig.memory_dir(proj).parent
    d.mkdir(parents=True, exist_ok=True)
    tp = d / "sessABC.jsonl"
    tp.write_text(text, encoding="utf-8")
    return tp


def test_session_review_self_locates_transcript_when_meta_absent(home, tmp_path, capsys):
    proj = "/p/x"
    _place_native_transcript(proj, '{"type":"user","message":{"content":"the flag is --check-tree"}}\n')
    assert D.main(["session-review", proj]) == 0
    out = capsys.readouterr().out
    assert "--check-tree" in out                       # self-located and reviewed, not a silent miss
    assert "NOTHING NEW" not in out.upper()


def test_session_reviewed_advances_watermark_for_a_self_located_transcript(home, tmp_path, capsys):
    proj = "/p/x"
    _place_native_transcript(proj, '{"type":"user","message":{"content":"--check-tree lives here"}}\n')
    assert D.main(["session-review", proj]) == 0
    capsys.readouterr()
    assert D.main(["session-reviewed", proj]) == 0     # must resolve the self-located path too
    capsys.readouterr()
    D.main(["session-review", proj])
    assert "--check-tree" not in capsys.readouterr().out   # already consumed -> not re-fed


# ---- corroboration gate (defect F): saw-promotable / should-promote / promoted --------------

def test_should_promote_is_read_only(home, capsys):
    # Querying must NOT count as a sighting. Asked from the SAME project that recorded, the answer
    # could only stay "hold" either way, so the read has to come from a SECOND project: if the query
    # recorded, that project would become the corroborator and the verdict would flip to "promote".
    D.main(["saw-promotable", "s", "/p/a"])
    capsys.readouterr()
    for _ in range(3):
        D.main(["should-promote", "s", "/p/b"])
        assert capsys.readouterr().out.strip() == "hold"          # still one corroborator


def test_repeat_sightings_in_one_project_never_corroborate(home, capsys):
    """One act of judgement re-derived is not corroboration. A deep crosstree fan-out re-reads the
    same UNCHANGED fact bodies on every run, so a per-run sighting counter let run 2 corroborate
    run 1 with no new evidence - 84 sightings were recorded in a single measured pass."""
    for _ in range(84):
        assert D.main(["saw-promotable", "s", "/p/x"]) == 0
        assert capsys.readouterr().out.strip() == "1"             # one project, one corroborator
    assert D.main(["should-promote", "s", "/p/x"]) == 1        # hold is the answer no
    assert capsys.readouterr().out.strip() == "hold"


def test_two_sightings_in_one_project_still_hold(home, capsys):
    D.main(["saw-promotable", "s", "/p/x"])
    D.main(["saw-promotable", "s", "/p/x"])
    capsys.readouterr()
    assert D.main(["should-promote", "s", "/p/x"]) == 1
    assert capsys.readouterr().out.strip() == "hold"              # N=2 from one project: not evidence


def test_two_distinct_projects_corroborate(home, capsys):
    # Real corroboration must still work: the fix tightens WHAT counts, not whether anything counts.
    # A model-inferred fact routed to the tree top needs >= 2 distinct projects before it may promote.
    assert D.main(["saw-promotable", "some-slug", "/p/a"]) == 0
    assert capsys.readouterr().out.strip() == "1"                 # dwell after the first project
    assert D.main(["should-promote", "some-slug", "/p/a"]) == 1
    assert capsys.readouterr().out.strip() == "hold"              # one project: not yet
    assert D.main(["saw-promotable", "some-slug", "/p/b"]) == 0
    assert capsys.readouterr().out.strip() == "2"
    assert D.main(["should-promote", "some-slug", "/p/a"]) == 0
    assert capsys.readouterr().out.strip() == "promote"           # readable from either project
    assert D.main(["should-promote", "some-slug", "/p/b"]) == 0
    assert capsys.readouterr().out.strip() == "promote"


def test_promoted_clears_every_project_sighting(home, capsys):
    D.main(["saw-promotable", "s", "/p/a"])
    D.main(["saw-promotable", "s", "/p/b"])
    capsys.readouterr()
    assert D.main(["promoted", "s", "/p/a"]) == 0
    capsys.readouterr()
    # /p/b's sighting went too - a leftover entry would let one later sighting re-trip the gate
    assert D.main(["saw-promotable", "s", "/p/b"]) == 0
    assert capsys.readouterr().out.strip() == "1"
    assert D.main(["should-promote", "s", "/p/b"]) == 1
    assert capsys.readouterr().out.strip() == "hold"


def test_a_user_stated_rule_seen_in_one_project_promotes_with_source_user(home, capsys):
    """The gate promotes a user-stated concrete rule eagerly, but the verb used to judge every
    candidate as model-inferred, so it printed hold for such a rule seen in one project and the
    skill text had to tell readers to override the printed word."""
    D.main(["saw-promotable", "s", "/p/a"])
    capsys.readouterr()
    assert D.main(["should-promote", "s", "/p/a", "--source", "user"]) == 0
    assert capsys.readouterr().out.strip() == "promote"
    assert D.main(["should-promote", "--source=user", "never-sighted", "/p/a"]) == 0
    assert capsys.readouterr().out.strip() == "promote"


def test_should_promote_without_source_still_judges_a_model_inferred_candidate(home, capsys):
    D.main(["saw-promotable", "s", "/p/a"])
    capsys.readouterr()
    assert D.main(["should-promote", "s", "/p/a"]) == 1
    assert capsys.readouterr().out.strip() == "hold"
    assert D.main(["should-promote", "s", "/p/a", "--source", "inferred"]) == 1
    assert capsys.readouterr().out.strip() == "hold"
    D.main(["saw-promotable", "s", "/p/b"])
    capsys.readouterr()
    assert D.main(["should-promote", "s", "/p/a"]) == 0
    assert capsys.readouterr().out.strip() == "promote"


def test_should_promote_with_source_user_stays_read_only(home, capsys):
    D.main(["saw-promotable", "s", "/p/a"])
    D.main(["should-promote", "s", "/p/b", "--source", "user"])
    capsys.readouterr()
    assert D.main(["should-promote", "s", "/p/b"]) == 1          # /p/b was not recorded
    assert capsys.readouterr().out.strip() == "hold"


@pytest.mark.parametrize("argv, why", [
    (["should-promote", "s", "--source", "eager"], "--source must be one of: inferred, user"),
    (["should-promote", "s", "--source"], "--source needs a value"),
    (["should-promote", "s", "--source", "user", "--source", "user"], "--source given twice"),
    (["saw-promotable", "s", "--source", "user"], "--source applies to should-promote only"),
    (["due", "--source", "user"], "--source applies to should-promote only"),
])
def test_source_refuses_a_bad_value_or_another_verb(home, capsys, argv, why):
    assert D.main(argv) == 2
    err = capsys.readouterr().err
    assert why in err
    assert D.sig.promotion_dwell("/p/a", "s") == 0               # nothing recorded on a refusal


def test_session_review_reports_which_skills_actually_ran(home, tmp_path, capsys):
    """P2: the skill-gap correlation (flag-a-skill-when-a-real-bug-slips-past-it) needs REAL
    invocation data - in a long session the early Skill calls have scrolled out of context, so
    the dream must read them from the transcript rather than recall them."""
    proj = "/p/x"
    _session(home, proj, tmp_path, "\n".join([
        '{"type":"assistant","message":{"content":[{"type":"tool_use","name":"Skill",'
        '"input":{"skill":"compuse-git"}}]}}',
        '{"type":"assistant","message":{"content":[{"type":"tool_use","name":"Skill",'
        '"input":{"skill":"compuse-git"}}]}}',
        '{"type":"assistant","message":{"content":[{"type":"tool_use","name":"Bash",'
        '"input":{"command":"ls"}}]}}',
    ]) + "\n")
    assert D.main(["session-review", proj]) == 0
    out = capsys.readouterr().out
    assert "compuse-git" in out and "x2" in out, out


def test_session_review_omits_the_skill_line_when_none_ran(home, tmp_path, capsys):
    proj = "/p/x"
    _session(home, proj, tmp_path, '{"type":"user","message":{"content":"plain text"}}\n')
    assert D.main(["session-review", proj]) == 0
    assert "SKILLS INVOKED" not in capsys.readouterr().out


# ---- a stretch over the review chunk is reviewed in parts, never silently cut ----------------

def _big_transcript(home, tmp_path, size_bytes):
    """EARLY on the first line, LATE on the last, filler lines between: `size_bytes` in all."""
    filler = '{"type":"user","message":{"content":"' + "f" * 980 + '"}}\n'
    early = '{"type":"user","message":{"content":"EARLY-MARKER"}}\n'
    late = '{"type":"user","message":{"content":"LATE-MARKER"}}\n'
    n = max(0, (size_bytes - len(early) - len(late)) // len(filler))
    return _session(home, "/p/big", tmp_path, early + filler * n + late)


def test_a_stretch_over_the_chunk_is_shown_oldest_first_and_says_it_is_truncated(
        home, tmp_path, capsys):
    tp = _big_transcript(home, tmp_path, 2 * D.REVIEW_CHUNK_BYTES)
    size = tp.stat().st_size
    assert D.main(["session-review", "/p/big"]) == 0
    out = capsys.readouterr().out
    assert "EARLY-MARKER" in out and "LATE-MARKER" not in out
    assert "TRUNCATED" in out

    assert D.main(["session-reviewed", "/p/big"]) == 0
    mark = D.sig.get_watermark("/p/big", str(tp), "dream")
    assert 0 < mark < size, "reviewed may only advance past what was SHOWN"
    assert tp.read_bytes()[mark - 1:mark] == b"\n", "the cut lands on a line end"
    capsys.readouterr()

    # Keep going part by part: every byte is shown exactly once, and the end is reached.
    shown = len(out.encode("utf-8"))
    for _ in range(4):
        assert D.main(["session-review", "/p/big"]) == 0
        part = capsys.readouterr().out
        shown += len(part.encode("utf-8"))
        assert D.main(["session-reviewed", "/p/big"]) == 0
        capsys.readouterr()
        if "LATE-MARKER" in part:
            break
    assert "LATE-MARKER" in part
    assert D.sig.get_watermark("/p/big", str(tp), "dream") == size
    assert shown >= size, "no part was skipped"
    D.main(["session-review", "/p/big"])
    assert "NOTHING NEW" in capsys.readouterr().out.upper()


def test_a_stretch_under_the_chunk_is_shown_whole_and_not_marked_truncated(
        home, tmp_path, capsys):
    """Control: the ordinary case is one pass, as before."""
    _big_transcript(home, tmp_path, 40_000)
    assert D.main(["session-review", "/p/big"]) == 0
    out = capsys.readouterr().out
    assert "EARLY-MARKER" in out and "LATE-MARKER" in out and "TRUNCATED" not in out


# ---- a failed write is reported, never a success line -----------------------------------------

NO_CHMOD = not hasattr(os, "geteuid") or os.geteuid() == 0


@pytest.fixture
def locked_audit(home):
    audit = home / ".claude" / "self-improve-audit"
    audit.mkdir(parents=True, exist_ok=True)
    audit.chmod(0o555)
    yield audit
    audit.chmod(0o755)


@pytest.mark.skipif(NO_CHMOD, reason="needs a non-root POSIX user for a read-only dir")
def test_done_reports_a_marker_it_could_not_write(home, locked_audit, capsys):
    _mem("/p/y")
    assert D.main(["done", "/p/y", "--kind", "nap"]) == 2
    captured = capsys.readouterr()
    assert "marked done" not in captured.out and "error" in captured.err


@pytest.mark.skipif(NO_CHMOD, reason="needs a non-root POSIX user for a read-only dir")
def test_session_reviewed_reports_a_watermark_it_could_not_write(home, tmp_path, capsys):
    # The session meta is recorded BEFORE the dir is locked, so the transcript is found and only
    # the watermark write can fail.
    tp = _session(home, "/p/w", tmp_path, '{"type":"user","message":{"content":"x"}}\n')
    audit = home / ".claude" / "self-improve-audit"
    audit.chmod(0o555)
    try:
        assert D.main(["session-reviewed", "/p/w", "--transcript", str(tp)]) == 2
    finally:
        audit.chmod(0o755)
    captured = capsys.readouterr()
    assert "advanced" not in captured.out and "did not land" in captured.err
    assert D.sig.get_watermark("/p/w", str(tp), "dream") == 0


@pytest.mark.skipif(NO_CHMOD, reason="needs a non-root POSIX user for an unreadable file")
def test_an_unreadable_transcript_is_never_marked_reviewed(home, tmp_path, capsys):
    """The part reader answered ("", 0, 0, 0) for a transcript it could size but not open, and
    session-reviewed read that as "the whole stretch fits" and advanced the mark to the END -
    discharging every byte, and the owed nap with it, without one of them having been shown."""
    tp = _session(home, "/p/ur", tmp_path, '{"type":"user","message":{"content":"UNREAD"}}\n')
    tp.chmod(0o000)
    try:
        assert D.main(["session-review", "/p/ur"]) == 2
        review = capsys.readouterr()
        assert "NOTHING NEW" not in review.out and "unreadable" in review.err
    finally:
        tp.chmod(0o644)
    # A review that DID show it, so the bare mark targets this file; then it turns unreadable.
    assert D.main(["session-review", "/p/ur"]) == 0
    capsys.readouterr()
    tp.chmod(0o000)
    try:
        assert D.main(["session-reviewed", "/p/ur"]) == 2
        reviewed = capsys.readouterr()
        assert "advanced" not in reviewed.out and "unreadable" in reviewed.err
    finally:
        tp.chmod(0o644)
    assert D.sig.get_watermark("/p/ur", str(tp), "dream") == 0


def test_session_review_reads_its_parts_through_the_shared_reader(home, tmp_path):
    """One reader for the dream CLI and the state layer: the CLI kept its own copy of the chunked
    read, so a fix to one (the oldest-part cut, the offset bound) could miss the other."""
    assert not hasattr(D, "_unreviewed_part")
    tp = _session(home, "/p/sr", tmp_path, "a\nbb\nccc\n")
    part = D.sig.unreviewed_transcript_part("/p/sr", "dream", str(tp), max_bytes=6)
    assert (part.text, part.start, part.end, part.size) == ("a\nbb\n", 0, 5, 9)
    assert D.sig.unreviewed_transcript_text("/p/sr", "dream", str(tp), max_bytes=6) == ("a\nbb\n", 5)


@pytest.mark.skipif(NO_CHMOD, reason="needs a non-root POSIX user for a read-only dir")
def test_saw_promotable_reports_a_sighting_it_could_not_write(home, locked_audit, capsys):
    assert D.main(["saw-promotable", "s4", "/p/a"]) == 2
    assert D.sig.promotion_dwell("/p/a", "s4") == 0


@pytest.mark.skipif(NO_CHMOD, reason="needs a non-root POSIX user for a read-only file")
def test_promoted_reports_a_clear_it_could_not_write(home, capsys):
    D.main(["saw-promotable", "s3", "/p/a"])
    D.main(["saw-promotable", "s3", "/p/b"])
    store = D.sig.promotion_file()
    store.chmod(0o444)
    try:
        assert D.main(["promoted", "s3"]) == 2
    finally:
        store.chmod(0o644)
    capsys.readouterr()
    D.main(["should-promote", "s3"])
    assert capsys.readouterr().out.strip() == "promote", "the sightings really are still there"


# The state layer now RAISES a failed write (StateWriteError) instead of swallowing it; each verb
# must turn that into its exit 2, never a traceback. A directory where the store file belongs blocks
# the write on every platform, where the chmod variants above need a non-root POSIX user.

def _block_with_a_dir(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.mkdir()
    (path / "keep").write_text("x", encoding="utf-8")


def test_session_reviewed_exits_2_when_the_watermark_store_is_blocked(home, tmp_path, capsys):
    tp = _session(home, "/p/wb", tmp_path, '{"type":"user","message":{"content":"x"}}\n')
    _block_with_a_dir(D.sig.watermark_file("/p/wb"))
    assert D.main(["session-reviewed", "/p/wb", "--transcript", str(tp)]) == 2
    captured = capsys.readouterr()
    assert "advanced" not in captured.out and "did not land" in captured.err
    assert str(tp) in captured.err


def test_saw_promotable_exits_2_when_the_sighting_store_is_blocked(home, capsys):
    _block_with_a_dir(D.sig.promotion_file())
    assert D.main(["saw-promotable", "s5", "/p/a"]) == 2
    captured = capsys.readouterr()
    assert captured.out.strip() == "" and "did not land" in captured.err


def test_promoted_exits_2_when_the_sighting_store_is_blocked(home, capsys):
    _block_with_a_dir(D.sig.promotion_file())
    assert D.main(["promoted", "s5"]) == 2
    captured = capsys.readouterr()
    assert "cleared" not in captured.out and "did not land" in captured.err


def test_promoted_with_a_writable_store_clears_the_gate(home, capsys):
    """Control for the refusal above."""
    D.main(["saw-promotable", "s3", "/p/a"])
    D.main(["saw-promotable", "s3", "/p/b"])
    assert D.main(["promoted", "s3"]) == 0
    capsys.readouterr()
    D.main(["should-promote", "s3"])
    assert capsys.readouterr().out.strip() == "hold"


def test_session_reviewed_with_no_review_and_no_transcript_refuses(home, capsys):
    assert D.main(["session-reviewed", "/unknown/proj"]) == 2
    captured = capsys.readouterr()
    assert "advanced" not in captured.out and "no session-review" in captured.err


# ---- arguments: an unknown flag is refused, never taken as the project path ------------------

@pytest.mark.parametrize("argv", [["done", "--dry-run"], ["session-review", "--structured", "/p/y"],
                                  ["due", "/p/x", "extra"], ["saw-promotable", "s", "/p", "x"],
                                  ["should-promote"]])
def test_a_bad_argument_is_a_usage_error_and_changes_nothing(home, argv, capsys):
    assert D.main(argv) == 2
    captured = capsys.readouterr()
    assert "usage" in captured.err
    assert not list((home / ".claude").rglob("*.dream"))


def test_structured_only_is_still_accepted(home, tmp_path, capsys):
    _session(home, "/p/x", tmp_path, '{"type":"user","message":{"content":"RAWLINE"}}\n')
    assert D.main(["session-review", "--structured-only", "/p/x"]) == 0
    assert "RAWLINE" not in capsys.readouterr().out


@pytest.mark.parametrize("flag", ["-h", "--help"])
def test_help_lists_every_verb_and_exits_0(home, flag, capsys):
    assert D.main([flag]) == 0
    out = capsys.readouterr().out
    for verb in ("due", "done", "mode", "saw-promotable", "should-promote", "promoted",
                 "session-review", "session-reviewed", "--structured-only", "--kind",
                 "--dream", "--jev-skip"):
        assert verb in out


def test_a_cp1252_stdout_does_not_crash_on_a_non_ascii_transcript(home, tmp_path):
    tp = tmp_path / "u.jsonl"
    tp.write_text('{"type":"user","message":{"content":"done \u2705 → next"}}\n',
                  encoding="utf-8")
    D.sig.record_session_meta("/p/u", "sid-u", str(tp))
    env = dict(os.environ, PYTHONIOENCODING="cp1252")
    env.pop("PYTHONUTF8", None)
    r = subprocess.run([sys.executable, str(Path(D.__file__).resolve()), "session-review",
                        "/p/u"], capture_output=True, check=False, env=env)
    assert b"Traceback" not in r.stderr, r.stderr.decode("utf-8", "replace")
    assert r.returncode == 0


# ---- every unconsumed transcript of the project is offered, not only the owed or live one -----
# Seen 2026-09-22: a 2.9 MB predecessor that no nap flag named and that was not the live session
# was never offered by session-review, so nothing ever consolidated it.

def _native(proj, name, text, age=0):
    """A transcript in the project's native dir; `age` seconds older than now."""
    d = D.sig.memory_dir(proj).parent
    d.mkdir(parents=True, exist_ok=True)
    tp = d / name
    tp.write_bytes(text.encode("utf-8"))
    if age:
        t = tp.stat().st_mtime - age
        os.utime(tp, (t, t))
    return tp


def _live(proj, text):
    tp = _native(proj, "live.jsonl", text)
    D.sig.record_session_meta(proj, "live", str(tp))
    return tp


def test_session_review_offers_an_unconsumed_predecessor_no_flag_names(home, capsys):
    proj = "/p/pre"
    pred = _native(proj, "pred.jsonl", '{"type":"user","message":{"content":"OLD-LESSON"}}\n',
                   age=3600)
    _live(proj, '{"type":"user","message":{"content":"NEW-TURN"}}\n')
    assert D.main(["session-review", proj]) == 0
    out = capsys.readouterr().out
    assert "NEW-TURN" in out and "OLD-LESSON" not in out    # the live session is still the target
    assert "OTHER UNREVIEWED TRANSCRIPTS OF THIS PROJECT: 1" in out
    assert str(pred) in out and "%d bytes" % pred.stat().st_size in out
    assert "--transcript" in out                             # and how to read it


def test_a_consumed_predecessor_is_not_offered(home, capsys):
    """Control: one whose watermark reaches its end is done, and is not listed."""
    proj = "/p/pre2"
    pred = _native(proj, "pred.jsonl", '{"type":"user","message":{"content":"OLD"}}\n', age=3600)
    D.sig.set_watermark(proj, str(pred), "dream", pred.stat().st_size)
    _live(proj, '{"type":"user","message":{"content":"NEW"}}\n')
    assert D.main(["session-review", proj]) == 0
    out = capsys.readouterr().out
    assert "OTHER UNREVIEWED" not in out and str(pred) not in out


def test_the_offer_survives_a_consumed_live_session(home, capsys):
    """NOTHING NEW for the live session is not nothing new for the project."""
    proj = "/p/pre3"
    pred = _native(proj, "pred.jsonl", '{"type":"user","message":{"content":"OLD"}}\n', age=3600)
    _live(proj, '{"type":"user","message":{"content":"NEW"}}\n')
    D.main(["session-review", proj])
    D.main(["session-reviewed", proj])
    capsys.readouterr()
    # Exit 1 answers for the transcript reviewed; the offer of the others still prints.
    assert D.main(["session-review", proj]) == 1
    out = capsys.readouterr().out
    assert "NOTHING NEW" in out and str(pred) in out


def test_a_named_transcript_is_reviewed_and_marked(home, capsys):
    proj = "/p/pre4"
    pred = _native(proj, "pred.jsonl", '{"type":"user","message":{"content":"OLD-LESSON"}}\n',
                   age=3600)
    _live(proj, '{"type":"user","message":{"content":"NEW-TURN"}}\n')
    assert D.main(["session-review", proj, "--transcript", str(pred)]) == 0
    out = capsys.readouterr().out
    assert "OLD-LESSON" in out and "NEW-TURN" not in out
    assert "READING AN EARLIER SESSION" in out and "COMPACTED" not in out
    assert "session-reviewed %s --transcript %s" % (proj, pred) in out
    assert D.main(["session-reviewed", proj, "--transcript=%s" % pred]) == 0
    capsys.readouterr()
    assert D.sig.get_watermark(proj, str(pred), "dream") == pred.stat().st_size
    assert D.sig.get_watermark(proj, str(D.sig.resolve_transcript(proj)), "dream") == 0
    D.main(["session-review", proj])
    assert str(pred) not in capsys.readouterr().out          # consumed, so no longer offered


@pytest.mark.parametrize("verb", ["session-review", "session-reviewed"])
def test_a_named_transcript_that_does_not_exist_is_refused(home, tmp_path, verb, capsys):
    _live("/p/pre5", '{"type":"user","message":{"content":"x"}}\n')
    assert D.main([verb, "/p/pre5", "--transcript", str(tmp_path / "gone.jsonl")]) == 2
    captured = capsys.readouterr()
    assert "gone.jsonl" in captured.err and "advanced" not in captured.out


@pytest.mark.parametrize("argv", [["session-review", "/p/x", "--transcript"],
                                  ["due", "/p/x", "--transcript", "t.jsonl"]])
def test_transcript_needs_a_value_and_a_review_verb(home, argv, capsys):
    assert D.main(argv) == 2
    assert "usage" in capsys.readouterr().err


def test_the_offer_is_bounded_and_says_how_many_it_left_out(home, capsys):
    proj = "/p/pre6"
    for i in range(D.OFFER_LIMIT + 3):
        _native(proj, "old%02d.jsonl" % i, '{"type":"user","message":{"content":"o"}}\n',
                age=3600 + i)
    _live(proj, '{"type":"user","message":{"content":"NEW"}}\n')
    D.main(["session-review", proj])
    out = capsys.readouterr().out
    assert "OTHER UNREVIEWED TRANSCRIPTS OF THIS PROJECT: %d" % (D.OFFER_LIMIT + 3) in out
    assert "old00.jsonl" in out                              # newest first
    assert "and 3 more" in out
    assert "old%02d.jsonl" % (D.OFFER_LIMIT + 2) not in out


# ---- done --kind: a tree dream proves its Jev shadow ran, or says why not ---------------------
# The tree dream's Jev shadow step was prose a session could skip, and nothing noticed: one site
# was fed once in two weeks and another never. `done --kind tree` now runs the receipt first.

TREE_SITES = ("dream-firing", "dream-prune")
FAKE_UVX = (
    "import sys\n"
    "args = sys.argv[1:]\n"
    "args = args[2:] if args[:1] == ['--from'] else args\n"
    "sys.exit(0 if args[1:2] == ['check-key'] else 2)\n"
)
posix_only = pytest.mark.skipif(os.name == "nt", reason="the fake uvx is a POSIX shell wrapper")


@pytest.fixture
def shadow_on(home, tmp_path, monkeypatch):
    """Jev shadow switched on: the knobs set, and a uvx whose check-key finds a key."""
    (home / ".claude" / ".bitranox-memory.json").write_text(
        '{"classifier_backend": "jev", "classifier_skills": "shadow"}', encoding="utf-8")
    bindir = tmp_path / "bin"
    bindir.mkdir()
    script = bindir / "fake_uvx.py"
    script.write_text(FAKE_UVX, encoding="utf-8")
    wrapper = bindir / "uvx"
    wrapper.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n', encoding="utf-8")
    wrapper.chmod(0o755)
    monkeypatch.setenv("PATH", str(bindir) + os.pathsep + os.environ.get("PATH", ""))
    return home


def _shadow_rows(home, dream, sites):
    """Shadow records for `dream`, as `jev_shadow.py run --dream` logs them."""
    import datetime as _dt
    audit = home / ".claude" / "self-improve-audit"
    audit.mkdir(parents=True, exist_ok=True)
    month = _dt.datetime.now(_dt.UTC).strftime("%Y-%m")
    with open(audit / f"jev-skill-shadow-{month}.jsonl", "a", encoding="utf-8") as fh:
        for site in sites:
            fh.write('{"dream_id": "%s", "site": "%s", "item_id": "x"}\n' % (dream, site))


def _due(capsys, proj):
    capsys.readouterr()
    D.main(["due", proj])
    return capsys.readouterr().out.strip()


# ---- nap-decline: the user said not to run the owed nap ------------------------------------------

def test_nap_decline_records_who_declined_and_keeps_the_obligation(home, capsys):
    D.sig.mark_nap_owed("/p/x", session_id="sid-old")
    assert D.main(["nap-decline", "/p/x", "--by", "user"]) == 0
    assert "declined" in capsys.readouterr().out
    rec = D.sig.nap_owed_declined("/p/x")
    assert rec["by"] == "user" and rec["ts"] > 0
    assert D.sig.is_nap_owed("/p/x")


def test_nap_decline_with_nothing_owed_is_the_answer_no(home, capsys):
    assert D.main(["nap-decline", "/p/x", "--by", "user"]) == 1
    assert "no nap is owed" in capsys.readouterr().out
    assert not D.sig.is_nap_owed("/p/x")


def test_nap_decline_needs_by(home, capsys):
    D.sig.mark_nap_owed("/p/x")
    assert D.main(["nap-decline", "/p/x"]) == 2
    assert "nap-decline needs --by" in capsys.readouterr().err
    assert D.sig.nap_owed_declined("/p/x") == {}


def test_by_applies_to_nap_decline_only(home, capsys):
    assert D.main(["due", "/p/x", "--by", "user"]) == 2
    assert "--by applies to nap-decline only" in capsys.readouterr().err


@pytest.mark.skipif(NO_CHMOD, reason="needs a non-root POSIX user for a read-only dir")
def test_nap_decline_reports_a_record_it_could_not_write(home, capsys):
    D.sig.mark_nap_owed("/p/x")
    owed = D.sig.nap_owed_file("/p/x")
    owed.chmod(0o444)
    audit = owed.parent
    audit.chmod(0o555)
    try:
        assert D.main(["nap-decline", "/p/x", "--by", "user"]) == 2
    finally:
        audit.chmod(0o755)
        owed.chmod(0o644)
    captured = capsys.readouterr()
    assert "declined" not in captured.out and "error" in captured.err


def test_done_requires_a_kind(home, capsys):
    _mem()
    assert D.main(["done", "/p/x"]) == 2
    assert "done needs --kind" in capsys.readouterr().err
    assert _due(capsys, "/p/x") == "due"


def test_done_refuses_an_unknown_kind(home, capsys):
    assert D.main(["done", "/p/x", "--kind", "deep"]) == 2
    assert "--kind must be one of: nap, tree" in capsys.readouterr().err


def test_a_tree_dream_needs_its_dream_id(home, capsys):
    _mem()
    assert D.main(["done", "/p/x", "--kind", "tree"]) == 2
    assert "--kind tree needs --dream" in capsys.readouterr().err
    assert _due(capsys, "/p/x") == "due"


def test_a_nap_takes_no_jev_skip(home, capsys):
    assert D.main(["done", "/p/x", "--kind", "nap", "--jev-skip", "dream-prune=x"]) == 2
    assert "--dream and --jev-skip apply to --kind tree only" in capsys.readouterr().err


def test_a_tree_dream_with_shadow_off_is_marked_done(home, capsys):
    _mem()
    assert D.main(["done", "/p/x", "--kind", "tree", "--dream", "d1"]) == 0
    out = capsys.readouterr().out
    assert "dream marked done" in out
    assert "off" in out
    assert _due(capsys, "/p/x") == "not-due"


@posix_only
def test_a_tree_dream_that_fed_no_site_is_not_marked_done(shadow_on, capsys):
    _mem()
    assert D.main(["done", "/p/x", "--kind", "tree", "--dream", "d1"]) == 1
    err = capsys.readouterr().err
    for site in TREE_SITES:
        assert site in err
    assert _due(capsys, "/p/x") == "due"


@posix_only
def test_a_tree_dream_that_fed_or_skipped_every_site_is_marked_done(shadow_on, capsys):
    _mem()
    _shadow_rows(shadow_on, "d1", ["dream-prune"])
    _shadow_rows(shadow_on, "other-dream", ["dream-firing"])
    rc = D.main(["done", "/p/x", "--kind", "tree", "--dream", "d1",
                 "--jev-skip", "dream-firing=no hook was rewritten this dream"])
    assert rc == 0, capsys.readouterr().err
    assert _due(capsys, "/p/x") == "not-due"


@posix_only
def test_a_tree_dream_owes_no_rows_to_the_retired_placement_site(shadow_on, capsys):
    """dream-placement was retired under OPEN-WORK [96]; a dream that fed the two live sites is
    done without a dream-placement row or a --jev-skip for it."""
    assert "dream-placement" not in D.TREE_SITES
    _mem()
    _shadow_rows(shadow_on, "d2", ["dream-firing", "dream-prune"])
    assert D.main(["done", "/p/x", "--kind", "tree", "--dream", "d2"]) == 0, (
        capsys.readouterr().err)
    assert _due(capsys, "/p/x") == "not-due"


@posix_only
def test_another_dreams_rows_do_not_count(shadow_on, capsys):
    _mem()
    _shadow_rows(shadow_on, "old", TREE_SITES)
    assert D.main(["done", "/p/x", "--kind", "tree", "--dream", "new"]) == 1


# ---- which transcript a review reads, and which one its mark lands on -------------------------

_LINE = '{"type":"user","message":{"content":"%s"}}\n'


def _session_file(proj, sid, text):
    """A transcript where Claude Code keeps it: <config>/projects/<dashkey>/<session id>.jsonl."""
    d = D.sig.memory_dir(proj).parent
    d.mkdir(parents=True, exist_ok=True)
    f = d / (sid + ".jsonl")
    f.write_text(_LINE % text, encoding="utf-8")
    return f


def _register_live(home, sid):
    d = home / ".claude" / "sessions"
    d.mkdir(parents=True, exist_ok=True)
    (d / ("%d-%s.json" % (os.getpid(), sid))).write_text(
        '{"pid": %d, "sessionId": "%s"}' % (os.getpid(), sid), encoding="utf-8")


def test_review_reads_the_calling_sessions_own_transcript_not_the_peer_the_hook_recorded(
        home, capsys, monkeypatch):
    proj = "/p/shared"
    mine, peer = _session_file(proj, "sid-mine", "MY lesson"), _session_file(proj, "sid-peer", "PEER lesson")
    D.sig.record_session_meta(proj, "sid-peer", str(peer))
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "sid-mine")
    assert D.main(["session-review", proj]) == 0
    out = capsys.readouterr().out
    assert "MY lesson" in out and "PEER lesson" not in out
    assert out.splitlines()[0] == "== TRANSCRIPT SHOWN: %s (session sid-mine) ==" % mine
    assert D.main(["session-reviewed", proj]) == 0
    assert D.sig.get_watermark(proj, str(peer), "dream") == 0
    assert D.sig.get_watermark(proj, str(mine), "dream") == mine.stat().st_size


def test_without_a_session_id_a_review_warns_when_live_sessions_share_the_directory(
        home, tmp_path, capsys, monkeypatch):
    proj = "/p/shared"
    peer = _session_file(proj, "sid-a", "A")
    _session_file(proj, "sid-b", "B")
    _register_live(home, "sid-a")
    _register_live(home, "sid-b")
    D.sig.record_session_meta(proj, "sid-a", str(peer))
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)
    assert D.main(["session-review", proj]) == 0
    assert "may be a PEER's transcript" in capsys.readouterr().out


def test_with_a_session_id_a_review_does_not_warn_about_peers(home, capsys, monkeypatch):
    proj = "/p/shared"
    _session_file(proj, "sid-a", "A")
    _session_file(proj, "sid-b", "B")
    _register_live(home, "sid-a")
    _register_live(home, "sid-b")
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "sid-a")
    assert D.main(["session-review", proj]) == 0
    assert "PEER's transcript" not in capsys.readouterr().out


def test_mark_lands_on_the_transcript_the_review_showed_after_the_owed_flag_moved(
        home, tmp_path, capsys, monkeypatch):
    # The owed transcript resolved at review time can differ at mark time; a re-resolve marked a
    # file nobody had read and left the one that was read open.
    proj = "/p/x"
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)
    old = tmp_path / "compacted.jsonl"
    old.write_text(_LINE % "the OLD lesson", encoding="utf-8")
    live = _session(home, proj, tmp_path, _LINE % "the NEW turn")
    D.sig.mark_nap_owed(proj, session_id="sid-old", transcript_path=str(old))
    assert D.main(["session-review", proj]) == 0
    capsys.readouterr()
    D.sig.clear_nap_owed(proj)
    assert D.main(["session-reviewed", proj]) == 0
    assert D.sig.get_watermark(proj, str(old), "dream") == old.stat().st_size
    assert D.sig.get_watermark(proj, str(live), "dream") == 0


def test_mark_stops_where_the_review_stopped_when_the_live_file_grew(home, tmp_path, capsys,
                                                                     monkeypatch):
    proj = "/p/x"
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)
    tp = _session(home, proj, tmp_path, _LINE % "seen")
    assert D.main(["session-review", proj]) == 0
    shown = tp.stat().st_size
    with open(tp, "a", encoding="utf-8") as fh:
        fh.write(_LINE % "written after the review")
    assert D.main(["session-reviewed", proj]) == 0
    assert D.sig.get_watermark(proj, str(tp), "dream") == shown


def test_a_second_mark_with_no_review_between_marks_nothing(home, tmp_path, capsys, monkeypatch):
    proj = "/p/x"
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)
    tp = _session(home, proj, tmp_path, _LINE % "seen")
    assert D.main(["session-review", proj]) == 0
    assert D.main(["session-reviewed", proj]) == 0
    shown = tp.stat().st_size
    with open(tp, "a", encoding="utf-8") as fh:
        fh.write(_LINE % "unread")
    capsys.readouterr()
    assert D.main(["session-reviewed", proj]) == 0
    assert "nothing marked" in capsys.readouterr().out
    assert D.sig.get_watermark(proj, str(tp), "dream") == shown


def test_to_rewinds_a_mark_and_the_stretch_is_served_again(home, tmp_path, capsys, monkeypatch):
    proj = "/p/x"
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)
    tp = _session(home, proj, tmp_path, _LINE % "seen")
    D.sig.set_watermark(proj, str(tp), "dream", tp.stat().st_size)
    assert D.main(["session-reviewed", proj, "--transcript", str(tp), "--to", "0"]) == 0
    assert D.sig.get_watermark(proj, str(tp), "dream") == 0
    capsys.readouterr()
    assert D.main(["session-review", proj]) == 0
    assert "seen" in capsys.readouterr().out


def test_to_refuses_to_move_a_mark_forward(home, tmp_path, capsys):
    tp = _session(home, "/p/x", tmp_path, _LINE % "seen")
    assert D.main(["session-reviewed", "/p/x", "--transcript", str(tp), "--to", "5"]) == 2
    assert D.sig.get_watermark("/p/x", str(tp), "dream") == 0


@pytest.mark.parametrize("args", [["session-review", "/p/x", "--to", "5"],
                                  ["session-reviewed", "/p/x", "--to", "5"],
                                  ["session-reviewed", "/p/x", "--transcript", "/f", "--to", "-1"],
                                  ["session-reviewed", "/p/x", "--transcript", "/f", "--to", "x"]])
def test_to_is_refused_outside_a_named_mark(home, args, capsys):
    assert D.main(args) == 2


def test_an_owed_transcript_of_a_live_peer_is_left_to_that_peer(home, tmp_path, monkeypatch):
    proj = "/p/shared"
    mine, peer = _session_file(proj, "sid-mine", "MINE"), _session_file(proj, "sid-peer", "PEER")
    D.sig.mark_nap_owed(proj, session_id="sid-peer", transcript_path=str(peer))
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "sid-mine")
    assert D._review_target(proj) == str(peer)              # no registry entry: not known to be live
    _register_live(home, "sid-peer")
    assert D._review_target(proj) == str(mine)


def test_the_closing_line_ends_on_the_command(home, tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)
    _session(home, "/p/x", tmp_path, _LINE % "seen")
    D.main(["session-review", "--prose", "/p/x"])
    assert capsys.readouterr().out.rstrip().endswith("session-reviewed /p/x --prose")


# ---- a bare mark with no review of its own never lands on another session's transcript --------

def test_a_bare_mark_with_no_review_here_refuses_and_leaves_a_peer_unmarked(
        home, capsys, monkeypatch):
    """Measured: run from a cwd where this session never ran session-review, the bare mark found no
    record of a review, fell back to the newest transcript of the project's native dir - another
    session's, weeks old - and advanced its watermark to the end with a success line."""
    proj = "/p/elsewhere"
    peer = _session_file(proj, "sid-peer", "PEER lesson nobody read")
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "sid-mine")
    assert D.main(["session-reviewed", proj]) == 2
    captured = capsys.readouterr()
    assert "advanced" not in captured.out
    assert "no session-review" in captured.err and "--transcript" in captured.err
    assert D.sig.get_watermark(proj, str(peer), "dream") == 0


def test_a_bare_mark_whose_reviewed_transcript_vanished_refuses(home, tmp_path, capsys,
                                                                  monkeypatch):
    proj = "/p/x"
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)
    shown = _session(home, proj, tmp_path, _LINE % "seen")
    assert D.main(["session-review", proj]) == 0
    shown.unlink()
    other = _session_file(proj, "sid-other", "never shown")
    capsys.readouterr()
    assert D.main(["session-reviewed", proj]) == 2
    assert str(shown) in capsys.readouterr().err
    assert D.sig.get_watermark(proj, str(other), "dream") == 0


def test_the_success_line_names_the_mark_it_moved_from(home, tmp_path, capsys, monkeypatch):
    """A mis-aimed mark is undone with --to; without the old offset printed it can only be rewound
    to 0, which re-serves stretches that were really read."""
    proj = "/p/x"
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)
    tp = _session(home, proj, tmp_path, _LINE % "first")
    first = tp.stat().st_size
    D.sig.set_watermark(proj, str(tp), "dream", first)
    with open(tp, "a", encoding="utf-8") as fh:
        fh.write(_LINE % "second")
    assert D.main(["session-review", proj]) == 0
    capsys.readouterr()
    assert D.main(["session-reviewed", proj]) == 0
    assert ("review watermark advanced from %d to %d for %s"
            % (first, tp.stat().st_size, tp)) in capsys.readouterr().out


# ---- due names a recent tree dream of the same tree ----------------------------------------------
# The word answers only "is one due". A second dream started hours after another session's, saw
# `not-due`, and re-checked what that one had just settled.

def _knowledge_tree(root):
    """An anchor dir with its central store, and a project below it."""
    (root / ".claude-memory" / "facts").mkdir(parents=True)
    (root / "CLAUDE.md").write_text("x\n", encoding="utf-8")
    proj = root / "proj"
    proj.mkdir()
    return proj


def _backup(home, name, anchor=None):
    made = home / ".claude" / "self-improve-audit" / "backups" / name
    made.mkdir(parents=True)
    if anchor is not None:
        (made / "manifest.json").write_text(json.dumps({"anchor": str(anchor)}), encoding="utf-8")
    return made


def _ago(**delta):
    return (datetime.now() - timedelta(**delta)).strftime("%Y%m%d-%H%M")


def _due_err(proj, capsys):
    """stderr of `due`, once stdout and the exit code are seen to be the plain answer."""
    assert D.main(["due", str(proj)]) == 1
    captured = capsys.readouterr()
    assert captured.out == "not-due\n"
    return captured.err


def test_due_names_the_newest_tree_dream_and_its_age_on_stderr(home, tmp_path, capsys):
    root = tmp_path / "notes"
    proj = _knowledge_tree(root)
    _backup(home, "tree-notes-" + _ago(days=2), root)
    newest = _backup(home, "tree-notes-" + _ago(hours=3), root)
    err = _due_err(proj, capsys)
    assert str(newest) in err and "3 h ago" in err
    assert err.count("tree-notes-") == 1


@pytest.mark.parametrize("name", [
    "tree-notes-OLD",                    # filled in below: eight days ago
    "tree-notes-FUTURE",                 # filled in below: tomorrow
    "tree-notes-extra-NOW", "nap-notes-NOW", "crosstree-notes-NOW", "tree-NOW",
    "tree-notes-20261399-9999", "tree-notes-NOW-copy", "tree-other-NOW",
])
def test_due_stays_silent_about_anything_that_is_no_recent_dream_of_this_tree(home, tmp_path, capsys, name):
    proj = _knowledge_tree(tmp_path / "notes")
    for word, stamp in (("OLD", _ago(days=8)), ("FUTURE", _ago(days=-1)), ("NOW", _ago(hours=1))):
        name = name.replace(word, stamp)
    _backup(home, name)
    assert _due_err(proj, capsys) == ""


def test_due_does_not_name_a_dream_of_another_tree_with_the_same_dir_name(home, tmp_path, capsys):
    proj = _knowledge_tree(tmp_path / "a" / "notes")
    _backup(home, "tree-notes-" + _ago(hours=1), tmp_path / "b" / "notes")
    ours = _backup(home, "tree-notes-" + _ago(hours=5), tmp_path / "a" / "notes")
    assert str(ours) in _due_err(proj, capsys)


@pytest.mark.parametrize("manifest", [None, "{broken", "[]", '{"anchor": 5}'])
def test_due_still_names_a_backup_whose_manifest_says_nothing(home, tmp_path, capsys, manifest):
    proj = _knowledge_tree(tmp_path / "notes")
    made = _backup(home, "tree-notes-" + _ago(minutes=5))
    if manifest is not None:
        (made / "manifest.json").write_text(manifest, encoding="utf-8")
    assert str(made) in _due_err(proj, capsys)


def test_due_with_an_anchor_name_that_reads_as_a_pattern(home, tmp_path, capsys):
    proj = _knowledge_tree(tmp_path / "n.t[1]+")
    _backup(home, "tree-nXt1-" + _ago(hours=1))
    assert _due_err(proj, capsys) == ""
    made = _backup(home, "tree-n.t[1]+-" + _ago(hours=1))
    assert str(made) in _due_err(proj, capsys)


def test_due_without_a_tree_or_a_backups_dir_says_only_the_word(home, tmp_path, capsys):
    assert _due_err(_knowledge_tree(tmp_path / "notes"), capsys) == ""
    assert _due_err("/p/x", capsys) == ""


def test_due_keeps_its_answer_yes_beside_the_line(home, tmp_path, capsys):
    root = tmp_path / "notes"
    proj = _knowledge_tree(root)
    _mem(str(proj))
    _backup(home, "tree-notes-" + _ago(days=3), root)
    assert D.main(["due", str(proj)]) == 0
    captured = capsys.readouterr()
    assert captured.out == "due\n" and "3 days ago" in captured.err
