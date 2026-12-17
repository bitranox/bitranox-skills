# Probe arms that mislead

Reference page of `bitranox:meta-skill-writer`, read from its SKILL.md ("RED: Write Failing Test").
SKILL.md holds the procedure; this page holds the detail it points at.

**An inert probe agent type bounds TOOLS, not CONTEXT.** Stripping Bash, Read and Write stops an
agent exploring its way to the answer; it does not stop it already knowing. A dispatched subagent
still inherits the CLAUDE.md cascade and always-loaded memory index of the machine it runs on, so
when the lesson under test is ALREADY recorded there, the RED cannot fail honestly. Check that
before trusting it with `redcheck --corpus-cascade <dir>` from
`bitranox:process-test-driven-development`, which assembles that machine's cascade and memory fact
bodies itself and names the document that already teaches your scenario. Read a hit as strong
evidence once you have opened the named document and seen it state the claim (a hit is a term
overlap, not a reading), a clean result as only "not caught", and exit 2 with `data.unchecked` true as "the
corpus was empty, nothing was checked". If it is inherited, either make the coverage check against the skill FILE the
evidence (a text check of the artifact, immune to inherited context) or de-telegraph the
behavioural arm into a domain that text does not teach - and state in the review artifact which
route you took. A RED that does not flip is a reportable outcome, not a reason to escalate the
scenario until something fails.

**The probe can also fetch the skill under test.** The `baseline-probe` agent drops Bash, Read,
Write and Edit but keeps the Skill tool, so when the skill is installed a "no skill" arm can load it
and answer from the shipped text. For a NEW skill, test a draft that is not installed yet. For an
EDIT, the old version stays installed, so that arm measures the old text, not a no-skill baseline:
make the coverage check against the skill FILE the evidence, run on the pre-edit text (`git show
HEAD:<path>`). That holds for EVERY file the RED arm is shown, not only SKILL.md: a RED fed the
pre-edit SKILL.md beside a reference file you already edited has been handed the fix, so take each
companion file from `git show HEAD:<path>` too. Naming the skill off-limits in the prompt is prose
and does not bind. In a RETRIEVAL or GREEN arm it is worse than weak, it inverts the result: when
the tool under test lives inside that skill, the agent finds the right row and still answers NONE,
because it may not open the skill to produce a command. There, drop the off-limits line, say the
index in the message is complete and no tool call is needed, show the whole row including its
invocation column, and ask which row it would REACH FOR rather than for a verified command. Decide
the guard per arm instead of reusing one prompt, and record a void arm as void in the review
artifact: a contaminated arm manufactures a pass, an inverted one a failure, and both look like
data. A GREEN arm with the edited text pasted in can load the installed OLD version the same way, so
tell it the pasted text is the skill under test and check every quote it returns against the pasted
text.

**When the arms tie on the ACTION, read their REASONS.** A RED and a GREEN that choose the same
action read as "no gap", the cheapest conclusion there is, and nothing in either transcript flags
it. Check each arm's stated justification against the system as it was for THAT arm: the pre-edit
text, and the pre-change code when the change touched code too. A RED that reaches the right action
through a belief the old text or code does not support got lucky, and the next question in the
same area inverts it. That false belief is the finding: it names exactly what the old text failed
to tell the reader, and it can show that a code change, not the doc edit, is what made the reader's
natural assumption true. Record the tie and both reasons as they are; do not escalate the scenario
until an arm fails.

**A description or routing rewrite cannot be A/B-tested live where the skill is installed.** A
probe asked "given only this description, should the skill load?" answers from the installed
description and the machine's own context beside your candidate, and silently prefers them;
telling it to judge from the prompt alone does not bind, and an inert agent type bounds tools, not
context. Take the evidence from a text check of the candidate instead (it fits the cap, keeps every
distinctive keyword, covers every listed tool) and record routing as unverified in the review
artifact. A live routing answer can come only from a machine that does not have the skill
installed. The discoverability check under Deployment is a different question: it tests the text
that shipped, not a candidate against it.

**A probe whose report reached nobody is a lost arm, not evidence.** A probe hands its report back
to the agent that dispatched it, and that hand-back can fail ("the agent that spawned you is no
longer running", or a result saying no report was delivered). Collect every probe before you go
on: await each one in the foreground, or stay in your turn until every probe you dispatched has
reported, and tick each report off the list of probes you sent. When a hand-back failed, look for
the report in that probe's own transcript, `<session id>/subagents/agent-<agent id>.jsonl` in the
session's project directory (the agent id is the one the dispatch result names; the report is its
last message), before anything else. A probe whose report you
cannot find is missing: do not count it as a pass or a failure, do not fill its cell from a
summary, and re-run it.

**A headless probe runs the user's hooks.** A `claude -p` run loads the user's settings and plugins
by default, so their SessionStart, Stop and capture hooks run inside the probe: a self-improve or
Stop gate can turn the probe into a capture session that writes memory files and answers that
instead of the question, and SessionStart hooks write files such as `CLAUDE.md`, `CLAUDE.local.md`
and `.remember/` into the probe directory. Run probes with `--setting-sources project` from a
probe directory with no `.claude/settings.json`: the user's plugins and hooks then do not load,
while the subscription login still works. Measured on haiku: 8 SessionStart hook events and 30
plugins without the flag, 0 hook events and only the built-in plugins with it, both answering.
`--bare` also skips hooks, but it accepts only an API key (`ANTHROPIC_API_KEY` or an
`apiKeyHelper`), never the login. Use a fresh probe directory per arm: a reused one keeps the
`.remember/` notes of the earlier run, which the next run's SessionStart feeds back in, so a GREEN
arm can see what the RED arm wrote. Before and after each arm, check that the probe directory and
`~/.claude/projects/<probe dir's dashkey>/memory/` hold no files the arm wrote.
