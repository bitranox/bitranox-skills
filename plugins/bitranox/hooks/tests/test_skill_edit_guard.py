"""Tests for skill-edit-guard.py: deny a SKILL.md edit (exit 2), allow else, env opt-out, fail-open."""

import io
import json
import shlex
import subprocess
import sys
import types

import pytest

import skill_decisions as SD
import skill_edit_guard as G


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    # isolate HOME so a REAL session receipt on the dev machine cannot flip deny tests to allow
    h = tmp_path / "home"
    (h / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(h))
    monkeypatch.setenv("USERPROFILE", str(h))
    return h


def _ev(tool, path):
    return {"tool_name": tool, "tool_input": {"file_path": path}}


def test_deny_reason_on_skill_md_edit():
    reason = G.decide(_ev("Edit", "/repo/plugins/bitranox/skills/foo/SKILL.md"), {})
    assert reason and "meta-skill-writer" in reason


def test_deny_on_write_and_multiedit_and_relative_path():
    assert G.decide(_ev("Write", "/x/skills/bar/SKILL.md"), {})
    assert G.decide(_ev("MultiEdit", "skills/baz/SKILL.md"), {})              # relative path still matches


def test_allow_non_skill_files():
    assert G.decide(_ev("Edit", "/x/skills/foo/README.md"), {}) is None       # not SKILL.md
    assert G.decide(_ev("Edit", "/x/notskills/foo/SKILL.md"), {}) is None     # "skills" not a path seg
    assert G.decide(_ev("Edit", "/x/src/SKILL.md"), {}) is None               # no /skills/<name>/


def test_allow_non_edit_tools():
    assert G.decide(_ev("Bash", "/x/skills/foo/SKILL.md"), {}) is None
    assert G.decide({"tool_name": "Read", "tool_input": {"file_path": "/x/skills/foo/SKILL.md"}}, {}) is None


def test_env_bypass_allows_silently():
    assert G.decide(_ev("Edit", "/x/skills/foo/SKILL.md"), {"BITRANOX_SKILL_WRITER": "1"}) is None


def test_missing_tool_input_is_allowed():
    assert G.decide({"tool_name": "Edit"}, {}) is None


def test_main_blocks_with_exit_2_and_stderr(monkeypatch, capsys):
    import io
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(_ev("Edit", "/x/skills/foo/SKILL.md"))))
    monkeypatch.delenv("BITRANOX_SKILL_WRITER", raising=False)
    assert G.main() == 2                              # non-zero blocks the tool call
    assert "SKILL-EDIT GUARD" in capsys.readouterr().err


def test_main_allows_when_env_set(monkeypatch, capsys):
    import io
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(_ev("Edit", "/x/skills/foo/SKILL.md"))))
    monkeypatch.setenv("BITRANOX_SKILL_WRITER", "1")
    assert G.main() == 0
    assert capsys.readouterr().err == ""


def test_main_fail_open_on_bad_stdin(monkeypatch, capsys):
    import io
    monkeypatch.setattr("sys.stdin", io.StringIO("not json"))
    assert G.main() == 0                              # allow, never wedge
    assert capsys.readouterr().err == ""


# --- finding 5 from the 2026-08-28 script-wave audit of this hook -------------------------------

@pytest.mark.parametrize("path", [
    "/repo/plugins/bitranox/skills/demo/./SKILL.md",
    "/repo/plugins/bitranox/skills/demo/././SKILL.md",
    "/repo/plugins/bitranox/skills/./demo/SKILL.md",
    "/repo/plugins/bitranox/skills/demo/../demo/SKILL.md",
    "/repo/plugins/bitranox//skills/demo/SKILL.md",
])
def test_an_uncanonical_spelling_of_a_skill_md_still_denies(path):
    """The regex is tail-anchored, so an interior `/./` right before SKILL.md left it unmatched
    and the edit went through unguarded. `./` at the front and `..` earlier in the path happen to
    survive the tail anchor, which is why the first spellings anyone tries look safe."""
    assert G.decide({"tool_name": "Edit", "tool_input": {"file_path": path}}, {}) is not None


def test_the_canonical_path_still_denies():
    """Control: the case the guard was built for, beside the widening."""
    assert G.decide({"tool_name": "Edit",
                     "tool_input": {"file_path": "/repo/skills/demo/SKILL.md"}}, {}) is not None


@pytest.mark.parametrize("path", [
    "/repo/skills/demo/README.md",
    "/repo/skills/demo/scripts/SKILL.md.bak",
    "/repo/docs/SKILL.md",
    "/repo/skills/demo/nested/SKILL.md",
])
def test_a_path_that_is_not_a_skill_md_still_passes(path):
    """The direction the canonicalisation must NOT reach: normalising a path must not turn a
    non-SKILL.md into one. `skills/<name>/SKILL.md` is exactly one directory deep by design."""
    assert G.decide({"tool_name": "Edit", "tool_input": {"file_path": path}}, {}) is None


# --- rank 10 re-adjudication: case variants, NotebookEdit, the deny fall-through, backslashes ---

@pytest.mark.parametrize("path", [
    "/repo/Skills/foo/SKILL.md",
    "/repo/skills/foo/skill.md",
    "/repo/SKILLS/foo/Skill.Md",
])
def test_a_case_variant_of_a_skill_md_still_denies(path):
    """On macOS and Windows the filesystem ignores case, so these strings open the real SKILL.md.
    A case-sensitive match let every one of them through unguarded."""
    assert G.decide(_ev("Edit", path), {}) is not None


@pytest.mark.parametrize("path", [
    "/repo/Skills/foo/README.md",
    "/repo/notSkills/foo/skill.md",
    "/repo/Skills/foo/nested/skill.md",
])
def test_ignoring_case_does_not_widen_the_match_to_other_files(path):
    """Control: only the letter case is relaxed; the segment structure still decides."""
    assert G.decide(_ev("Edit", path), {}) is None


def _run_main(monkeypatch, capsys, event):
    import io
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(event)))
    monkeypatch.delenv("BITRANOX_SKILL_WRITER", raising=False)
    rc = G.main()
    return rc, capsys.readouterr().err


def test_notebookedit_names_its_target_in_notebook_path_and_is_denied(monkeypatch, capsys):
    """NotebookEdit sends `notebook_path`, not `file_path`. Reading only `file_path` made the
    registered NotebookEdit matcher unable to produce a decision at all."""
    rc, err = _run_main(monkeypatch, capsys, {
        "session_id": "S", "tool_name": "NotebookEdit",
        "tool_input": {"notebook_path": "/repo/skills/foo/SKILL.md", "new_source": "x"}})
    assert rc == 2
    assert "SKILL-EDIT GUARD" in err


def test_notebookedit_on_an_ordinary_notebook_is_allowed(monkeypatch, capsys):
    """Control: reading `notebook_path` must not turn every notebook edit into a denial."""
    rc, err = _run_main(monkeypatch, capsys, {
        "session_id": "S", "tool_name": "NotebookEdit",
        "tool_input": {"notebook_path": "/repo/notebooks/Quickstart.ipynb", "new_source": "x"}})
    assert (rc, err) == (0, "")


def test_edit_with_file_path_is_still_denied(monkeypatch, capsys):
    """Control: the `file_path` spelling keeps its answer beside the `notebook_path` fallback."""
    rc, _err = _run_main(monkeypatch, capsys, {
        "session_id": "S", "tool_name": "Edit",
        "tool_input": {"file_path": "/repo/skills/foo/SKILL.md"}})
    assert rc == 2


class _ReceiptStub:
    """Stands in for skill_receipt at the guard's call-time import, the one seam it has."""

    def __init__(self, outcome):
        self.outcome = outcome
        self.calls = 0

    def is_fresh(self, skill, session_id=None):
        self.calls += 1
        if isinstance(self.outcome, BaseException):
            raise self.outcome
        return self.outcome


def test_a_receipt_store_that_raises_falls_through_to_deny(monkeypatch):
    """Fail CLOSED on the receipt: an error while asking the store is not a receipt. Allowing
    there would let any broken store disarm the guard."""
    stub = _ReceiptStub(OSError("receipt store unreadable"))
    monkeypatch.setitem(sys.modules, "skill_receipt", stub)
    assert G.decide({"session_id": "S", **_ev("Edit", "/repo/skills/foo/SKILL.md")}, {}) is not None
    assert stub.calls == 1, "the stub was never consulted, so this test proved nothing"


def test_a_fresh_receipt_from_the_same_seam_allows(monkeypatch, tmp_path):
    """Liveness pair for the test above: the same stub answering True must allow, which proves
    the stub really replaces the store rather than being bypassed. The transcript records the
    skill loading, the guard's second condition (see the [310] tests below)."""
    stub = _ReceiptStub(True)
    monkeypatch.setitem(sys.modules, "skill_receipt", stub)
    main = _session(tmp_path, [_load_record(_CACHE + "meta-skill-writer")])
    assert G.decide(_edit(main), {}) is None
    assert stub.calls == 1


@pytest.mark.parametrize("path", [
    r"C:\repo\skills\foo\SKILL.md",
    r"C:\repo\plugins\bitranox\skills\foo\.\SKILL.md",
    r"C:\repo\skills/foo\SKILL.md",
])
def test_a_windows_backslash_path_to_a_skill_md_denies(path):
    """Windows sends backslash separators even under Git Bash; the `/`-anchored regex never
    matches them unless they are normalised first."""
    assert G.decide(_ev("Edit", path), {}) is not None


def test_a_windows_backslash_path_to_another_file_is_allowed():
    """Control: normalising separators must not make a non-SKILL.md match."""
    assert G.decide(_ev("Edit", r"C:\repo\skills\foo\README.md"), {}) is None


# --- [310]: a receipt proves only that SOMEBODY in the session ran `start` ------------------------
#
# Probed on Claude Code 2.1.295: inside a subagent the PreToolUse event carries the MAIN session's
# `session_id` and `transcript_path` plus `agent_id`, and the subagent's Bash sees the parent's
# CLAUDE_CODE_SESSION_ID. So a subagent that ran `skill_receipt.py start meta-skill-writer` without
# loading the skill armed the receipt for itself AND every sibling. Loading a skill makes the
# harness write an isMeta user record "Base directory for this skill: <dir>" into the LOADING
# agent's own transcript (a subagent's lives at <session>/subagents/agent-<id>.jsonl). The guard
# now requires that record too.

_CACHE = "/home/u/.claude/plugins/cache/bitranox-skills/bitranox/8.10.0/skills/"


def _load_record(skill_dir, *, is_meta=True, as_list=True):
    text = "Base directory for this skill: %s\n\n# Writing Skills\n" % skill_dir
    content = [{"type": "text", "text": text}] if as_list else text
    record = {"type": "user", "message": {"role": "user", "content": content},
              "sourceToolUseID": "toolu_x", "timestamp": "2026-10-09T13:21:00.000Z"}
    if is_meta:
        record["isMeta"] = True
    return record


def _session(tmp_path, main_records=(), agent=None, agent_records=(), workflow=None):
    """A session laid out as Claude Code writes it; returns the main transcript path.

    A Workflow agent's file sits one level deeper, under subagents/workflows/<wf_id>/.
    """
    main = tmp_path / "proj" / "S.jsonl"
    main.parent.mkdir(parents=True, exist_ok=True)
    main.write_text("".join(json.dumps(r) + "\n" for r in main_records), encoding="utf-8")
    if agent is not None:
        agents = main.with_suffix("") / "subagents"
        if workflow is not None:
            agents = agents / "workflows" / workflow
        sub = agents / ("agent-%s.jsonl" % agent)
        sub.parent.mkdir(parents=True, exist_ok=True)
        sub.write_text("".join(json.dumps(r) + "\n" for r in agent_records), encoding="utf-8")
    return main


def _edit(transcript, agent=None):
    event = {"session_id": "S", "transcript_path": str(transcript) if transcript else None,
             **_ev("Edit", "/repo/skills/foo/SKILL.md")}
    if agent is not None:
        event["agent_id"] = agent
        event["agent_type"] = "general-purpose"
    return event


@pytest.fixture
def armed(monkeypatch):
    """A fresh receipt for this session, so every test below varies only the transcript evidence."""
    stub = _ReceiptStub(True)
    monkeypatch.setitem(sys.modules, "skill_receipt", stub)
    return stub


def test_a_receipt_plus_the_skill_loaded_in_this_agent_allows(tmp_path, armed):
    main = _session(tmp_path, [_load_record(_CACHE + "meta-skill-writer")])
    assert G.decide(_edit(main), {}) is None
    assert armed.calls == 1


def test_a_receipt_without_the_skill_ever_loaded_denies(tmp_path, armed):
    """The [310] hole in the main agent: `start` run by hand, the skill never loaded."""
    main = _session(tmp_path, [{"type": "user", "message": {"content": "edit the skill"}}])
    reason = G.decide(_edit(main), {})
    assert reason is not None and "loaded" in reason


def test_a_subagent_cannot_ride_the_parents_load(tmp_path, armed):
    """The case [310] was filed for: the PARENT loaded the skill, the subagent edits. The event
    names the main transcript, so reading it would answer for the wrong agent."""
    main = _session(tmp_path, [_load_record(_CACHE + "meta-skill-writer")],
                    agent="a176a72d1e8646ccc", agent_records=[{"type": "user", "message": {"content": "go"}}])
    assert G.decide(_edit(main, agent="a176a72d1e8646ccc"), {}) is not None


def test_a_subagent_that_loaded_the_skill_itself_allows(tmp_path, armed):
    """Liveness pair: the same layout with the record in the SUBAGENT's own file must allow."""
    main = _session(tmp_path, [], agent="a176a72d1e8646ccc",
                    agent_records=[_load_record(_CACHE + "meta-skill-writer")])
    assert G.decide(_edit(main, agent="a176a72d1e8646ccc"), {}) is None


def test_a_workflow_agent_that_loaded_the_skill_itself_allows(tmp_path, armed):
    """A Workflow agent's transcript is under subagents/workflows/<wf_id>/; looking only in
    subagents/ refused every SKILL.md edit of a 26-agent fan-out that had loaded the skill."""
    main = _session(tmp_path, [], agent="a0a803103acf6811b", workflow="wf_928ebb87-156",
                    agent_records=[_load_record(_CACHE + "meta-skill-writer")])
    assert G.decide(_edit(main, agent="a0a803103acf6811b"), {}) is None


def test_a_workflow_agent_cannot_ride_the_parents_load(tmp_path, armed):
    main = _session(tmp_path, [_load_record(_CACHE + "meta-skill-writer")],
                    agent="a0a803103acf6811b", workflow="wf_928ebb87-156",
                    agent_records=[{"type": "user", "message": {"content": "go"}}])
    assert G.decide(_edit(main, agent="a0a803103acf6811b"), {}) is not None


def _reload_record(command, skill_dir, **kw):
    """A load as the harness records it once the skill's text is already in the conversation."""
    record = _load_record(skill_dir, **kw)
    block = record["message"]["content"][0]
    block["text"] = ("(Reload of /%s: nothing was run. Below is the text loaded earlier in this "
                     "conversation. Do not repeat finished steps.)\n\n%s" % (command, block["text"]))
    return record


@pytest.mark.parametrize("command", ["bitranox:meta-skill-writer", "meta-skill-writer"])
def test_a_skill_reloaded_after_a_compaction_counts_as_loaded(tmp_path, armed, command):
    main = _session(tmp_path, [_reload_record(command, _CACHE + "meta-skill-writer")])
    assert G.decide(_edit(main), {}) is None


def test_a_reload_is_held_to_the_same_evidence_as_a_load(tmp_path, armed):
    """Another skill's reload, one a person typed, and a load line quoted in a skill's own text."""
    quoting = _reload_record("bitranox:docs-md-table-formatting", _CACHE + "docs-md-table-formatting")
    quoting["message"]["content"][0]["text"] += (
        "\n\nBase directory for this skill: " + _CACHE + "meta-skill-writer\n")
    typed = _reload_record("bitranox:meta-skill-writer", _CACHE + "meta-skill-writer", is_meta=False)
    headless = _reload_record("bitranox:meta-skill-writer", _CACHE + "meta-skill-writer")
    headless["message"]["content"][0]["text"] = "(Reload of /bitranox:meta-skill-writer: cut"
    for record in (quoting, typed, headless):
        assert G.decide(_edit(_session(tmp_path, [record])), {}) is not None


def test_a_typed_message_quoting_the_load_line_is_not_evidence(tmp_path, armed):
    """Only the harness writes isMeta; a person pasting the line must not open the guard."""
    main = _session(tmp_path, [_load_record(_CACHE + "meta-skill-writer", is_meta=False)])
    assert G.decide(_edit(main), {}) is not None


def test_another_skill_loaded_is_not_evidence(tmp_path, armed):
    main = _session(tmp_path, [_load_record(_CACHE + "docs-md-table-formatting"),
                               _load_record(_CACHE + "meta-skill-writer-notes")])
    assert G.decide(_edit(main), {}) is not None


@pytest.mark.parametrize("skill_dir", [
    _CACHE + "meta-skill-writer/",
    r"C:\Users\u\.claude\plugins\cache\bitranox-skills\bitranox\8.10.0\skills\meta-skill-writer",
])
def test_a_trailing_slash_or_windows_load_path_still_counts(tmp_path, armed, skill_dir):
    main = _session(tmp_path, [_load_record(skill_dir)])
    assert G.decide(_edit(main), {}) is None


def test_the_string_content_shape_still_counts(tmp_path, armed):
    """Older transcripts store a user message's content as a bare string."""
    main = _session(tmp_path, [_load_record(_CACHE + "meta-skill-writer", as_list=False)])
    assert G.decide(_edit(main), {}) is None


def test_a_corrupt_line_is_skipped_not_fatal(tmp_path, armed):
    main = _session(tmp_path, [_load_record(_CACHE + "meta-skill-writer")])
    main.write_text('{"truncated meta-skill-writer Base directory for this skill:\n'
                    + main.read_text(encoding="utf-8"), encoding="utf-8")
    assert G.decide(_edit(main), {}) is None


@pytest.mark.parametrize("transcript", [None, "missing"])
def test_no_readable_transcript_fails_closed(tmp_path, armed, transcript):
    """Evidence that cannot be read is no evidence: same direction as an unreadable receipt."""
    path = tmp_path / "nowhere.jsonl" if transcript else None
    assert G.decide(_edit(path), {}) is not None


@pytest.mark.parametrize("agent", ["../S", "a/b", "", "a\\b"])
def test_an_agent_id_that_is_not_a_plain_name_fails_closed(tmp_path, armed, agent):
    """agent_id becomes a path segment; one that could leave subagents/ is refused, and an empty
    one must not silently fall back to the MAIN transcript's evidence."""
    main = _session(tmp_path, [_load_record(_CACHE + "meta-skill-writer")])
    event = _edit(main)
    event["agent_id"] = agent
    assert G.decide(event, {}) is not None


def test_a_stale_receipt_still_denies_even_with_the_skill_loaded(tmp_path, monkeypatch):
    """The transcript is an ADDITIONAL condition: it never stands in for the receipt, whose
    `end` is how a finished procedure disarms the guard."""
    stub = _ReceiptStub(False)
    monkeypatch.setitem(sys.modules, "skill_receipt", stub)
    main = _session(tmp_path, [_load_record(_CACHE + "meta-skill-writer")])
    assert G.decide(_edit(main), {}) is not None


def test_end_to_end_with_the_real_receipt_store(tmp_path, monkeypatch, capsys, home):
    """No stub: the real skill_receipt module and the guard's main(), both arms."""
    import io
    import skill_receipt
    monkeypatch.setitem(sys.modules, "skill_receipt", skill_receipt)
    skill_receipt.start("meta-skill-writer", session_id="S")
    loaded = _session(tmp_path / "a", [_load_record(_CACHE + "meta-skill-writer")])
    bare = _session(tmp_path / "b", [])
    monkeypatch.delenv("BITRANOX_SKILL_WRITER", raising=False)
    results = []
    for path in (loaded, bare):
        monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(_edit(path))))
        results.append(G.main())
    assert results == [0, 2]
    assert "SKILL-EDIT GUARD" in capsys.readouterr().err


# --- the decisions brief: a skill's declined decisions, handed over once before its first edit ----
#
# Runs only AFTER the receipt and load checks pass. The session-state flag lives under the
# autouse `home` fixture's HOME, so a real ~/.claude never decides a test.


def _skill_with_rejection(tmp_path, name="foo"):
    skill = tmp_path / "repo" / "skills" / name
    (skill / ".skillwriter").mkdir(parents=True)
    (skill / "SKILL.md").write_text("text\n", encoding="utf-8")
    entry = {"v": 1, "date": "2026-11-05", "kind": "rejected", "topic": "per-project-env",
             "decision": "Install per project.", "why": "Two projects cannot share it.",
             "evidence": {"tier": "measured", "text": "x"}, "reopen_if": "bmk changes.",
             "anchors": [], "supersedes": [], "refs": [], "origin": "authored"}
    entry["id"] = SD.entry_id(entry)
    SD.ledger_path(skill).write_text(json.dumps(entry) + "\n", encoding="utf-8")
    return skill / "SKILL.md"


def _brief_edit(transcript, path):
    return {"session_id": "S", "transcript_path": str(transcript), "tool_name": "Edit",
            "tool_input": {"file_path": str(path)}}


def _show_record(skill):
    return {"type": "assistant", "message": {"content": [
        {"type": "tool_use", "id": "toolu_s", "name": "Bash",
         "input": {"command": "python3 /p/hooks/skill_decisions.py show %s --kind rejected,removed --full"
                   % skill}}]}}


def test_the_first_edit_is_refused_once_with_the_declined_decisions(tmp_path, armed):
    path = _skill_with_rejection(tmp_path)
    main = _session(tmp_path, [_load_record(_CACHE + "meta-skill-writer")])
    reason = G.decide(_brief_edit(main, path), {})
    assert reason is not None and "Two projects cannot share it." in reason
    assert "re-send" in reason
    assert G.decide(_brief_edit(main, path), {}) is None


def _twin_layout(tmp_path):
    """A `public/` tree: the marketplace copy coding-python-gitignore holds a rejection, its
    tool-repo twin python-gitignore (as `mirrored_skills` names it) holds no ledger."""
    public = tmp_path / "public"
    market = public / "KI" / "bitranox-skills" / "plugins" / "bitranox"
    _skill_with_rejection(tmp_path, "coding-python-gitignore")
    market.mkdir(parents=True)
    (tmp_path / "repo" / "skills").rename(market / "skills")
    twin = public / "libs" / "igittigitt" / "skills" / "python-gitignore" / "SKILL.md"
    twin.parent.mkdir(parents=True)
    twin.write_text("text\n", encoding="utf-8")
    return market / "skills" / "coding-python-gitignore", twin


def test_an_edit_of_a_tool_repo_twin_gets_the_marketplace_copys_brief(tmp_path, armed):
    """[95]: the twin has no ledger, so its edit used to pass with nobody shown the rejection."""
    market, twin = _twin_layout(tmp_path)
    assert not SD.ledger_path(twin.parent).exists()
    main = _session(tmp_path, [_load_record(_CACHE + "meta-skill-writer")])
    reason = G.decide(_brief_edit(main, twin), {})
    assert reason is not None and "Two projects cannot share it." in reason
    assert "python-gitignore (a tool-repo twin" in reason and "coding-python-gitignore" in reason
    assert G.show_command(market) in reason           # the show command reads the right ledger
    assert G.decide(_brief_edit(main, twin), {}) is None


def test_a_twin_edit_after_show_of_the_marketplace_skill_is_not_refused(tmp_path, armed):
    _market, twin = _twin_layout(tmp_path)
    main = _session(tmp_path, [_load_record(_CACHE + "meta-skill-writer"),
                               _show_record("coding-python-gitignore")])
    assert G.decide(_brief_edit(main, twin), {}) is None


def test_a_skill_dir_named_like_a_twin_in_another_repo_gets_no_brief(tmp_path, armed):
    """Control: the twin's NAME alone is not enough, its path must be the one the table names."""
    _skill_with_rejection(tmp_path, "unused")
    _twin_layout(tmp_path)
    other = tmp_path / "public" / "libs" / "elsewhere" / "skills" / "python-gitignore" / "SKILL.md"
    other.parent.mkdir(parents=True)
    other.write_text("text\n", encoding="utf-8")
    main = _session(tmp_path, [_load_record(_CACHE + "meta-skill-writer")])
    assert G.decide(_brief_edit(main, other), {}) is None


def test_a_twin_holding_its_own_ledger_keeps_it(tmp_path):
    market, twin = _twin_layout(tmp_path)
    SD.ledger_path(twin.parent).parent.mkdir(parents=True)
    SD.ledger_path(twin.parent).write_text("", encoding="utf-8")
    assert G.ledger_dir(twin.parent, SD.ledger_path) == twin.parent
    SD.ledger_path(twin.parent).unlink()
    assert G.ledger_dir(twin.parent, SD.ledger_path) == market


def test_the_last_ledger_root_is_this_installs_own_skills_dir():
    """Off this machine (no `public/` tree) the plugin's own copy still holds every ledger."""
    root = G._marketplace_skill_roots("/opt/elsewhere/skills/x")[-1]
    assert (root / "meta-skill-writer" / "SKILL.md").is_file()


def test_an_agent_that_ran_show_is_not_refused(tmp_path, armed):
    path = _skill_with_rejection(tmp_path)
    main = _session(tmp_path, [_load_record(_CACHE + "meta-skill-writer"), _show_record("foo")])
    assert G.decide(_brief_edit(main, path), {}) is None


def test_show_for_another_skill_does_not_count(tmp_path, armed):
    path = _skill_with_rejection(tmp_path)
    main = _session(tmp_path, [_load_record(_CACHE + "meta-skill-writer"), _show_record("foo-bar")])
    assert G.decide(_brief_edit(main, path), {}) is not None


def test_a_skill_with_no_declined_decision_is_never_refused(tmp_path, armed):
    path = tmp_path / "repo" / "skills" / "plain" / "SKILL.md"
    path.parent.mkdir(parents=True)
    path.write_text("text\n", encoding="utf-8")
    main = _session(tmp_path, [_load_record(_CACHE + "meta-skill-writer")])
    assert G.decide(_brief_edit(main, path), {}) is None


def test_an_unreadable_ledger_lets_the_edit_through(tmp_path, armed):
    path = _skill_with_rejection(tmp_path)
    SD.ledger_path(path.parent).write_text("{broken\n", encoding="utf-8")
    main = _session(tmp_path, [_load_record(_CACHE + "meta-skill-writer")])
    assert G.decide(_brief_edit(main, path), {}) is None


def test_an_unstorable_refuse_once_flag_lets_the_edit_through(tmp_path, armed, home):
    """The flag lives in the audit dir; a FILE where that dir should be makes it unstorable, and
    an edit the guard could never let through on a re-send must not be refused at all."""
    path = _skill_with_rejection(tmp_path)
    main = _session(tmp_path, [_load_record(_CACHE + "meta-skill-writer")])
    audit = home / ".claude" / "self-improve-audit"
    audit.parent.mkdir(parents=True, exist_ok=True)
    audit.write_text("not a dir\n", encoding="utf-8")
    assert G.decide(_brief_edit(main, path), {}) is None
    # The control: with the dir storable again, the same first edit is refused.
    audit.unlink()
    assert G.decide(_brief_edit(main, path), {}) is not None


def test_a_missing_skill_decisions_module_lets_the_edit_through(tmp_path, armed, monkeypatch):
    """A None entry in sys.modules makes `import skill_decisions` raise ImportError, as a missing
    file would; the guard's import is the seam, nothing inside either module is replaced."""
    path = _skill_with_rejection(tmp_path)
    main = _session(tmp_path, [_load_record(_CACHE + "meta-skill-writer")])
    monkeypatch.setitem(sys.modules, "skill_decisions", None)
    assert G.decide(_brief_edit(main, path), {}) is None
    monkeypatch.setitem(sys.modules, "skill_decisions", SD)   # the control: importable, it refuses
    assert G.decide(_brief_edit(main, path), {}) is not None


def test_each_agent_is_refused_once_for_itself(tmp_path, armed):
    path = _skill_with_rejection(tmp_path)
    main = _session(tmp_path, [], agent="a1", agent_records=[_load_record(_CACHE + "meta-skill-writer")])
    event = dict(_brief_edit(main, path), agent_id="a1", agent_type="general-purpose")
    assert G.decide(event, {}) is not None and G.decide(event, {}) is None


# --- review fixes: the refuse-once key, whose transcript is read, a command the reader can run ---

_LOAD = _load_record(_CACHE + "meta-skill-writer")


def _sub_edit(transcript, path, agent="a1"):
    return dict(_brief_edit(transcript, path), agent_id=agent, agent_type="general-purpose")


def _bash_record(command):
    return {"type": "assistant", "message": {"content": [
        {"type": "tool_use", "id": "toolu_b", "name": "Bash", "input": {"command": command}}]}}


def _rejection(why, topic="per-project-env"):
    entry = {"v": 1, "date": "2026-11-05", "kind": "rejected", "topic": topic,
             "decision": "Install per project.", "why": why,
             "evidence": {"tier": "measured", "text": "x"}, "reopen_if": "bmk changes.",
             "anchors": [], "supersedes": [], "refs": [], "origin": "authored"}
    entry["id"] = SD.entry_id(entry)
    return entry


_OPENED: list[str] | None = None


def _record_open(event, args):
    if event == "open" and _OPENED is not None and isinstance(args[0], str):
        _OPENED.append(args[0])


sys.addaudithook(_record_open)       # audit hooks cannot be removed; it records only while armed


def _opens_during(call):
    """The file paths opened while `call` runs, as the interpreter's own audit events report them."""
    global _OPENED
    _OPENED = []
    try:
        call()
        return list(_OPENED)
    finally:
        _OPENED = None


def test_an_edit_after_the_one_refusal_reads_neither_the_ledger_nor_the_transcript_for_show(
        tmp_path, armed):
    """Once refused, every later edit of that skill is let through whatever the ledger or the
    transcript hold, so parsing the ledger and scanning a transcript of hundreds of MB for a
    `show` call is wasted work on every edit. Only the load check still reads the transcript."""
    path = _skill_with_rejection(tmp_path)
    main = _session(tmp_path, [_LOAD])
    assert G.decide(_brief_edit(main, path), {}) is not None
    opened = _opens_during(lambda: G.decide(_brief_edit(main, path), {}))
    ledger = str(SD.ledger_path(path.parent))
    assert opened.count(ledger) == 0
    assert opened.count(str(main)) == 1


def test_the_main_agent_and_a_subagent_are_each_refused_on_the_same_skill(tmp_path, armed):
    """The flag is keyed by agent: the main agent's refusal must not spend the subagent's."""
    path = _skill_with_rejection(tmp_path)
    main = _session(tmp_path, [_LOAD], agent="a1", agent_records=[_LOAD])
    assert G.decide(_brief_edit(main, path), {}) is not None
    assert G.decide(_sub_edit(main, path), {}) is not None


def test_one_agent_is_refused_once_for_each_skill(tmp_path, armed):
    """The flag is keyed by skill: a refusal on foo must not spend the one owed on bar."""
    foo = _skill_with_rejection(tmp_path, "foo")
    bar = _skill_with_rejection(tmp_path, "bar")
    main = _session(tmp_path, [_LOAD])
    assert G.decide(_brief_edit(main, foo), {}) is not None
    assert G.decide(_brief_edit(main, bar), {}) is not None


def test_a_show_in_the_main_transcript_does_not_count_for_a_subagent(tmp_path, armed):
    """The editing agent's own transcript decides, not the main one every event carries."""
    path = _skill_with_rejection(tmp_path)
    main = _session(tmp_path, [_LOAD, _show_record("foo")], agent="a1", agent_records=[_LOAD])
    assert G.decide(_sub_edit(main, path), {}) is not None


def test_the_refusal_names_a_show_command_that_runs_from_any_directory(tmp_path, armed):
    """`show <name>` alone resolves the name in the cwd's repo; the emitted command must not."""
    path = _skill_with_rejection(tmp_path / "a repo")              # a space, so quoting matters
    main = _session(tmp_path, [_LOAD])
    reason = G.decide(_brief_edit(main, path), {})
    command = G.show_command(path.parent)
    assert reason is not None and reason.count(command) == 1
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    done = subprocess.run(shlex.split(command), cwd=str(elsewhere), capture_output=True,
                          encoding="utf-8", errors="replace", timeout=120)
    assert done.returncode == 0, done.stderr
    assert "Two projects cannot share it." in done.stdout


def test_a_brief_with_hidden_entries_names_the_command_once(tmp_path, armed):
    """The brief's own trailer carries the command when entries are hidden; no second copy."""
    path = _skill_with_rejection(tmp_path)
    with SD.ledger_path(path.parent).open("a", encoding="utf-8") as fh:
        for n in range(40):
            fh.write(json.dumps(_rejection("reason %d " % n + "x" * 300, topic="t%d" % n)) + "\n")
    main = _session(tmp_path, [_LOAD])
    reason = G.decide(_brief_edit(main, path), {})
    command = G.show_command(path.parent)
    assert reason is not None and "more not shown: " + command in reason
    assert reason.count(command) == 1


@pytest.mark.parametrize("name", ["foo", "odd name"])
def test_running_the_emitted_command_counts_as_having_read_the_decisions(tmp_path, armed, name):
    path = _skill_with_rejection(tmp_path / "a repo", name)
    main = _session(tmp_path, [_LOAD, _bash_record(G.show_command(path.parent))])
    assert G.decide(_brief_edit(main, path), {}) is None


def test_show_counts_whatever_case_the_edited_path_spells_the_name_in(tmp_path, armed):
    path = _skill_with_rejection(tmp_path, "Foo")
    main = _session(tmp_path, [_LOAD, _show_record("foo")])
    assert G.decide(_brief_edit(main, path), {}) is None


def test_show_counts_across_a_line_break_in_one_command(tmp_path, armed):
    path = _skill_with_rejection(tmp_path)
    command = "python3 /p/hooks/skill_decisions.py \\\n  show foo --kind rejected,removed --full"
    main = _session(tmp_path, [_LOAD, _bash_record(command)])
    assert G.decide(_brief_edit(main, path), {}) is None


# A line the decoder cannot finish because of its nesting depth. How deep that is depends on the
# host: from Python 3.14 the limit is the thread's real stack, and on the GitHub Linux runners
# json.loads decoded 100000 levels even on a 4 MiB thread. So these tests hand the guard a decoder
# that raises RecursionError for the marked line, which reaches its except clause on every host.
_PAST_THE_DECODER = "__nested_past_the_decoder__"


@pytest.fixture
def depth_limited_json(monkeypatch):
    """Replace the guard's json module: RecursionError for a marked line, the real decoder else."""
    def loads(text, *args, **kwargs):
        if _PAST_THE_DECODER in text:
            raise RecursionError("maximum recursion depth exceeded while decoding a JSON array")
        return json.loads(text, *args, **kwargs)

    monkeypatch.setattr(G, "json", types.SimpleNamespace(loads=loads, load=json.load))


@pytest.mark.parametrize("line", [
    json.dumps({"type": "assistant", "message": "x", "note": "skill_decisions"}),
    json.dumps({"type": "assistant", "message": {"content": [
        {"type": "tool_use", "id": "t", "name": "Bash", "input": "skill_decisions.py show foo"}]}}),
    json.dumps({"note": "skill_decisions", _PAST_THE_DECODER: 1}),
], ids=["message-is-a-string", "input-is-a-string", "nested-past-the-decoder"])
def test_an_odd_transcript_line_is_skipped_by_the_show_check(tmp_path, armed, depth_limited_json,
                                                             line):
    """Data, not a crash: each shape raised out of decide before (AttributeError, RecursionError)."""
    path = _skill_with_rejection(tmp_path)
    main = _session(tmp_path, [_LOAD])
    with main.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")
    assert G.decide(_brief_edit(main, path), {}) is not None


@pytest.mark.parametrize("line", [
    json.dumps({"type": "user", "isMeta": True,
                "message": "Base directory for this skill: /c/skills/meta-skill-writer"}),
    json.dumps({"note": "Base directory for this skill: /c/skills/meta-skill-writer",
                _PAST_THE_DECODER: 1}),
], ids=["message-is-a-string", "nested-past-the-decoder"])
def test_an_odd_line_in_the_load_check_still_denies(tmp_path, armed, depth_limited_json, line):
    """An exception escaping the load check reached main's catch-all, which ALLOWS the edit."""
    main = _session(tmp_path, [])
    with main.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")
    reason = G.decide(_edit(main), {})
    assert reason is not None and "never loaded" in reason


# ---- a Bash call that writes a SKILL.md is held to the same rule --------------------------------

_SKILL = "plugins/bitranox/skills/foo/SKILL.md"


@pytest.mark.parametrize("command", [
    f"sed -i 's/a/b/' {_SKILL}",
    f"echo x >> {_SKILL}",
    f"cat new.md > '{_SKILL}'",
    f"printf x | tee -a {_SKILL}",
    f"cp /tmp/new.md {_SKILL}",
    f"mv /tmp/new.md {_SKILL}",
])
def test_a_bash_write_to_a_skill_md_is_blocked(command):
    event = {"tool_name": "Bash", "tool_input": {"command": command}, "session_id": "s"}
    reason = G.decide(event, {})
    assert reason is not None and "through Bash" in reason


@pytest.mark.parametrize("command", [
    f"grep -n TODO {_SKILL}",
    f"cat {_SKILL}",
    f"sed -n '1,5p' {_SKILL}",
    f"wc -l {_SKILL} > /tmp/out",
    f"git add {_SKILL}",
    f"cp {_SKILL} /tmp/copy.md",
    f"python3 - <<'PY'\nprint(open('{_SKILL}').read())\nPY\n",
    "python3 - <<'PY'\nPath('x.txt').write_text('see SKILL.md for more')\nPY\n",
    f"cat > note.txt <<'EOF'\nfor {_SKILL}\nEOF\n",
    f"echo 'sed -i s/a/b/ {_SKILL}'",
])
def test_a_bash_call_that_only_reads_or_mentions_a_skill_md_passes(command):
    event = {"tool_name": "Bash", "tool_input": {"command": command}, "session_id": "s"}
    assert G.decide(event, {}) is None


def test_a_bash_write_with_the_env_bypass_passes():
    event = {"tool_name": "Bash", "tool_input": {"command": f"echo x > {_SKILL}"}}
    assert G.decide(event, {G._BYPASS_ENV: "1"}) is None


def test_a_bash_write_inside_the_skill_writer_process_passes(monkeypatch, tmp_path):
    monkeypatch.setitem(sys.modules, "skill_receipt", _ReceiptStub(True))
    main = _session(tmp_path, [_load_record(_CACHE + "meta-skill-writer")])
    event = {"tool_name": "Bash", "tool_input": {"command": f"sed -i 's/a/b/' {_SKILL}"},
             "session_id": "s", "transcript_path": str(main)}
    assert G.decide(event, {}) is None


def test_a_bash_write_with_a_receipt_the_agent_never_loaded_is_blocked(monkeypatch, tmp_path):
    monkeypatch.setitem(sys.modules, "skill_receipt", _ReceiptStub(True))
    main = _session(tmp_path, [])
    event = {"tool_name": "Bash", "tool_input": {"command": f"sed -i 's/a/b/' {_SKILL}"},
             "session_id": "s", "transcript_path": str(main)}
    assert "through Bash" in G.decide(event, {})


@pytest.mark.parametrize("command", [
    f"python3 - <<'PY'\np = Path('{_SKILL}')\np.write_text('x')\nPY\n",
    f"python3 - <<'PY'\nwith open('{_SKILL}', 'w') as fh:\n    fh.write('x')\nPY\n",
])
def test_a_python_program_writing_a_skill_md_is_nudged_not_refused(command, capsys, monkeypatch):
    event = {"tool_name": "Bash", "tool_input": {"command": command}, "session_id": "s"}
    assert G.decide(event, {}) is None
    assert "meta-skill-writer" in G.python_nudge(event, {})


def test_a_python_program_only_reading_a_skill_md_gets_no_nudge():
    event = {"tool_name": "Bash", "tool_input": {"command": f"python3 - <<'PY'\nprint(open('{_SKILL}').read())\nPY\n"}}
    assert G.python_nudge(event, {}) is None


def test_main_prints_the_python_nudge_and_exits_zero(monkeypatch, capsys):
    event = {"tool_name": "Bash", "tool_input": {"command": f"python3 - <<'PY'\np = Path('{_SKILL}')\np.write_text('x')\nPY\n"}}
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(event)))
    assert G.main() == 0
    assert "additionalContext" in capsys.readouterr().out
