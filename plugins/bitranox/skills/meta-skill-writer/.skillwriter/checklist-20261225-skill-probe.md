# skill-writer checklist - meta-skill-writer (skill_probe.py, 2026-12-25)

- [x] Change: `scripts/skill_probe.py` runs a text-only probe on opus and haiku from named excerpts
      of a file, at a git ref (`--ref`) or in the working tree. User decision 2026-12-13: build it.
- [x] Change: SKILL.md documents the script as the way to run a text-only probe and keeps the
      hand-built `claude -p` line only for a scenario that needs a tool or a project skill.
      `references/probe-validity.md` and `testing-skills-with-subagents.md` point at the script.
- [x] Decisions: d-20261225-44f0545f, d-20261225-ec2ea809, d-20261225-f15ea5a7
- [x] Decided beyond the defect: a `VOID` tier is re-run, never counted; the script does not judge
      whether an answer is right; a raw reply is not committed; a marker that fits several places
      is refused, not resolved to the first.
- [x] RED: the pre-edit text, 5 questions on opus and haiku (2 tiers, 1 run each). Both wrote a
      hand-built `claude -p` line, both said the CLAUDE.md cascade and memory reach the probe, and
      both answered NONE on what to do with an unclean session and on who checks the quotes.
- [x] GREEN: the final text, 6 questions on opus and haiku (2 tiers, 1 run each, no tier `VOID`).
      Both gave the two script commands with `--ref HEAD` on the RED side only, said that nothing
      of the user's reaches the probe, called a session with an MCP server `VOID` and re-ran it,
      read the reply on stdout or in `DIR/<tier>.txt`, and for a section the edit adds named the
      section around it on both sides.
- [x] RED and GREEN compared in both directions: every answer RED had right is still right in
      GREEN. One GREEN round lost an answer RED had (where the reply is found); the text now says
      it, and the final round has it on both tiers.
- [x] Skill gaps closed in the text: where a reply is printed, `PATH` relative to the current
      directory, a renamed heading, a new section with no old version, subsections, exit codes, how
      quotes are compared, `--ref` outside a repository, re-running one tier, where `!` lines
      stand, and that a hand-built run has none of these checks.
- [x] Skill gaps declined: `<plugin>` is the placeholder the whole skill uses, resolved from the
      base directory announced on invocation; how to remove an MCP server from a `VOID` run (the
      script already starts with `--safe-mode`, and the `VOID` line names the cause); the questions
      file's format, installing `uv` and the model ids (`--help` or general knowledge); how many
      runs per side and mixed results (the RED, GREEN and REFACTOR sections); whether a quote that
      is present also governs the answer (the text says to compare each answer).
- [x] Mechanisms checked by running them: with `--setting-sources project` a planted CLAUDE.md
      instruction and a planted memory instruction both reached the probe; with `--safe-mode`
      neither did, the login still worked, and the init record listed 0 tools and 0 MCP servers;
      `--tools ''` alone left MCP tools in place; plain `-p` printed only the reply to a Stop hook.
- [x] Both documented commands run from the shell, section form with `--ref HEAD` and line form,
      `--dry-run`: rc 0.
- [x] Script tests in `tests/test_skill_probe.py` run the script against a stand-in `claude`. Two
      batteries of one-line mutations, 30 over the whole script and 11 over the code that cuts an
      excerpt, each turned a test red.
- [x] `VOID` checked on real sessions, one haiku run each: a session with a built-in tool, one with
      MCP servers and one with memory were each `VOID` with that cause named; in one started with
      the user's hooks the hook was seen; the script's own flags gave an answered tier.
- [x] Width and fence check over the added lines printed nothing. ASCII only.
- [x] `skill_decisions.py check meta-skill-writer` reports 0 findings.
- [x] Size: on-invoke ~35.1k tokens against ~34.2k before (`claude plugin details`). The skill is
      past the split threshold with or without this change.
