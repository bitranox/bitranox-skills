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
- Version: one MINOR bump at the end (Task 6) via `bump_version.py --part minor --changelog`.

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
  The process path (`run_script`) stays for the command-hook events and as the parity oracle.
- `hooks/hook_server.py`: stdlib JSON-RPC 2.0 stdio MCP server (initialize, tools/list,
  tools/call, ping), one tool `pretooluse`. Started by the plugin's `.mcp.json` (server name
  `hooks`, i.e. `plugin:bitranox:hooks`) as `bash run-python.sh <hooks>/hook_server.py` (CLI mode,
  not `--hook`). At start: move fd 1 aside (JSON-RPC writes go to a private dup of the original
  fd 1; fd 1 and sys.stdout point to stderr), preload every PreToolUse script. Per call: rebuild
  the event from the substituted fields (`${tool_input}` arrives as a JSON string), chdir to the
  event's `cwd` (restored by `_isolated`), honour `BITRANOX_HOOKS_OFF`, run the resident dispatch,
  write the heartbeat, answer the merged stdout or "{}". Any exception -> log to stderr, answer
  "{}". Serial by design (hook_dispatch swaps process-wide state; parallel calls arrive serially,
  measured).
- Heartbeat: `<claude config dir>/bitranox/hook-server/<session_id>.json` (via `claude_paths.py`),
  holding the last call's time and pid. New UserPromptSubmit script `hook-server-heartbeat.py`
  (dispatch.json entry): reads the transcript since the previous user prompt; if any tool_use of
  a PreToolUse-matched tool ran and the heartbeat is missing or older than that tool_use, it adds
  a systemMessage "bitranox guards inactive: the hook server did not answer ..." naming the
  debug-log check. Silent otherwise.
- hooks.json PreToolUse group: one `type: "mcp_tool"` handler, `server: "plugin:bitranox:hooks"`,
  `tool: "pretooluse"`, `input` = hook_event_name, tool_name, tool_input, cwd, session_id,
  transcript_path, permission_mode (all `"${...}"`), no onFailure. Same matcher as today.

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
STOP (BLOCKED) if 1 or 2 fails: the launch design changes and is the user's decision.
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
  gives (run the parity set twice in one runner, in a different order the second time).

### Task 2: The MCP server
Files: plugins/bitranox/hooks/hook_server.py, hooks/tests/test_hook_server.py.
Build the server per the design summary (the spike's scratch server.py is a model, not code to
copy blindly). Tests over a real stdio pipe: initialize/tools/list/tools/call/ping; a deny for
`find / -name x`; "{}" for `echo hi`; "{}" plus a stderr line when the dispatch raises;
`BITRANOX_HOOKS_OFF=1` -> "{}"; a script printing to fd 1 does not corrupt the JSON-RPC stream;
cwd of the event is applied and restored; heartbeat file written with session_id; malformed JSON
line ignored; notification (no id) gets no reply.

### Task 3: Heartbeat check on UserPromptSubmit
Files: plugins/bitranox/hooks/hook-server-heartbeat.py, hooks/dispatch.json,
hooks/tests/test_hook_server_heartbeat.py, conftest `_HOOK_MODULES` entry.
Per the design summary. Tests: matched tool ran + no heartbeat -> systemMessage; heartbeat newer
than the tool_use -> silent; no matched tool since last prompt -> silent; unreadable transcript
-> silent (never wedge); a subagent (sidechain) tool_use is ignored.

### Task 4: Wire it up
Files: plugins/bitranox/.mcp.json (new), plugins/bitranox/hooks/hooks.json,
hooks/hook_registrations.py, hooks/tests/test_hooks_json_shim_mode.py,
hooks/tests/test_hooks_json_matchers.py, hooks/tests/test_hook_dispatch.py (registration-shape
tests :437-494, :565), test_hook_registrations.py, test_architecture_hook_table.py,
test_hook_docstring_registrations.py, the architecture hook table doc, CLAUDE.md lines that say
every registration launches the shim.
Replace the PreToolUse command group with the mcp_tool handler; teach `hook_registrations.py` an
mcp_tool handler (server/tool instead of command) and update every test that assumed a command;
the one-registration-per-event rule still holds. `.mcp.json` per Task 0's answers.

### Task 5: Live verification on both OSes
Files: docs/plans/2026-12-05-mcp-tool-hook-spike.md (section "[87] as built").
With the branch's plugin dir: interleaved 5 rounds of old (origin/master plugin) vs new on Linux
and the Windows dev VM, 10 echoes + the `find /` per session (the spike's runner.py /
analyze_gap.py method, per-event gap measure); every session must deny the `find /`; report run
medians, separation, first event. Kill the server mid-session once and confirm the heartbeat
warning appears on the next prompt. STOP if the new arm is not separated faster on Windows.

### Task 6: Release prep (no push)
Files: CHANGELOG.md, plugin.json + pyproject.toml via bump_version.py, OPEN-WORK.md.
`bump_version.py --part minor --changelog <notes>`; close [87] in OPEN-WORK.md (delete its line,
reason in the commit message); full gate green. Push only after the user's go.

## Verification (end to end)
- Full hooks test suite green (gate command above) and `repo-gate.py --pre-push` green.
- Task 5 numbers: new arm separated faster than old on Windows; all sessions deny `find /`.
- Heartbeat warning observed live after killing the server.
- Parity tests (Task 1) pass with >= 100 comparisons and no difference.
