# The skill listing: truncation, budget, what a session received

Reference page of `bitranox:meta-skill-writer`, read from its SKILL.md ("SKILL.md Structure").
SKILL.md holds the procedure; this page holds the detail it points at.

  - **The cut is a setting, not the documented 1024.** Claude Code keeps a description whole up to
    `skillListingMaxDescChars` (settings.json, default 1536) and truncates anything longer, so a
    description between 1024 and 1536 still arrives whole today and one under 1024 is not at risk
    from truncation. Stay under 1024 anyway: the default is a harness detail that can change, the
    commit gate (SKILL.md, "Measure the field") fails anything over 1024 whatever the harness delivers, and the 500-character
    target in SKILL.md is the margin worth aiming at.
  - **A description under every cap can still be dropped WHOLE.** When the available-skills listing
    as a whole runs over its character budget (sized by `skillListingBudgetFraction` of the
    context, default 0.01), every non-bundled entry falls back to its bare name and descriptions are
    restored by how often and how recently each skill was used, so a skill never invoked loses its
    description first. Length does not protect against this; a shorter description only costs the
    listing less.
    - The budget is `context_tokens * chars_per_token * skillListingBudgetFraction`, with
      `chars_per_token` 4 for some models and 3 for the rest. Over it, descriptions are restored in
      descending `usageCount * 0.5^(days_since_last_use / 7)`, so a skill nobody has used yet
      scores 0, loses its description first and stays unused. Anthropic's bundled skills are
      exempt.
    - **Fix it by raising `skillListingBudgetFraction`, never by trimming the description.**
      Trimming deletes the keywords the router matches on, and the budget is a ceiling, not a
      reservation, so raising it costs nothing when the catalogue is small. Size it for the
      smallest context you run: the same fraction buys a 200k-token model a fifth of what it buys a
      1M one. Uninstalling other plugins frees little, since their entries are usually already
      bare names. This plugin's SessionStart hook `skill-listing-budget.py` raises the user-level
      value in `settings.json` to fit the installed catalogue and never lowers it; a project that
      sets its own fraction in `.claude/settings.json` is left alone, so check that value there.
    - Confirm it in the session's `skill_listing` attachment (below): the skill's line is
      `- <name>` with no `: <description>` after it.

  - To see what a live session actually received, read that session's own `skill_listing`
    attachment from its transcript (a record whose attachment `type` is `skill_listing`, usually
    written only after the first prompt) and diff the entry for that skill against the field in the
    file. A bare name with nothing after it is a description the listing budget dropped.
    - **Where and how:** the transcript is the session's `.jsonl` under `~/.claude/projects/`.
      Parse it as JSON lines and select records with `type == "attachment"` and
      `attachment.type == "skill_listing"`. Take the latest `isInitial: true` record (one is
      written at startup and again after each plugin reload) and merge the `isInitial: false`
      deltas after it, which carry only the skills added since. In its `content`, each entry is
      `- <name>: <description>`; a description can run over several lines, so anchor on the names
      in `names`, not on every line starting with `- `.
    - **Pitfalls that report the wrong text:** grepping the transcript for the description's
      prose finds `tool_result` blocks from a session that READ the SKILL.md or a catalogue file,
      which describe the file on disk, not the listing; a delta read alone is not the installed
      set; a dispatched subagent's listing is in its own `subagents/agent-<id>.jsonl`, not in the
      parent transcript. The listing is built from the INSTALLED plugin, so a repo commit alone
      does not change it: check a session started after the new version was installed.
    - **Reading it from a hook or script:** a hook that reads its own session's transcript (a
      `UserPromptSubmit` router, for one) finds NO listing on the session's first prompt, because
      the first full record is normally written after that prompt (measured: 52 of 53 sessions
      that had one). Cache the last listing seen, per project since project skills differ, and
      fall back to it. Key entries by the full name in `names`: plugin skills are namespaced
      (`plugin:skill`), built-in, user and project skills are bare, and bare names collide across
      sources (`code-review` and `code-review:code-review` can both be listed). Other injected
      context sits in the same `attachment` channel under its own `attachment.type`
      (`deferred_tools_delta`, `nested_memory`, `hook_additional_context`, and more) and is read
      the same way.
