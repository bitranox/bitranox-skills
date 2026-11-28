# Review checklist: meta-skill-writer, size rule in tokens and the frontmatter field table (2026-11-28)

Change covered: "Token Efficiency" gains a token-based size rule (measure with
`claude --plugin-dir <dir> plugin details <plugin>`, split past about 10,000 on-invoke tokens, the
token figure decides, not the word targets) and a rule to put must-hold rules in the first 5,000
tokens. "Frontmatter (YAML)" drops "Only two fields supported" for a table of the other fields
Claude Code reads, each with its use case. The split recipe gains two bullets: run
`skill_decisions.py check` after repoints, and replace a table copying a shipped index page with
a name list plus a pointer. Four checklist lines follow suit.

Decisions: d-20261128-0b5dd24f, d-20261128-2f8cdf55, d-20261128-8e6453bd

## Evidence

- [x] Step 0b ran: `show meta-skill-writer --kind rejected,removed --full` (3 entries:
      history-file, probe-handback-from-subagent, gate-refuses-uncited-decline; none touches size
      or frontmatter) and `show meta-skill-writer`. The live rules lossless-split-recipe and
      references-split stay true; the new bullets extend the recipe, they do not change it.
- [x] Field list: read from the installed CLI 2.1.332's skill loader in the binary's embedded JS
      (a search for the field names, then the function that builds a skill from its
      frontmatter). Effects not visible there come from the 2026-11-26 research doc's reading of
      the skills doc. The table points readers at the skills doc to re-check after an upgrade.
- [x] Token command: `claude --plugin-dir ./plugins/bitranox plugin details bitranox` read the
      working tree (version 11.29.7 shown, textual ~10.3k after its split, 9,286 by claude -p);
      `--plugin-dir` after `plugin details` fails with "unknown option". meta-skill-writer reads
      ~29.8k before this change and ~31.9k after; it was already over 10,000, and [60] lists a
      second split pass for it.
- [x] RED on the pre-edit text (excerpt: Frontmatter, Token Efficiency, split recipe), opus and
      haiku, four questions: NOT IN TEXT for all four on both tiers (size command and split point,
      compaction survival, a user-only skill, a table copying an index page). Opus also called
      "only two fields" possibly stale.
- [x] GREEN on the edited text, same questions: both tiers answered all four from the new text
      (the command and the 10,000 trigger, the first 5,000 tokens, `disable-model-invocation:
      true`, a name list plus a pointer). Both flagged the word targets as a competing size rule;
      answered with "This token figure decides when to split; the word targets below are a
      writing aim for short process skills." and "(the estimate, as printed)".
- [x] Fix-round check (references/fix-round-checks.md) over the added lines prints nothing; the
      one pre-existing code span split across a line (`drive C: will not extend`) was rejoined
      while rewording that checklist line.
- [x] `skill_decisions.py check meta-skill-writer`: 0 findings.
- [x] Every claim about this repo checked: the prompt router and `hooks/skill_roster.py` read only
      `description` (skill_roster.py line 145), so the `when_to_use` row says so.

## Gaps declined

- The skills-over-MCP section of [70] is not part of this change; the user asked for the size
  rule and the frontmatter part ("do the frontmatter part of [70] too"). It stays open in [70].
- Probing what `context: fork`, `paths` and `disable-model-invocation` do in practice is [75],
  [80], [85] and the sweep [72]; the table's rows say "probe first" where the effect is unverified.
