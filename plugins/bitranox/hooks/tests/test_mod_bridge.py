"""mod_bridge: driven as the mod drives it - a real subprocess, JSON on stdin. ASCII only."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import memory_engine as ME
import mod_bridge as MB
import self_improve_signals as sig

BRIDGE = Path(__file__).resolve().parents[1] / "mod_bridge.py"


@pytest.fixture
def env(tmp_path):
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    return {**{k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
            "HOME": str(home), "USERPROFILE": str(home)}


@pytest.fixture
def repo(tmp_path, env):
    r = tmp_path / "repo"
    r.mkdir()
    subprocess.run(["git", "init", "-q", str(r)], check=True, env=env)
    return r


def run(cwd, env, data, preexec_fn=None):
    return subprocess.run([sys.executable, str(BRIDGE)], input=data, capture_output=True,
                          cwd=cwd, env=env, preexec_fn=preexec_fn)


_CHILD_STACK = 8 << 20
# Far past what 8 MiB holds on any frame size: the macOS runner's smaller C frames fit 100,000
# levels into it, so a depth near that would decode there and miss the branch.
_DEEP = 1_000_000


def bounded_stack():
    """A preexec_fn giving the child an 8 MiB stack, or None where there is no rlimit (Windows).

    From Python 3.14 the json decoder's depth limit is the thread's real stack, and the GitHub
    Linux and macOS runners run with an unlimited one: there a million open brackets decode to a
    plain 'Expecting value' error and the RecursionError branch is never reached, while the test
    passes either way. The child's stack is sized from the rlimit at exec, so bounding it there
    makes the branch reachable on every runner.
    """
    if os.name != "posix":
        return None
    import resource  # noqa: PLC0415 - POSIX-only module

    def bound():
        hard = resource.getrlimit(resource.RLIMIT_STACK)[1]
        soft = _CHILD_STACK if hard == resource.RLIM_INFINITY else min(_CHILD_STACK, hard)
        resource.setrlimit(resource.RLIMIT_STACK, (soft, hard))
    return bound


def call(cwd, env, tool, payload=None, raw=None):
    data = raw if raw is not None else json.dumps({"tool": tool, "input": payload or {}})
    p = run(cwd, env, data.encode("utf-8"))
    return p.returncode, json.loads(p.stdout.decode("ascii"))


ITEM = {"rank": 20, "origin": "USER", "what": "w", "size": "1", "open": "o", "next": "n"}
FACT = {"title": "T", "hook": "When x, y.", "body": "b"}


def test_backlog_add_then_list(repo, env):
    rc, out = call(repo, env, "backlog_add", ITEM)
    assert (rc, out["ok"], out["data"]["rank"]) == (0, True, 20)
    rc, out = call(repo, env, "backlog_list")
    assert rc == 0 and [it["rank"] for it in out["data"]["items"]] == [20]
    assert (repo / "OPEN-WORK.md").is_file()


def test_add_and_close_name_the_file_they_wrote(repo, env):
    rc, out = call(repo, env, "backlog_add", ITEM)
    assert rc == 0 and Path(out["data"]["path"]) == (repo / "OPEN-WORK.md").resolve()
    assert "note" not in out["data"]
    rc, out = call(repo, env, "backlog_close", {"rank": 20, "reason": "done"})
    assert rc == 0 and Path(out["data"]["path"]) == (repo / "OPEN-WORK.md").resolve()
    assert "note" not in out["data"]


def test_add_in_a_linked_worktree_names_the_main_checkout(repo, env, tmp_path):
    # A linked worktree has its own OPEN-WORK.md: the line is not in the main checkout's copy until
    # the commit reaches it, so the result must say which file it wrote and where the other one is.
    ident = {**env, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
             "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}
    subprocess.run(["git", "-C", str(repo), "commit", "-q", "--allow-empty", "-m", "base"],
                   check=True, env=ident)
    wt = tmp_path / "wt"
    subprocess.run(["git", "-C", str(repo), "worktree", "add", "-q", str(wt)], check=True, env=env)
    rc, out = call(wt, env, "backlog_add", ITEM)
    assert rc == 0 and Path(out["data"]["path"]) == (wt / "OPEN-WORK.md").resolve()
    assert str(repo.resolve()) in out["data"]["note"]
    assert not (repo / "OPEN-WORK.md").exists()
    rc, out = call(wt, env, "backlog_close", {"rank": 20, "reason": "done"})
    assert rc == 0 and str(repo.resolve()) in out["data"]["note"]


def test_a_taken_rank_is_a_refusal_with_its_kind(repo, env):
    call(repo, env, "backlog_add", ITEM)
    rc, out = call(repo, env, "backlog_add", ITEM)
    assert (rc, out["ok"], out["error"]["kind"]) == (1, False, "RankTaken")


def test_backlog_tools_act_on_the_repo_named_by_repo(tmp_path, repo, env):
    other = tmp_path / "work"
    (other / "sub").mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(other)], check=True, env=env)
    rc, out = call(repo, env, "backlog_add", {**ITEM, "repo": str(other / "sub")})
    assert rc == 0, out
    assert Path(out["data"]["path"]).resolve() == (other / "OPEN-WORK.md").resolve()
    assert not (repo / "OPEN-WORK.md").exists()
    _, listed = call(repo, env, "backlog_list", {"repo": "../work"})
    assert [it["rank"] for it in listed["data"]["items"]] == [20]
    rc, out = call(repo, env, "backlog_close", {"rank": 20, "reason": "done", "repo": str(other)})
    assert rc == 0, out
    rc, out = call(repo, env, "backlog_list", {"repo": ""})
    assert rc != 0 and "repo must be" in json.dumps(out)


def test_backlog_close(repo, env):
    call(repo, env, "backlog_add", ITEM)
    rc, out = call(repo, env, "backlog_close", {"rank": 20, "reason": "done"})
    assert rc == 0 and out["data"]["deleted"] is True and out["data"]["reason"] == "done"
    assert "[20]" in out["data"]["line"]
    rc, out = call(repo, env, "backlog_list")
    assert rc == 0 and [it["rank"] for it in out["data"]["items"]] == []


def test_backlog_list_items_keep_their_json_bytes(repo, env):
    # The items are typed records inside the hooks; what the mod relays must not move with that:
    # every key in the same order, a missing field as null, the state and origin as plain strings.
    (repo / "OPEN-WORK.md").write_bytes(
        b"- [ ] (2026-10-05) [10] USER: build it | size: 3 | open: why | next: do\n"
        b"- [x] (2026-10-01) [20] FOUND: old | size: 1 | open: o | next: n | closed: done\n"
        b"- [ ] (unknown) [30] no origin | next: only next\n")
    p = run(repo, env, json.dumps({"tool": "backlog_list", "input": {"state": "all"}}).encode())
    items = (
        '"items": ['
        '{"rank": 10, "raised": "2026-10-05", "state": "open", "origin": "USER", "what": "build it",'
        ' "size": "3", "open": "why", "next": "do", "closed": null, "due": null}, '
        '{"rank": 20, "raised": "2026-10-01", "state": "closed", "origin": "FOUND", "what": "old",'
        ' "size": "1", "open": "o", "next": "n", "closed": "done", "due": null}, '
        '{"rank": 30, "raised": "unknown", "state": "open", "origin": null, "what": "no origin",'
        ' "size": null, "open": null, "next": "only next", "closed": null, "due": null}]')
    assert p.returncode == 0 and items in p.stdout.decode("ascii")


def test_list_of_a_backlog_with_no_ranks_reports_the_lines(repo, env):
    (repo / "OPEN-WORK.md").write_text("- [ ] (2026-10-01) USER: an item\n", encoding="utf-8")
    rc, out = call(repo, env, "backlog_list")
    assert rc == 0 and out["data"]["items"] == []
    assert out["data"]["unranked"] == ["- [ ] (2026-10-01) USER: an item"]
    assert "not empty" in out["data"]["note"]


def test_list_without_a_backlog_says_so(repo, env):
    rc, out = call(repo, env, "backlog_list")
    assert rc == 0 and out["data"]["items"] == [] and "no OPEN-WORK.md" in out["data"]["note"]


def test_list_of_a_fully_ranked_backlog_has_no_unranked_key(repo, env):
    call(repo, env, "backlog_add", ITEM)
    _, out = call(repo, env, "backlog_list")
    assert "unranked" not in out["data"]


def _nested_repo(parent):
    nested = parent / "nested"
    nested.mkdir()
    subprocess.run(["git", "init", "-q", str(nested)], check=True)
    return nested


def test_add_refuses_a_new_file_when_a_directory_above_has_a_backlog(repo, env):
    call(repo, env, "backlog_add", ITEM)
    nested = _nested_repo(repo)
    rc, out = call(nested, env, "backlog_add", ITEM)
    assert (rc, out["error"]["kind"]) == (1, "BacklogElsewhere")
    assert str(repo / "OPEN-WORK.md") in out["error"]["message"]
    assert not (nested / "OPEN-WORK.md").exists()


def test_create_new_starts_a_separate_backlog_and_says_it_did(repo, env):
    call(repo, env, "backlog_add", ITEM)
    nested = _nested_repo(repo)
    rc, out = call(nested, env, "backlog_add", {**ITEM, "create_new": True})
    assert (rc, out["data"]["created"]) == (0, True)
    assert Path(out["data"]["path"]) == (nested / "OPEN-WORK.md").resolve()


def test_a_first_add_reports_created_and_a_later_one_does_not(repo, env):
    _, first = call(repo, env, "backlog_add", ITEM)
    _, second = call(repo, env, "backlog_add", {**ITEM, "rank": ITEM["rank"] + 10})
    assert first["data"]["created"] is True
    assert "created" not in second["data"]


def test_memory_add_creates_then_updates_with_advice(tmp_path, env):
    level = tmp_path / "proj"
    level.mkdir()
    fact = {"title": "Rule", "hook": "Do y.", "body": "Because z.", "level": str(level)}
    rc, out = call(tmp_path, env, "memory_add", fact)
    assert rc == 0 and out["data"]["action"] == "created"
    assert any("no trigger phrase" in w for w in out["data"]["warnings"])
    rc, out = call(tmp_path, env, "memory_add", fact)
    assert rc == 0 and out["data"]["action"] == "updated"


def test_memory_add_over_cap_hook_is_refused(tmp_path, env):
    level = tmp_path / "proj"
    level.mkdir()
    rc, out = call(tmp_path, env, "memory_add",
                   {"title": "L", "hook": "When x, " + "y" * 600, "body": "b", "level": str(level)})
    assert (rc, out["error"]["kind"]) == (1, "HookTooLong")


def test_memory_add_bad_type_is_refused(tmp_path, env):
    rc, out = call(tmp_path, env, "memory_add", {**FACT, "type": "note"})
    assert (rc, out["error"]["kind"]) == (1, "BadInput")


def test_contrib_add_queues_once(tmp_path, env):
    req = {"what": "fix x", "target": "hook", "why": "seen twice"}
    rc, out = call(tmp_path, env, "contrib_add", req)
    assert (rc, out["data"]) == (0, {"queued": True})
    rc, out = call(tmp_path, env, "contrib_add", req)
    assert rc == 0 and out["data"] == {"queued": False, "reason": "already queued"}


def test_a_why_with_a_newline_is_refused(tmp_path, env):
    rc, out = call(tmp_path, env, "contrib_add", {"what": "fix x", "target": "hook", "why": "a\nb"})
    assert (rc, out["error"]["kind"]) == (1, "MalformedField")


def test_a_missing_required_field_is_a_refusal(repo, env):
    rc, out = call(repo, env, "backlog_add", {k: v for k, v in ITEM.items() if k != "what"})
    assert (rc, out["error"]["kind"]) == (1, "MalformedField")


@pytest.mark.parametrize("raw", ["not json", "[]", '{"tool": "nope", "input": {}}',
                                 '{"tool": "backlog_list", "input": []}',
                                 '{"tool": ["x"], "input": {}}', '{"tool": {"a": 1}, "input": {}}'])
def test_a_request_the_bridge_cannot_run_exits_2(tmp_path, env, raw):
    p = run(tmp_path, env, raw.encode("utf-8"))
    assert p.returncode == 2 and len(p.stdout.decode("ascii").splitlines()) == 1
    out = json.loads(p.stdout.decode("ascii"))
    assert (out["ok"], out["error"]["kind"]) == (False, "BadRequest")


def test_nesting_past_the_decoders_depth_exits_2_not_a_traceback(tmp_path, env):
    """The RecursionError branch of `_request`, reached on every runner (`bounded_stack`)."""
    p = run(tmp_path, env, ("[" * _DEEP).encode("ascii"), preexec_fn=bounded_stack())
    assert p.returncode == 2 and len(p.stdout.decode("ascii").splitlines()) == 1
    out = json.loads(p.stdout.decode("ascii"))
    assert (out["ok"], out["error"]["kind"]) == (False, "BadRequest")
    # The premise, checked: a decoder that read every level reports 'Expecting value' instead.
    # A RecursionError reads "maximum recursion depth" before 3.14 and "Stack overflow (used N
    # kB)" from 3.14 on.
    message = out["error"]["message"]
    assert "recursion" in message or "Stack overflow" in message, message


def test_a_bad_request_still_names_a_known_tool(tmp_path, env):
    rc, out = call(tmp_path, env, None, raw='{"tool": "backlog_list", "input": null}')
    assert (rc, out["tool"], out["error"]["kind"]) == (2, "backlog_list", "BadRequest")


def test_stdin_that_is_not_utf8_exits_2_with_one_ascii_line(tmp_path, env):
    p = run(tmp_path, env, b"\xff\xfe{")
    assert p.returncode == 2 and len(p.stdout.decode("ascii").splitlines()) == 1
    assert json.loads(p.stdout.decode("ascii"))["error"]["kind"] == "BadRequest"


def test_non_ascii_text_in_an_envelope_is_escaped(tmp_path, env):
    request = json.dumps({"tool": "caf\u00e9", "input": {}}).encode("utf-8")
    p = run(tmp_path, env, request)
    text = p.stdout.decode("ascii")
    assert p.returncode == 2 and "\\u00e9" in text
    assert json.loads(text)["error"]["kind"] == "BadRequest"


def test_a_refusal_over_non_ascii_input_is_ascii_json(repo, env):
    request = json.dumps({"tool": "backlog_close",
                          "input": {"rank": 99, "reason": "caf\u00e9"}}).encode("utf-8")
    p = run(repo, env, request)
    out = json.loads(p.stdout.decode("ascii"))
    assert p.returncode == 1 and out["ok"] is False


def test_a_state_that_is_no_state_is_a_refusal(repo, env):
    rc, out = call(repo, env, "backlog_list", {"state": 5})
    assert (rc, out["ok"], out["error"]["kind"]) == (1, False, "MalformedField")


@pytest.mark.parametrize("level", [5, [1], {"a": 1}, 0, False, [], "", "   "])
def test_a_level_that_is_no_path_string_is_refused_and_writes_nothing(tmp_path, env, level):
    cwd = tmp_path / "cwd"
    cwd.mkdir()
    rc, out = call(cwd, env, "memory_add", {**FACT, "level": level})
    assert (rc, out["error"]["kind"]) == (1, "BadInput")
    assert list(cwd.iterdir()) == []


def test_a_level_that_is_home_is_an_excluded_level_refusal(tmp_path, env):
    rc, out = call(tmp_path, env, "memory_add", {**FACT, "level": env["HOME"]})
    assert (rc, out["error"]["kind"]) == (1, "ExcludedLevel")


def test_a_session_in_home_without_a_level_is_refused_not_internal(env):
    rc, out = call(env["HOME"], env, "memory_add", FACT)
    assert (rc, out["error"]["kind"]) == (1, "ExcludedLevel")


def test_an_unexpected_exception_still_yields_an_envelope(tmp_path, env):
    level = tmp_path / "proj"
    level.mkdir()
    (level / "CLAUDE.local.md").write_bytes(b"\xff\xfe not utf-8")
    request = json.dumps({"tool": "memory_add", "input": {**FACT, "level": str(level)}})
    p = run(tmp_path, env, request.encode("utf-8"))
    assert p.returncode == 2 and len(p.stdout.decode("ascii").splitlines()) == 1
    out = json.loads(p.stdout.decode("ascii"))
    assert (out["ok"], out["error"]["kind"]) == (False, "Internal")
    assert out["error"]["message"].startswith("TreeWalkError: ")
    assert b"Traceback" in p.stderr


def test_invalid_utf8_on_stdin_is_a_bad_request_not_replacement_text(repo, env):
    raw = b'{"tool": "backlog_add", "input": {"what": "a\xff\xfeb"}}'
    p = run(repo, env, raw)
    out = json.loads(p.stdout.decode("ascii"))
    assert (p.returncode, out["error"]["kind"]) == (2, "BadRequest")
    assert not (repo / "OPEN-WORK.md").exists()


def test_a_lone_surrogate_in_a_field_is_a_refusal_with_nothing_left_behind(repo, env):
    # a JSON escape for a lone surrogate survives json.loads; the file is then unwritable as UTF-8
    sur = chr(92) + "ud800"
    raw = ('{"tool": "backlog_add", "input": {"rank": 20, "origin": "USER", "what": "x%sy", '
           '"size": "1", "open": "o", "next": "n"}}' % sur).encode("ascii")
    p = run(repo, env, raw)
    out = json.loads(p.stdout.decode("ascii"))
    assert (p.returncode, out["error"]["kind"]) == (1, "MalformedField")
    assert [f.name for f in repo.iterdir() if f.name != ".git"] == []


def test_contrib_what_may_hold_the_backlog_field_separator(repo, env):
    rc, out = call(repo, env, "contrib_add",
                   {"what": "a | next: b", "target": "hook", "why": "w"})
    assert (rc, out["ok"], out["data"]["queued"]) == (0, True, True)


def _stored_bodies(root):
    return {p.name: p.read_text(encoding="utf-8") for p in root.rglob("facts/*.md")}


def test_an_update_without_a_body_keeps_the_stored_body(tmp_path, env):
    level = tmp_path / "proj"
    level.mkdir()
    fact = {"title": "Rule", "hook": "When x, y.", "body": "Because z.", "level": str(level)}
    rc, out = call(tmp_path, env, "memory_add", fact)
    assert rc == 0, out
    slug = out["data"]["slug"]
    before = _stored_bodies(tmp_path)
    update = {"title": "Rule", "hook": "When x, do y now.", "level": str(level), "slug": slug}
    rc, out = call(tmp_path, env, "memory_add", update)
    assert (rc, out["data"]["action"]) == (0, "updated"), out
    assert "Because z." in _stored_bodies(tmp_path)[slug + ".md"]
    assert set(_stored_bodies(tmp_path)) == set(before)


FRAME_ONLY = "---\nname: rule\ndescription: old\nmetadata:\n  type: project\n---\n\n"


@pytest.mark.parametrize("blank", ["\n", "   ", " \t\n ", FRAME_ONLY])
def test_an_update_with_a_blank_body_keeps_the_stored_body(tmp_path, env, blank):
    # A blank body is no body: it once passed the engine's update branch and replaced the stored
    # prose with the bare frame, a silent data loss through a model-callable tool.
    level = tmp_path / "proj"
    level.mkdir()
    fact = {"title": "Rule", "hook": "When x, y.", "body": "Because z.", "level": str(level)}
    rc, out = call(tmp_path, env, "memory_add", fact)
    assert rc == 0, out
    slug = out["data"]["slug"]
    rc, out = call(tmp_path, env, "memory_add", {**fact, "body": blank, "slug": slug})
    assert (rc, out["data"]["action"]) == (0, "updated"), out
    assert "Because z." in _stored_bodies(tmp_path)[slug + ".md"]


def test_a_create_with_a_frame_only_body_is_an_empty_body_refusal(tmp_path, env):
    level = tmp_path / "proj"
    level.mkdir()
    rc, out = call(tmp_path, env, "memory_add",
                   {"title": "Rule", "hook": "When x, y.", "body": FRAME_ONLY, "level": str(level)})
    assert (rc, out["error"]["kind"]) == (1, "EmptyBody"), out
    assert _stored_bodies(tmp_path) == {}


def test_a_create_without_a_body_is_an_empty_body_refusal(tmp_path, env):
    level = tmp_path / "proj"
    level.mkdir()
    rc, out = call(tmp_path, env, "memory_add",
                   {"title": "Rule", "hook": "When x, y.", "level": str(level)})
    assert (rc, out["error"]["kind"]) == (1, "EmptyBody")
    assert _stored_bodies(tmp_path) == {}


@pytest.mark.parametrize("body", [5, ["b"], {"a": 1}, True])
def test_a_body_that_is_no_string_is_refused(tmp_path, env, body):
    rc, out = call(tmp_path, env, "memory_add", {**FACT, "body": body})
    assert (rc, out["error"]["kind"]) == (1, "BadInput")


def test_an_os_error_is_could_not_run_not_a_refusal(repo, env):
    # A directory where the backlog file belongs: the open fails with an OSError subclass on every
    # OS (IsADirectoryError on POSIX, PermissionError on Windows). That is the environment failing,
    # not a judgement on the request, so it is exit 2 and keeps the exception type in the message.
    (repo / "OPEN-WORK.md").mkdir()
    rc, out = call(repo, env, "backlog_add", ITEM)
    assert (rc, out["ok"], out["error"]["kind"]) == (2, False, "Internal"), out
    assert out["error"]["message"].split(":")[0] in ("IsADirectoryError", "PermissionError")


def test_a_create_whose_frame_carries_topics_is_a_topics_on_create_refusal(tmp_path, env):
    level = tmp_path / "proj"
    level.mkdir()
    body = "---\nname: rule\ndescription: d\ntopics: [python]\nmetadata:\n  type: project\n---\n\nprose\n"
    rc, out = call(tmp_path, env, "memory_add",
                   {"title": "Rule", "hook": "When x, y.", "body": body, "level": str(level)})
    assert (rc, out["ok"], out["error"]["kind"]) == (1, False, "TopicsOnCreate"), out
    assert _stored_bodies(tmp_path) == {}


def test_a_level_whose_legacy_topics_line_does_not_parse_is_a_refusal_not_internal(tmp_path, env):
    level = tmp_path / "proj"
    level.mkdir()
    (level / "CLAUDE.md").write_text(
        "# P\n\n<!-- bitranox:self-learning -->\nWHAT: p\nTOPICS: Not A Tag!\n"
        "<!-- /bitranox:self-learning -->\n", encoding="utf-8")
    rc, out = call(tmp_path, env, "memory_add", {**FACT, "level": str(level)})
    assert (rc, out["ok"], out["error"]["kind"]) == (1, False, "TopicRefusal"), out
    assert not (level / "CLAUDE.local.md").exists()


def test_the_bridge_refuses_everything_the_cli_add_refuses():
    # The CLI `add` reports ADD_REFUSALS as `! refused`, plus an excluded level and memory writes
    # off (both mapped before or around the verb); the bridge must call each a refusal too, not
    # an Internal error.
    cli = set(ME.ADD_REFUSALS) | {ME.ExcludedLevel, sig.MemoryWritesOff}
    assert cli - set(MB.REFUSALS) == set()


def test_contrib_add_for_a_skill_of_the_callers_repo_carries_a_note(repo, env):
    skill = repo / ".claude" / "skills" / "foo"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("x", encoding="utf-8")
    rc, out = call(repo, env, "contrib_add", {"what": "w", "target": "skill:foo", "why": "y"})
    assert rc == 0 and out["data"]["queued"] is True
    assert "bitranox:meta-skill-writer" in out["data"]["note"]


def test_contrib_add_for_a_hook_carries_no_note(repo, env):
    rc, out = call(repo, env, "contrib_add", {"what": "w", "target": "hook", "why": "y"})
    assert (rc, out["data"]) == (0, {"queued": True})


def test_a_past_due_check_is_reported_before_the_items(repo, env):
    rc, out = call(repo, env, "backlog_add", {**ITEM, "due": "2020-01-01T00:00Z"})
    assert rc == 0 and out["data"]["line"].endswith(" | due: 2020-01-01T00:00Z")
    call(repo, env, "backlog_add", {**ITEM, "rank": 30, "due": "9999-12-31"})
    _, out = call(repo, env, "backlog_list")
    keys = list(out["data"])
    assert keys.index("due") < keys.index("items")
    assert "[20] check due since 2020-01-01T00:00Z" in out["data"]["due"]
    assert "[30]" not in out["data"]["due"]


def test_a_list_with_nothing_due_has_no_due_key(repo, env):
    call(repo, env, "backlog_add", {**ITEM, "due": "9999-12-31"})
    _, out = call(repo, env, "backlog_list")
    assert "due" not in out["data"] and out["data"]["items"][0]["due"] == "9999-12-31"


def test_a_bad_due_value_is_refused_with_its_kind(repo, env):
    rc, out = call(repo, env, "backlog_add", {**ITEM, "due": "tomorrow"})
    assert (rc, out["error"]["kind"]) == (1, "MalformedField") and "due" in out["error"]["message"]
