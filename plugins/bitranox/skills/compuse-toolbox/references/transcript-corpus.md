# Walking the Claude Code transcript corpus by hand

Prefer `jsonl_grep`, `guard_replay` or `corpus_prompts`, which walk the whole tree and report how
many files they read; `guard_replay` also dedupes calls by `tool_use` id and `corpus_prompts`
prompts by record uuid. When you must hand-roll a walk or a search over `~/.claude/projects`, each
trap below fails as a plausible NEGATIVE or a slightly-off count, never as an error.

- **Walk recursively: `rglob("*.jsonl")`, never `glob("*/*.jsonl")`.** A main session's transcript
  sits at `<project>/<session>.jsonl`, but a SUBAGENT's sits two levels deeper at
  `<project>/<session>/subagents/agent-*.jsonl`. A shallow walk reads well under half the corpus,
  and it is the half where delegated work is narrated, so a search for something a subagent did
  comes back empty. (An `os.walk` that reports unreadable directories is better still: `rglob`
  skips one silently.)
- **Take the project from the first component under the root**:
  `path.relative_to(root).parts[0]`, never `path.parent.name`, which is `subagents` for a nested
  file.
- **Sanity-check the file count** against `find <root> -name '*.jsonl' | wc -l`; a disagreement is
  the only symptom a shallow walk gives.
- **Dedupe tool calls by `tool_use` id before tallying.** Resuming or forking a session writes a new
  file that begins with a copy of the earlier one, so one real call appears in several files and a
  per-file walk counts it once per copy, inflating the denominator. Skip a repeated id, but never
  collapse records whose id is MISSING, and report how many duplicates were dropped.
- **Report two denominators when a sweep measures a detector: every file, and the ELIGIBLE
  subset** that contains the detector's precondition at all (for example at least one recovery
  event), and say which one each figure uses. Many transcripts are stubs, a session that opened and
  went nowhere, and cannot hold a multi-step pattern, so a rate over the raw file count makes the
  detector look quieter, and a corpus-wide precision or coverage look better, than it is. Measure
  the stub share on your own corpus rather than assuming one:
  `find <root> -name '*.jsonl' -exec wc -l {} + | awk '$2 != "total" && $1 < 50' | wc -l`.
  As a rule of thumb, a rate or precision resting on fewer than about 30 eligible sessions is weak
  evidence, not a headline.
- **Task notifications are not `type: "user"` records.** A `<task-notification>` (a background
  command, agent, monitor or workflow finishing or failing) is stored as a `queue-operation` record
  with `operation: "enqueue"` (text in `content`) and as an `attachment` record of type
  `queued_command` (text in `attachment.prompt`). A scan of user records finds none and reads as
  "none happened".
- **Tell a notification's kind by the summary's OPENING words**: `Background command "..."`,
  `Agent "..."`, `Monitor ...`, `Dynamic workflow ...`, `MCP task ...` - match with
  `summary.startswith(...)`, never a substring anywhere in it. The envelope has no kind field, and a
  command whose summary merely mentions "agents" is otherwise filed as an agent failure.
- **A subagent's final report sent through `SubagentHandback` is a tool_use INPUT, not a text
  block.** It is the `message` of that call in an assistant record, so an extractor that reads
  only `type == "text"` blocks finds no report for an agent that delivered one (measured: none
  found for 11 of 11 finished agents). Use
  `transcript_tail.py --tool SubagentHandback --include-sidechain FILE`: every record of a subagent
  transcript is a sidechain record, and without the flag it prints nothing.
