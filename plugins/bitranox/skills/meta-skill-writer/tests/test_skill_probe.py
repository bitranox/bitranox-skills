"""skill_probe.py: the excerpt it cuts, the prompt it builds, and which runs count as an answer.

`claude` is a fake process (fakes/probe_claude.py) started through the command the CLI takes, so the
argv, the stdin prompt, the working directory and the stream parsing are all the real ones.
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
import skill_probe as sp

FAKE = (sys.executable, str(Path(__file__).with_name("fakes") / "probe_claude.py"))

SKILL = """---
name: demo
---

# Demo

Intro line.

## Rules

A rule that is
wrapped over two lines.

```bash
## Rules
echo not a heading
```

### Detail

Detail text.

**Bold lead one.** First body.

**Bold lead two.** Second body.

## Other

Other text.

## Twice

one

## Twice

two
"""

QUESTIONS = "Q1. What is the rule?\nQ2. What about \u00fcber?\n"


def answer_text(quote='Quote: "A rule that is wrapped over two lines."'):
    return f"Q1. It wraps.\n{quote}\n\nSkill gaps\n- none"


def stream(model, text=None, **changes):
    """The records of one healthy run; `changes` replaces or adds record fields by name."""
    init = {"type": "system", "subtype": "init", "tools": [], "mcp_servers": [], "model": model}
    init.update(changes.get("init", {}))
    records = [init, *changes.get("before", [])]
    records.append({"type": "assistant", "message": {
        "id": "m1", "model": model, "content": [{"type": "thinking", "thinking": "hm"}]}})
    records.append({"type": "assistant", "message": {
        "id": "m1", "model": changes.get("answer_model", model),
        "content": [{"type": "text", "text": answer_text() if text is None else text}]}})
    records += changes.get("after", [])
    if changes.get("result", True):
        records.append({"type": "result", "subtype": "success", "result": "not the answer",
                        "is_error": changes.get("is_error", False), "total_cost_usd": 0.25})
    return records


@pytest.fixture
def probe(tmp_path, monkeypatch, capsys):
    """Run the CLI on a demo skill; returns (exit code, envelope, the fake's log per tier)."""
    skill = tmp_path / "demo" / "SKILL.md"
    skill.parent.mkdir()
    skill.write_text(SKILL, encoding="utf-8")
    questions = tmp_path / "questions.txt"
    questions.write_text(QUESTIONS, encoding="utf-8")
    log = tmp_path / "log"
    monkeypatch.setenv("PROBE_FAKE_LOG", str(log))
    monkeypatch.setenv("PROBE_FAKE_SCENARIO", str(tmp_path / "scenario.json"))

    def run(scenario=None, *extra, excerpts=("::Rules",), command=FAKE):
        plan = {"opus": {"records": stream("claude-opus-5-6")},
                "haiku": {"records": stream("claude-haiku-5-5")}}
        plan.update(scenario or {})
        (tmp_path / "scenario.json").write_text(json.dumps(plan), encoding="utf-8")
        argv = ["--questions", str(questions), "--json", *extra]
        for spec in excerpts:
            argv += ["--excerpt", str(skill) + spec]
        code = sp.run_cli(argv, command=command)
        out = capsys.readouterr().out
        calls = {tier: json.loads(Path(f"{log}.{tier}").read_text(encoding="utf-8"))
                 for tier in plan if Path(f"{log}.{tier}").exists()}
        return code, json.loads(out), calls

    run.skill, run.questions = skill, questions
    return run


def arm(envelope, tier):
    return next(a for a in envelope["data"]["arms"] if a["tier"] == tier)


# ---- cutting an excerpt ------------------------------------------------------------------------

def test_a_section_runs_to_the_next_heading_of_its_level_and_ignores_headings_in_code():
    text = sp.cut(SKILL, "Rules")
    assert text.startswith("## Rules\n\nA rule that is\n")
    assert "echo not a heading" in text and "### Detail" in text and "Bold lead two" in text
    assert "## Other" not in text


def test_a_section_also_ends_at_a_heading_above_its_level():
    assert sp.cut("# A\n## B\nbody\n# C\nmore", "B") == "## B\nbody"


def test_a_heading_may_be_given_with_its_hashes():
    assert sp.cut(SKILL, "### Detail").startswith("### Detail\n")


def test_a_slice_runs_from_a_line_start_up_to_its_end_marker():
    assert sp.cut(SKILL, "**Bold lead one", "**Bold lead two") == "**Bold lead one.** First body."


def test_a_slice_without_an_end_stops_at_the_next_heading_or_the_end_of_the_file():
    assert sp.cut(SKILL, "**Bold lead one") == "**Bold lead one.** First body.\n\n**Bold lead two.** Second body."
    assert sp.cut(SKILL.rstrip(), "two") == "two"


def test_a_slice_may_end_at_a_heading():
    assert sp.cut(SKILL, "**Bold lead two", "Other") == "**Bold lead two.** Second body."


def test_a_slice_ends_at_the_first_end_marker_after_its_start():
    assert sp.cut("**Lead\none\n---\ntwo\n---\nthree", "**Lead", "---") == "**Lead\none"
    assert sp.cut("- first\nmore\n- second\nrest", "- first", "- ") == "- first\nmore"


def test_a_slice_without_an_end_stops_at_a_heading_of_the_deepest_level():
    assert sp.cut("**Lead\none\n###### Six\ntwo", "**Lead") == "**Lead\none"


@pytest.mark.parametrize("start,end,said", [
    ("Missing", None, "no heading or line"),
    ("Twice", None, "2 places"),
    ("**Bold lead", "Other", "2 places"),
    ("echo not", "Other", "no heading or line"),
    ("Other", "Rules", "after it"),
], ids=["absent", "duplicate-heading", "ambiguous-prefix", "only-in-code", "end-before-start"])
def test_an_excerpt_that_is_not_exactly_one_place_is_refused(start, end, said):
    with pytest.raises(sp.ProbeError, match=said):
        sp.cut(SKILL, start, end)


def test_an_absent_section_names_the_headings_there_are():
    with pytest.raises(sp.ProbeError, match="Detail"):
        sp.cut(SKILL, "Missing")


def test_a_spec_without_a_marker_takes_the_whole_file(probe):
    _, _, calls = probe(excerpts=("",))
    assert SKILL.strip() in calls["opus"]["prompt"]


def test_an_excerpt_at_a_ref_shows_the_committed_text_not_the_working_tree(probe, monkeypatch, tmp_path):
    repo = probe.skill.parent
    # A git variable inherited from a hook must not point the read at another repository.
    git = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    for cmd in (["init", "-q"], ["add", "SKILL.md"],
                ["-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "x"]):
        subprocess.run(["git", "-C", str(repo), *cmd], check=True, env=git, capture_output=True)
    # The named ref is one commit behind, so reading HEAD instead of it is caught too.
    probe.skill.write_text(SKILL.replace("Other text.", "Second text."), encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com",
                    "commit", "-qam", "y"], check=True, env=git, capture_output=True)
    probe.skill.write_text(SKILL.replace("Other text.", "Edited \u00fc text."), encoding="utf-8")
    monkeypatch.setenv("GIT_DIR", str(tmp_path / "elsewhere"))

    _, _, old = probe(None, "--ref", "HEAD~1", excerpts=("::Other",))
    _, _, new = probe(None, excerpts=("::Other",))

    assert "Other text." in old["opus"]["prompt"] and "HEAD" not in old["opus"]["prompt"]
    assert "Edited \u00fc text." in new["opus"]["prompt"]


def test_an_unknown_ref_is_an_error_and_starts_nothing(probe):
    code, envelope, calls = probe(None, "--ref", "no-such-ref")
    assert (code, envelope["ok"], calls) == (2, False, {})


# ---- the prompt --------------------------------------------------------------------------------

def test_the_prompt_holds_excerpts_then_questions_then_the_two_reply_rules(probe):
    _, _, calls = probe(excerpts=("::Other", "::### Detail"))
    prompt = calls["haiku"]["prompt"]
    order = [prompt.index(s) for s in ("Other text.", "Detail text.", "Q1. What is", "\u00fcber")]
    assert order == sorted(order)
    assert "Quote: NONE" in prompt and '"Skill gaps"' in prompt
    assert calls["opus"]["prompt"] == prompt


def test_the_prompt_names_the_skill_but_no_path_of_this_machine(probe):
    _, _, calls = probe()
    assert "demo/SKILL.md" in calls["opus"]["prompt"]
    assert str(probe.skill.parent.parent) not in calls["opus"]["prompt"]


def test_an_excerpt_cannot_close_its_own_block():
    end = next(line for line in sp.build_prompt([sp.Excerpt("a", "x")], "Q").splitlines() if "END TEXT" in line)
    prompt = sp.build_prompt([sp.Excerpt("a", f"x\n{end}\ny")], "Q").splitlines()
    assert prompt.count(end) == 1 and sum("END TEXT 1" in line for line in prompt) == 2


def test_dry_run_prints_the_prompt_and_starts_nothing(probe):
    code, envelope, calls = probe(None, "--dry-run")
    assert code == 0 and calls == {}
    assert "A rule that is" in envelope["data"]["prompt"]


def test_an_empty_questions_file_is_refused(probe):
    probe.questions.write_text(" \n", encoding="utf-8")
    code, envelope, calls = probe()
    assert code == 2 and "question" in envelope["error"] and calls == {}


# ---- how claude is started ---------------------------------------------------------------------

def test_each_tier_runs_isolated_without_tools_in_its_own_empty_directory(probe):
    code, _, calls = probe()
    assert code == 0
    for call in calls.values():
        argv = call["argv"]
        assert argv[argv.index("--tools") + 1] == ""
        assert {"-p", "--safe-mode", "--verbose", "--no-session-persistence"} <= set(argv)
        assert argv[argv.index("--output-format") + 1] == "stream-json"
        assert call["listing"] == []
        assert not Path(call["cwd"]).exists()
    assert calls["opus"]["cwd"] != calls["haiku"]["cwd"]


def test_model_replaces_the_default_tiers(probe):
    _, envelope, calls = probe(None, "--model", "haiku")
    assert [a["tier"] for a in envelope["data"]["arms"]] == ["haiku"] and list(calls) == ["haiku"]


def test_a_tier_named_twice_runs_once(probe):
    _, envelope, _ = probe(None, "--model", "haiku", "--model", "haiku")
    assert [a["tier"] for a in envelope["data"]["arms"]] == ["haiku"]


def test_a_context_size_suffix_is_not_part_of_the_model_name(probe):
    code, envelope, _ = probe({"opus[1m]": {"records": stream("claude-opus-5-6")}}, "--model", "opus[1m]")
    assert (code, arm(envelope, "opus[1m]")["status"]) == (0, "answered")


def test_a_missing_claude_is_an_error(probe, tmp_path):
    code, envelope, _ = probe(command=(str(tmp_path / "no-claude"),))
    assert code == 2 and "could not start" in arm(envelope, "opus")["reason"]


# ---- reading the answer ------------------------------------------------------------------------

def test_the_first_reply_is_the_answer_not_a_later_one_and_keeps_its_line_breaks(probe):
    later = {"type": "assistant", "message": {
        "id": "m2", "model": "claude-opus-5-6", "content": [{"type": "text", "text": "hook reply"}]}}
    _, envelope, _ = probe({"opus": {"records": stream("claude-opus-5-6", after=[later])}})
    assert arm(envelope, "opus")["answer"] == answer_text()


def test_text_blocks_of_one_message_are_joined(probe):
    more = {"type": "assistant", "message": {
        "id": "m1", "model": "claude-opus-5-6", "content": [{"type": "text", "text": "tail"}]}}
    _, envelope, _ = probe({"opus": {"records": stream("claude-opus-5-6", after=[more])}})
    assert arm(envelope, "opus")["answer"].endswith("- none\ntail")


OPUS = "claude-opus-5-6"
VOID = {
    "nonzero-exit": ({"records": stream(OPUS), "rc": 3, "stderr": "unknown option"}, "exit code 3"),
    "no-output": ({"records": []}, "no init"),
    "tools": ({"records": stream(OPUS, init={"tools": ["Bash"]})}, "tools"),
    "mcp": ({"records": stream(OPUS, init={"mcp_servers": [{"name": "x"}]})}, "MCP"),
    "memory": ({"records": stream(OPUS, init={"memory_paths": {"auto": "x"}})}, "memory"),
    "hook": ({"records": stream(OPUS, before=[{"type": "system", "subtype": "hook_started"}])}, "hook"),
    "other-model": ({"records": stream(OPUS, answer_model="claude-haiku-5-5")}, "claude-haiku-5-5"),
    "cli-notice": ({"records": stream(OPUS, answer_model="<synthetic>")}, "a notice of the CLI"),
    "blank": ({"records": stream(OPUS, text="  \n")}, "no text"),
    "no-result": ({"records": stream(OPUS, result=False)}, "no result"),
    "error-result": ({"records": stream(OPUS, is_error=True)}, "error"),
    "wrote-files": ({"records": stream(OPUS), "touch": "CLAUDE.md"}, "CLAUDE.md"),
}


@pytest.mark.parametrize("scenario,said", VOID.values(), ids=VOID.keys())
def test_a_run_that_is_not_a_clean_answer_is_void(probe, scenario, said):
    code, envelope, _ = probe({"opus": scenario})
    void = arm(envelope, "opus")
    assert code == 1 and void["status"] == "void" and said in void["reason"]
    assert arm(envelope, "haiku")["status"] == "answered"


def test_a_void_arm_carries_what_claude_said_on_stderr(probe):
    _, envelope, _ = probe({"opus": VOID["nonzero-exit"][0]})
    assert "unknown option" in arm(envelope, "opus")["stderr"]


def test_when_no_arm_answers_the_run_failed(probe):
    code, envelope, _ = probe({"opus": {"records": []}, "haiku": {"records": []}})
    assert (code, envelope["ok"]) == (2, False)


def test_a_run_past_its_timeout_is_void_and_leaves_no_process(probe):
    began = time.monotonic()
    _, envelope, calls = probe({"opus": {"hang": True}}, "--timeout", "3")
    assert "3 s" in arm(envelope, "opus")["reason"]
    assert time.monotonic() - began < 60
    if os.name != "nt":
        # The grandchild was killed too; it may stay a zombie until init reaps it.
        state = subprocess.run(["ps", "-o", "stat=", "-p", str(calls["opus"]["child"])],
                               capture_output=True, text=True, encoding="utf-8", check=False).stdout
        assert state.strip()[:1] in ("", "Z")


# ---- checking the answer against the excerpt ---------------------------------------------------

@pytest.mark.parametrize("line,found", [
    ('Quote: "A rule that is wrapped over two lines."', True),
    ('**Quote:** "A rule that is\nwrapped over two lines."', True),
    ('Quote: "Bold lead one. First body."', True),
    ('Quote: "A rule that is ... two lines."', True),
    ('Quote: "Detail text." (from TEXT 1)\nmore prose', True),
    ('Quote: "Detail text." and "First body."', True),
    ('Quote: "Detail text." and "Other text."', False),
    ('Quote: "A rule nobody wrote."', False),
    ('Quote: "wrapped over two lines. ... A rule that is"', False),
    ('Quote: "Other text."', False),
    ('Quote:', False),
], ids=["wrapped", "bold-label-two-lines", "markdown-dropped", "ellipsis", "note-after",
        "two-quotes", "two-quotes-one-wrong", "invented", "out-of-order",
        "from-text-not-shown", "empty"])
def test_a_quote_counts_only_when_the_shown_text_holds_it(probe, line, found):
    code, envelope, _ = probe({"opus": {"records": stream(OPUS, text=answer_text(line))}})
    quotes = arm(envelope, "opus")["quotes"]
    assert [q["found"] for q in quotes] == [found]
    assert code == (0 if found else 1)


def test_none_is_a_valid_quote(probe):
    code, envelope, _ = probe({"opus": {"records": stream(OPUS, text=answer_text("Quote: NONE"))}})
    assert code == 0 and arm(envelope, "opus")["quotes"] == [{"text": None, "found": True}]


@pytest.mark.parametrize("text,said", [
    ('Q1.\nQuote: NONE', "Skill gaps"),
    ("Q1. yes\n\nSkill gaps\n- none", "Quote"),
], ids=["no-gaps-section", "no-quote-line"])
def test_a_missing_part_is_a_finding_and_the_answer_is_still_shown(probe, text, said):
    code, envelope, _ = probe({"opus": {"records": stream(OPUS, text=text)}})
    opus = arm(envelope, "opus")
    assert code == 1 and opus["status"] == "answered" and opus["answer"] == text
    assert any(said in f for f in opus["findings"])


def test_out_writes_one_file_per_answer(probe, tmp_path):
    probe({"opus": {"records": []}}, "--out", str(tmp_path / "answers"))
    assert [p.name for p in (tmp_path / "answers").iterdir()] == ["haiku.txt"]
    assert (tmp_path / "answers" / "haiku.txt").read_text(encoding="utf-8") == answer_text()


def test_the_plain_report_shows_answers_and_problems(probe, capsys):
    probe({"haiku": {"records": []}})
    sp.run_cli(["--questions", str(probe.questions), "--excerpt", f"{probe.skill}::Rules"], command=FAKE)
    out = capsys.readouterr().out
    assert "opus" in out and "Q1. It wraps." in out and "VOID" in out and "no init" in out
