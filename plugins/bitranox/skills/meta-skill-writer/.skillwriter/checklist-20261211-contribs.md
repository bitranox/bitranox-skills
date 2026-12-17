# skill-writer checklist - meta-skill-writer (queued contributions 2026-12-11)

Entries E011, E021, E104, E105, E170, E171, E172 (applied); E148 (applied after the user's
decision, superseding d-20261115-0a37a1d3); E051, E136 (already covered); E103 (not applied);
E155 (applied to CONTRIBUTING.md, the repo's plumbing doc).

- [x] Change: SKILL.md, outgoing-prompt check: a probe question must not reuse an example value of
      the text (E011). Decisions line: a `none -` reason names another skill, never its id
      (E104, E171). Headless probe command gains `--setting-sources project` plus a sentence on
      why (E172). The pointer to `references/probe-validity.md` counts six ways, and the
      Reference Files row lists the two new topics.
- [x] Change: `references/probe-validity.md` gains "A probe whose report reached nobody is a lost
      arm" (E021: collect every probe, recover a withheld report from the probe's transcript,
      re-run one that is missing) and "A headless probe runs the user's hooks" (E170, E172).
- [x] Change: `references/decision-ledger.md`: all three lists are required, `[]` when empty (E105).
- [x] Change: SKILL.md Step 0 gains the probe-delivery rule for skill-writing subagents (E148):
      probes deliver by SendMessage to the author's name and as final text; a coordinator
      forwards a stray probe report to its author and never acts on it.
- [x] Decisions: d-20261211-8c995fbe
- [x] GREEN (E148): a haiku baseline-probe given the new paragraph put the SendMessage-to-author
      line in its RED probe's brief and, as coordinator, forwarded a stray report without acting
      on it, quoting the deciding sentence for each.
- [x] Step 0b: `skill_decisions.py show meta-skill-writer` read before the first edit. The lost-arm
      paragraph names no cause for a failed hand-back, so it neither adopts nor contradicts the
      rejected entry on probe hand-backs from a subagent.
- [x] Mechanisms checked: repo-gate.py reads every id on a `Decisions:` line, a `none -` reason
      included (`_decisions_line_failures`, `_DECISION_ID_RX.findall` over the whole line);
      `skill_decisions.validate_entry` without `supersedes` returns "supersedes: must be a list of
      strings"; `claude --help` (2.1.345) says `--bare` reads only `ANTHROPIC_API_KEY` or an
      `apiKeyHelper`, never OAuth.
- [x] Measured: haiku `claude -p --tools ''` from a fresh directory, without and with
      `--setting-sources project`: 8 SessionStart hook events and 30 plugins against 0 hook events
      and 6 built-in plugins, both answering, no API key set. Without the flag the probe
      directory received `CLAUDE.md`, `CLAUDE.local.md` and `.remember/`; with it, nothing.
- [x] Executed the edited command literally (questions plus a text piped in, `--setting-sources
      project`, the `--disallowedTools` list, haiku): rc 0, 0 hook events, first assistant text
      block held the answer, probe directory and its project memory directory stayed empty.
- [x] Inherited, not re-measured: that a reused probe directory's `.remember/` notes are fed back
      by the next run's SessionStart (from the contributing session's report).
- [x] RED, coverage against the pre-edit text (`git show HEAD:`): `setting-sources`,
      `also uses as an example`, `a none - reason included`, `lost arm`, `runs the user's hooks`,
      `All three lists are required` each 0 hits; each 1 or more after.
- [x] GREEN: one haiku text-only probe (baseline-probe) with the edited sections and five
      scenarios. It changed a glibc example rather than send an echoing question; wrote
      "Decisions: none - the governing decision is recorded in the coding-consistency ledger"
      with no id; scored a missing probe as missing and re-ran it; chose
      `--setting-sources project`, a fresh directory per arm and rejected `--bare` for a login;
      gave `"supersedes": []` and `"refs": []`, each with a direct quote.
- [x] Skill gaps: "still inherits the cascade" read as contradicting "plugins and hooks do not
      load"; closed with "Hooks and plugins aside". Where the agent id comes from; closed (the id
      the dispatch result names). A re-probe of the two changed questions quoted the new lines
      and scored a withheld report as recover-then-re-run. Declined: which of example or question
      to change (either satisfies the rule); a rule entry's non-empty anchors (stated in
      decision-ledger.md under `rule`).
- [x] Probe hand-backs: all five probes here returned "ended without delivering a report" while
      this dispatching agent was running; each report was read from the probe's transcript.
- [x] Width and fence check over the added lines printed nothing; paragraph after each insertion
      read; the count word of the probe-validity pointer updated (four to six).
- [x] `skill_decisions.py check meta-skill-writer` reports 0 findings. ASCII only.
- [x] Size: on-invoke ~34.1k tokens before and after (`claude --plugin-dir plugins/bitranox
      plugin details bitranox`); the skill was already past the split threshold, the additions
      are about 1.1k characters in SKILL.md, the rest went to reference pages.
