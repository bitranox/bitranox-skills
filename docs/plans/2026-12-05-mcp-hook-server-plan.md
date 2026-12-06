# [87] PreToolUse dispatch in a resident MCP server (bitranox-skills) - Implementation Plan

Mode: cheap

## Context
User 2026-12-05 18:40: "ich denke die implementierung lohnt sich - plane das, mit dem cheap plan
executor". Backlog [87] in bitranox-skills. Evidence: docs/plans/2026-12-05-mcp-tool-hook-spike.md
(spike [20], on origin/master 511bf5a2, plus the unpushed import-once addendum 3aeee2a7): on the
Windows dev VM the PreToolUse dispatch costs 834 ms per Bash call as a command hook, 160 ms in a
resident MCP server, 105 ms with code cache + preload; importing each script once and calling only
its entry per event cut the warm in-process dispatch further 44 -> 29 ms (Windows), 9 -> 5 ms
(Linux) with identical answers. Transport is not the cost (http loopback 33 vs stdio 35 ms).

User decisions (AskUserQuestion, 2026-12-05):
- Failure: "Offen + Warnung" - fail-open like today's dispatcher crash, but visible: the server
  writes a heartbeat per call; the UserPromptSubmit dispatcher (stays a command hook) warns per
  prompt "bitranox guards inactive" when matched tool calls ran without a heartbeat. No
  onFailure "block" (the repo rule: a hook never wedges a turn).
- Rollout: "Direkt ersetzen" - the PreToolUse command hook is replaced by the mcp_tool hook in one
  MINOR release. Only PreToolUse moves; every other event stays a command hook.

Execution: bitranox:process-agents-subagent-driven-development, cheap mode (implementer per task,
no per-task review; lens review before Task 1; final 11-lens review + failure-modes review).

## Global Constraints
- Repo: bitranox-skills, PUBLIC. Work in a worktree from origin/master (after 3aeee2a7 is pushed,
  or branch from it). Never touch the main checkout (a peer's handover.md + local commit acde99eb).
- No hostnames, no absolute machine paths in committed text ("the Windows dev VM").
- Hook code: Python >= 3.14, pure standard library, pathlib, `encoding="utf-8"` on every open,
  LF endings; launched only through `plugins/bitranox/hooks/run-python.sh` (CLAUDE.md:41-73; its
  probe order, floor and cygpath conversion stay unchanged).
- A hook never wedges a turn: every server failure answers "{}" (no opinion) or a non-blocking
  error, never a block by accident. A refusal stays a JSON deny named `[bitranox: <script>]`.
- Behaviour parity: for every event the resident path returns the same merged answer as today's
  `hook_dispatch.py` (exit codes, deny reasons, additionalContext, systemMessage), including each
  script's own `if __name__ == "__main__":` semantics (42 scripts turn an exception into a silent
  exit 0 there; 13 do not).
- Every shipped .py has sibling tests (hooks/tests, `_HOOK_MODULES` for hyphenated modules);
  decisions go into the module docstring's `Decisions:` block, each pinned by a test.
- Gate: `env -u VIRTUAL_ENV uv run --with pytest --with PyYAML --with lxml --with defusedxml
  --with ruamel.yaml --with httpx2 python -m pytest plugins/bitranox/hooks/tests/ -q` green on
  every commit; the pre-push `repo-gate.py --pre-push` green before any push.
- Commits: message via `git commit -F <file>`, no Claude/AI attribution of any kind, stage in a
  separate call, no pathspec on the commit. No merge, bump, release or push inside a task except
  where a task says so; push only on the user's explicit go.
- Version: one MINOR bump, already taken with Task 1 (11.40.0 -> 11.41.0, commit 2a42d0e0: the
  repo's commit gate refuses a plugins/ change at the fork-point version). Later tasks extend the
  11.41.0 CHANGELOG section; Task 6 bumps only if origin moved past 11.40.0 meanwhile
  (`bump_version.py --merge`).

## Design summary (what the tasks build)
- `hook_dispatch.py` gains a RESIDENT runner: each listed script is loaded once as module
  `_bitranox_hook_<stem>` (prefix avoids the `sibling-ledger.py` / `sibling_ledger.py` clash); its
  top level minus the `if __name__ == "__main__":` block runs once; the guard block's BODY is
  compiled separately (AST, filename = the script) and executed per event in the module's
  namespace inside the existing `_isolated(...)`, so `sys.exit(main())`, `raise SystemExit` and
  each script's try/except wrapper behave exactly as in a process. A fingerprint of the hooks
  dir (name + mtime_ns of every *.py, one `os.scandir`) is checked per event; any change evicts
  every cached hook module AND every helper module whose `__file__` lies in the hooks dir from
  `sys.modules`, so edited helpers (shell_text, repo-gate.py, commit-tell-sweep.py) reload too.
  Never evicted: `__main__`, hook_server, hook_dispatch and the server's own helpers; a change to
  one of those makes the server exit after answering, so Claude Code restarts it on the next
  call. Each hook module is registered in `sys.modules` under its name BEFORE its top level runs
  (five scripts define dataclasses). A top level that raises is stored and replayed as that
  script's HookRun (rc 1, traceback) on every event until the fingerprint changes, so only the
  scripts that import a broken helper fail, each named. Preload runs inside
  `_isolated(script, b"")`. A scandir OSError keeps the cached modules and reports the error.
  The process path (`run_script`) stays for the command-hook events and as the parity oracle.
- `hooks/hook_server.py`: stdlib JSON-RPC 2.0 stdio MCP server (initialize, tools/list,
  tools/call, ping), one tool `pretooluse`. Started by the plugin's `.mcp.json` (server name
  `hooks`, i.e. `plugin:bitranox:hooks`) as `bash run-python.sh <hooks>/hook_server.py` (CLI mode,
  not `--hook`). At start: move fd 0 AND fd 1 aside (requests are read only from a private dup
  of the original fd 0, JSON-RPC writes go only to a private dup of the original fd 1; fd 0 then
  points at os.devnull, fd 1 and sys.stdout at stderr, so no hook child can read or corrupt the
  protocol), read and write those private fds as BYTES with explicit UTF-8 and LF, sit in a
  neutral directory between events (the plugin data dir or home, never the session cwd: a
  process cwd locks the directory on Windows), preload every PreToolUse script. Per call:
  rebuild the event from the substituted fields into a typed `HookCallInput` record
  (`${tool_input}` arrives as a JSON string; a field that is absent or substituted as "" is
  DROPPED, so the rebuilt event has the same key set as the stdin event), chdir to the event's
  `cwd` (a missing cwd: its nearest existing ancestor; restored by `_isolated`), honour
  `BITRANOX_HOOKS_OFF`, run the resident dispatch, write the heartbeat, answer the merged stdout
  or "{}". "{}" means only "no opinion" or hooks off: an internal server exception answers
  `isError: true` with one line "bitranox hook server: <ExceptionType> in <stage>" (still
  fail-open, but the transcript records a hook error). Stderr carries exception type and stage
  only (amended, see "Amendments after the final review"); payload text, Answer.stderr and tracebacks only under an explicit debug
  variable (stderr may persist in Claude Code's MCP logs). Request lines are capped at 64 MB
  (past it: isError "event too large to check"). The server exits on stdin EOF and on SIGTERM
  or KeyboardInterrupt, abandoning the current answer cleanly.
  Concurrency: one session's subagents send PreToolUse events concurrently to the one server,
  so the reader thread never runs a dispatch itself. Each request is served on a worker
  thread; the resident dispatch holds one lock (hook_dispatch swaps process-wide state).
  An event for which `repo_gate_hook.is_gated_event` is true (minutes-long gate) and any event
  that cannot take the lock within a bounded wait run instead as today's command path in a
  child process (`hook_dispatch.py --event=PreToolUse` with the event on its stdin, parity by
  construction), without the lock. So a slow gate never queues other calls toward the 600 s
  hook timeout.
  Tool description: "Internal: called by the bitranox PreToolUse hook. Never call it directly."
- Heartbeat: `<claude config dir>/bitranox/hook-server/<session_id>.json` (via `claude_paths.py`;
  session_id validated against sibling_ledger's plain-name pattern), a versioned record
  {version, pid, at_epoch, status ok|error, answered_ids}, written atomically (temp + replace)
  and read through one parser in server and checker; written only for a request whose
  hook_event_name is PreToolUse and that carries a tool_use_id. New UserPromptSubmit script
  `hook-server-heartbeat.py` (dispatch.json entry), keyed on per-tool_use evidence first: a
  PreToolUse `hook_non_blocking_error` or `hook_cancelled` attachment that names
  `plugin:bitranox:hooks` (exact text per Task 0), in the main transcript AND in this turn's
  subagent transcripts; second signal, a matched tool_use whose id is not in answered_ids or a
  heartbeat with status error. Either adds a systemMessage "bitranox guards inactive: the hook
  server did not answer ..." naming the debug-log check. Silent otherwise. Reads backwards
  from EOF in fixed blocks to the last typed prompt, with a byte cap (cap reached: report from
  the newest records read; amended, see "Amendments after the final review"). The matched-tool set comes from hooks.json via hook_registrations, never a second
  hand-written list. Prunes heartbeat files older than 7 days.
- hooks.json PreToolUse group: one `type: "mcp_tool"` handler, `server: "plugin:bitranox:hooks"`,
  `tool: "pretooluse"`, `input` = hook_event_name, tool_name, tool_input, cwd, session_id,
  transcript_path, permission_mode, tool_use_id, agent_id, agent_type (all `"${...}"`), no
  onFailure. Same matcher as today. The dispatch core gets a stream-free entry
  `dispatch_event(payload: bytes, *, runner) -> Answer` (exported in `__all__`; `main()` calls
  it), which Task 2 uses by that name.

## Tasks

### Task 0: Probe the harness premises (no shipped code)
Files: docs/plans/2026-12-05-mcp-tool-hook-spike.md (append section "Premises for [87]").
Using a throwaway plugin dir (scratch, outside the repo) loaded with `claude -p --setting-sources
project --model haiku --plugin-dir <dir> --debug-file <log>`, measure on Linux AND on the Windows
dev VM, and record each answer with its instrument:
1. Does a plugin `.mcp.json` expand `${CLAUDE_PLUGIN_ROOT}` in `command`/`args`/`env`?
2. Does `command: "bash"`, `args: ["${CLAUDE_PLUGIN_ROOT}/hooks/run-python.sh", ".../x.py"]`
   start a stdio server on both OSes (Git Bash on Windows)?
3. Which of CLAUDE_PROJECT_DIR, CLAUDE_PLUGIN_ROOT, CLAUDE_CONFIG_DIR, CLAUDE_CODE_SESSION_ID
   the server process sees, and its cwd, versus a command hook in the same session.
4. With the server killed before the first call, whether the debug log shows a WARN and the
   tool call proceeds (already measured on Linux in the spike; repeat on Windows).
5. Which bash ran the server (log $BASH, `uname -s`, sys.platform at start), on a Windows host
   WITH WSL installed (System32\bash.exe present; install or find one if the dev VM lacks it).
6. Whether user variables reach the server: one arbitrary variable (BITRANOX_PROBE=1),
   VIRTUAL_ENV, BITRANOX_HOOKS_OFF and the skill-edit bypass variable, set in the launching
   shell, compared with a command hook in the same session.
7. What `${tool_use_id}`, `${agent_id}`, `${agent_type}` substitute to in the main session
   (absent field: "" or literal text?) and inside a subagent; whether a command containing the
   literal text `${cwd}` reaches the server byte-identical to the transcript's tool_use input.
8. Whether a subagent's Bash call reaches the server (same pid) and is denied for `find /`; the
   same for a Workflow agent; after /clear (new session_id) the guards still deny; one
   interactive (not -p) session.
9. Concurrency: two or more background subagents issue Bash calls at the same moment; record
   whether two tools/call requests are ever in flight together (server-side timestamps).
10. The exact transcript attachment an mcp_tool failure leaves on this version (server cannot
    start; server killed mid-call): attachment type, toolUseID, the stderr text naming the
    server.
11. Where the server's stderr lands and whether it persists without --debug; whether
    `pretooluse` shows in the model's tool list; whether `--strict-mcp-config` keeps the server
    from starting.
12. On Windows, after the session ends, whether any server python process remains.
STOP (BLOCKED) if 1 or 2 fails, if the Windows server runs under WSL's bash (5), if a user
variable does not arrive (6), or if a subagent's call does not reach the server (8): each changes
the launch design and is the user's decision. 9-12 only inform Tasks 2-3.
Commit: "docs: record the hook-server launch premises for [87]".

### Task 1: Resident runner in hook_dispatch.py
Files: plugins/bitranox/hooks/hook_dispatch.py, hooks/tests/test_hook_dispatch_resident.py.
Build the resident runner described in the design summary as a small class (e.g.
`ResidentRunner` with `run(script: Path, payload: bytes) -> HookRun`, `preload(scripts)`), and
let the dispatch core take the runner as an injected callable (default: today's `run_script`).
Export the new public names in `__all__`. Decisions block entries: module naming, guard-block
execution, fingerprint reload, serial execution. Tests (TDD, each proven RED first):
- parity: every dispatched PreToolUse group on the same sample events as
  `test_registered_groups_answer_as_separate_processes` gives identical merged answers through
  the resident runner and through `run_script` (>= 100 comparisons, >= 1 exit 2);
- a script whose guard swallows an exception answers rc 0; one without answers rc 1;
- `sibling-ledger.py` and the helper `sibling_ledger` both importable afterwards;
- editing a helper (tmp copy of the hooks dir) changes the next answer (reload works);
- module state: two events in a row with different commands give the answers a fresh process
  gives (run the parity set twice in one runner, in a different order the second time);
- the parity loop takes the PreToolUse script list from dispatch.json directly, not from the
  hooks.json command group (Task 4 removes that group);
- a hook module holding a `from __future__ import annotations` dataclass runs (registration
  before exec);
- a helper with a syntax error: only the scripts importing it answer rc 1, each named, and the
  others still answer; after the fix (mtime change) they recover;
- an mtime change of hook_dispatch.py leaves `sys.modules["__main__"]` intact;
- `dispatch_event(payload, runner=...)` exists, is in `__all__`, and `main()` uses it;
- memory after 50 fingerprint changes levels off (peak RSS at 25 and 50 within 10%).

### Task 2: The MCP server
Files: plugins/bitranox/hooks/hook_server.py, hooks/tests/test_hook_server.py.
Build the server per the design summary (the spike's scratch server.py is a model, not code to
copy blindly). Tests over a real stdio pipe: initialize/tools/list/tools/call/ping; a deny for
`find / -name x`; "{}" for `echo hi`; `isError: true` plus one stderr line when the dispatch
raises; `BITRANOX_HOOKS_OFF=1` -> "{}"; a script printing to fd 1, and a child process writing to
stdout, do not corrupt the JSON-RPC stream; a script spawning `cat` (reads stdin to EOF) is
followed by a second request answered within 2 s; a non-ASCII command (`git commit -m "Größe"`
plus a command with an em dash, built with chr(0x2014) in the test) gives the same answer as the
process path; cwd of the event is applied and restored, a removed cwd falls back to its nearest
existing ancestor, and between events the server's cwd is the neutral dir; heartbeat record
written (version, status, answered_ids) only for PreToolUse requests with a tool_use_id; a planted
secret-looking command never reaches server stderr by default; malformed JSON line ignored;
notification (no id) gets no reply; closing stdin ends the process within 2 s; a 65 MB request
line answers isError without growing past the cap; a gated event (repo-gate) runs in a child
process while a second request is answered meanwhile; an absent field (tool_use_id missing) gives
a rebuilt event with the same key set as the original.
Key-coverage test, derived by AST: every event key any PreToolUse script or helper reads
(`event.get("...")`, `event["..."]`) is in the hooks.json mcp_tool input list (fails when a
future script reads a key the list does not carry).
End-to-end parity test: full stdin event -> projected through the input template the way
Claude Code substitutes it -> server rebuild -> resident dispatch, compared with the process
dispatch of the original event, over the Task 1 sample set.
The fd tests and the non-ASCII test also run on the Windows dev VM (the gate runs on Linux only).
Also fix in the resident runner (Task 1 finding): repo-gate-hook.py inserts the hooks dir into
sys.path once per reload, so a long-lived server grows sys.path; the runner restores sys.path
after each script run (or dedups it), with a test that 50 reloads leave sys.path unchanged.
Task 0 measured three subagent tools/call requests in flight at once (Linux), so the worker
threads and the lock of the design summary are required, not optional.

### Task 3: Heartbeat check on UserPromptSubmit
Files: plugins/bitranox/hooks/hook-server-heartbeat.py, hooks/dispatch.json,
hooks/tests/test_hook_server_heartbeat.py, conftest `_HOOK_MODULES` entry.
Per the design summary. Task 0 measured that a server dying mid-call leaves a record saying only
"Connection closed", without the server name, and a server that never connects says "MCP server
'plugin:bitranox:hooks' not connected": match the exact texts in docs/plans/2026-12-05-mcp-tool-
hook-spike.md "Premises for [87]", and treat a nameless "Connection closed" on a PreToolUse
mcp_tool hook record as this server's when the plugin registers no other mcp_tool hook. Tests: a
PreToolUse `hook_non_blocking_error` / `hook_cancelled` attachment with those texts ->
systemMessage; matched tool_use id missing from
answered_ids -> systemMessage; heartbeat status error -> systemMessage; every matched id
answered -> silent; a plain server kill BETWEEN calls (restarted, nothing unchecked) -> silent;
no matched tool since last prompt -> silent; unreadable transcript -> silent (never wedge); a
subagent's unanswered Bash call in this turn's subagent transcript -> systemMessage; a 50 MB
transcript stays within bounded time and memory (byte cap); a session_id that is not a plain
name builds no path; heartbeat files older than 7 days are pruned.
User decision 2026-12-06 (AskUserQuestion, L6-1): "Auch am Turn-Ende (Empf.)": the same
check also runs from the Stop dispatch (second dispatch.json entry), so a long autonomous turn or
a `-p` run shows the warning at turn end. Each unchecked tool call is reported once: a call the
Stop check reported is not reported again on the next prompt (test). The heartbeat record and
its parser live in hook_server.py (Task 2): import them from there, never a second parser.

### Task 4: Wire it up
Files: plugins/bitranox/.mcp.json (new), plugins/bitranox/hooks/hooks.json,
hooks/hook_registrations.py, hooks/tests/test_hooks_json_shim_mode.py,
hooks/tests/test_hooks_json_matchers.py, hooks/tests/test_hook_dispatch.py (registration-shape
tests :437-494, :565), test_hook_registrations.py, test_architecture_hook_table.py,
test_hook_docstring_registrations.py, the architecture hook table doc, CLAUDE.md lines that say
every registration launches the shim.
Replace the PreToolUse command group with the mcp_tool handler; teach `hook_registrations.py` an
mcp_tool handler (server/tool instead of command) and update every test that assumed a command;
the one-registration-per-event rule still holds.
A test pins that the hooks.json mcp_tool `input` keys equal `hook_server.INPUT_FIELDS` (Task 2).
Task 2 found that newer upstream docs say an MCP answer that is too large, or carries no text,
makes Claude Code refuse the PreToolUse call: probe it once and bound the answer size if so.
Launcher (user decision 2026-12-05, AskUserQuestion "Launcher-Paar (Empf.)"; Task 0 measured
that Windows starts an MCP stdio server through cmd.exe, where a bare `bash` does not resolve):
`.mcp.json` sets `command: "${CLAUDE_PLUGIN_ROOT}/hooks/hook-server"` (no extension). On Linux
and macOS `hooks/hook-server` is a POSIX sh script (committed mode 100755) that execs
`run-python.sh <hooks>/hook_server.py`. On Windows cmd.exe resolves it through PATHEXT to
`hooks/hook-server.cmd`, which finds Git's bash.exe from the location of `git` on PATH
(`<git>\..\..\bin\bash.exe`, then the standard Git for Windows install dirs), never a bare
`bash` (that could be WSL's), and runs run-python.sh with it; no Git bash -> one stderr line
naming the problem and exit 1. FIRST, before building the rest of Task 4, probe on the Windows
dev VM with a no-prompt session (no model call needed; the VM account's weekly limit runs to
Dec 10): does Claude Code apply PATHEXT to an extensionless absolute command path? STOP and
report if not (then the user decides again). Tests: both launchers start a stub server on
their OS; the .cmd finds bash from a fake git layout; a missing Git gives the stderr line.
`hook_registrations` yields the mcp_tool PreToolUse group with its dispatch.json scripts in the
same row shape; test_hook_registrations asserts the PreToolUse row count is unchanged before and
after. Also update every other consumer of `registrations()` / `dispatch_groups()` or of
hooks.json's command shape: test_refusal_footer.py, test_toolbox_nudge.py (:301, :1348),
test_reformat_md_tables.py, test_block_cmd_if_chain.py, test_missing_mechanism_nudge.py,
test_enter_worktree_first_refusal.py, test_withheld_report_nudge.py, test_user_decision_log.py,
test_grep_ignored_empty_nudge.py, test_harness_checks.py, test_hook_event_entries.py,
test_config_edit_guard.py, test_arbitrary_sleep_nudge.py (re-grep `registrations()\|
dispatch_groups()\|hooks.json` uncapped before starting). Non-test code: harness_checks.py
(:369, :547) verifies .mcp.json's command and args resolve instead of skipping a handler with
no command; skills/compuse-toolbox/scripts/hookbench.py refuses (exit 2) an arm with an mcp_tool
handler it cannot run, rather than measuring zero handlers; skills/meta-skill-audit/scripts/
audit_skills.py (:611) reads mcp_tool handlers too; repo-gate.py's JSON-valid list (:302) gains
.mcp.json.
Task 3 carries: `hook_registrations.unreadable()` must accept an mcp_tool handler (its command
is "", so today it would be flagged); Task 3 already added `McpToolHook` / `mcp_tool_hooks()`
to hook_registrations.py, build on them rather than adding a second reader.

### Task 5: Live verification on both OSes
Files: docs/plans/2026-12-05-mcp-tool-hook-spike.md (section "[87] as built").
With the branch's plugin dir: interleaved 5 rounds of old (origin/master plugin) vs new on Linux
and the Windows dev VM, 10 echoes + the `find /` per session (the spike's runner.py /
analyze_gap.py method, per-event gap measure); every session must deny the `find /`; report run
medians, separation, first event. Fault checks, each with its expected outcome: (a) server
unable to start (hook_server.py renamed in the --plugin-dir copy), then a Bash call -> warning
on the next prompt; (b) server killed while a call is in flight (a test script that sleeps) ->
warning; (c) plain kill BETWEEN calls -> restarted, NO warning. Also measure the fingerprint
cost per event on the Windows dev VM with the plugin loaded from the SMB share. STOP if the new
arm is not separated faster on Windows.
Task 3 carries: in fault check (b) record the exact
`hook_cancelled` command string of a cancelled mcp_tool hook (the check matches
`"<server>/<tool>"`, a shape seen only on `hook_success`), and in one session make the server
answer isError and record how the transcript stores it; fix the check if either differs.
The Windows arms need model calls, and the VM account hit
its weekly limit (resets Dec 10, 05:00 Europe/Berlin, measured in Task 0): run the Linux part
first, then wait for the reset or for the user to log the VM into an account with quota.

### Task 6: Release prep (no push)
Files: CHANGELOG.md, plugin.json + pyproject.toml via bump_version.py, OPEN-WORK.md.
Complete the 11.41.0 CHANGELOG section (bump again only per the Version constraint); close [87]
in OPEN-WORK.md (delete its line,
reason in the commit message); full gate green. Push only after the user's go.
CHANGELOG and docs/installation.md, docs/reference.md, docs/architecture.md state what an
operator now has to know: the server shows in /mcp as plugin:bitranox:hooks; a managed
allowedMcpServers / deniedMcpServers policy or --strict-mcp-config can keep it from starting
(guards then off, warning shown); after a plugin update a running session keeps the old server
until it restarts; heartbeat files live under <config>/bitranox/hook-server/ and are pruned
after 7 days.

## Amendments after the final review (2026-12-06)
- Server stderr names the exception type and the stage, not the script: a script's own failure is
  answered by the runner inside the merged answer, not raised to the server, and a script name
  would be one more piece of per-call text in logs Claude Code keeps without --debug.
- Byte cap reached before the turn's prompt: the check reports from the records it did read (the
  turn's newest, each with every record after it) instead of staying silent, so a long
  autonomous turn still shows the warning at its end; the subagent window starts at the oldest
  timestamp read. "Not known = silent" had added an exception the user's answer never carried.
- The pretooluse tool serves only hook_event_name PreToolUse (isError otherwise): it is in the
  model's tool list, and arguments naming Stop would have run Stop's scripts in the server.
- The keep set ("the server's own helpers") is computed from the server's imports at start, not
  listed by hand.
- Accepted debt M1: two server processes for one session id (`claude --resume <id>` in two
  terminals) overwrite each other's answered_ids; hook_success records still count as answered.
- Accepted debt M2: two concurrent checks of one session (same two-process case) can lose
  reported.json keys, so a call can be warned twice; one Claude process never overlaps them.
- Accepted debt M5: a restart after a change in a --plugin-dir tree waits at most 10 s for calls
  in flight, so concurrent subagent calls routed meanwhile can get "Connection closed" and run
  unchecked (fail-open, then warned); an installed plugin update changes the root, not the files.

## Verification (end to end)
- Full hooks test suite green (gate command above) and `repo-gate.py --pre-push` green.
- Task 5 numbers: new arm separated faster than old on Windows; all sessions deny `find /`.
- Warning observed live for a server that cannot start and for a kill mid-call; no warning
  for a kill between calls.
- Parity tests (Task 1) pass with >= 100 comparisons and no difference.
