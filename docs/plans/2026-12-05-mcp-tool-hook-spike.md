# Spike: PreToolUse hooks as `mcp_tool` calls on a resident MCP server

Backlog item [20] asked for a spike of `mcp_tool` hook handlers against a resident Python MCP
server, so that a hook event no longer starts processes. This note records what was measured on
2026-12-05 with Claude Code 2.1.337. The spike shipped nothing; its code lived in a scratch
directory.

Every number below is MEASURED in this spike unless marked otherwise.

## Questions and answers

| # | Question (written before measuring) | Answer |
|---|---|---|
| 1 | Can a plugin ship a resident stdlib-only stdio server that its own `hooks.json` reaches? | Yes. A `.mcp.json` at the plugin root declares it; `hooks.json` names it `plugin:<plugin>:<server>`. It starts with the session and stops at its end. |
| 2 | Per-event cost of ONE guard as a command hook vs an `mcp_tool` hook | Linux 56 ms vs 9 ms; Windows 461 ms vs 35 ms. |
| 3 | Per-event cost of the WHOLE PreToolUse dispatch (today's dispatcher vs the same list run in the server) | Linux 115 ms vs 25 ms (-78%); Windows 834 ms vs 160 ms (-81%). Separated on both. |
| 4 | What happens when the server dies? | Between calls: Claude Code restarts it on the next call. Mid-call: that one call passes unchecked unless `onFailure: "block"`. Cannot start: every call passes unchecked, silently, unless `"block"` is set. |

Decide rule, written before measuring: worth a design only if (3) saves at least 50% of the
PreToolUse wall time on Windows with separated arms, AND (4) has a mitigation for fail-open. Both
hold, so [20] closes and a design item replaces it.

## Method

Four plugins, each loaded alone with
`claude -p --setting-sources project --model haiku --plugin-dir <arm> --debug-file <log>`
(`--setting-sources project` keeps the installed plugins out; `--safe-mode` would not do: it skips
`--plugin-dir` plugin hooks too):

| Arm | PreToolUse handler                                                                                    |
|-----|-------------------------------------------------------------------------------------------------------|
| A   | command hook: `block-unbounded-find.py` through `run-python.sh`                                       |
| B   | `mcp_tool` hook: the same guard's `assess()` inside the server                                        |
| C   | command hook: today's `hook_dispatch.py --event=PreToolUse` (61 scripts, about 41 run on a Bash call) |
| D   | `mcp_tool` hook: hook_dispatch's script loop, run inside the server on the rebuilt event              |

The server was stdlib JSON-RPC over stdio, newline-delimited, about 150 lines. Arm D passed the
event fields as `input` (`"${hook_event_name}"`, `"${tool_name}"`, `"${tool_input}"`, `"${cwd}"`,
`"${session_id}"`, `"${transcript_path}"`, `"${permission_mode}"`); `"${tool_input}"` arrives as
the whole object serialised to a JSON string, so the full event can be rebuilt. The server answers
`{}` for no opinion: under `onFailure: "block"` an empty answer is not a valid one.

Each session ran 10 harmless `echo` calls one at a time and then
`find / -newer /nonexistent-spike20 -name x`, which every arm must deny. The command fails at once
if a guard lets it through, so a missed block cannot hang the run. Arms rotated their order each
round, 5 rounds per arm, on a Linux container and on the Windows dev VM.

Per-event cost: the debug log's `tool_dispatch_start` timestamp minus the transcript's timestamp
for that `tool_use`. On Linux this gap tracked the debug line
`cc-plugin-sec-default@builtin classic.PreToolUse settled in X ms`, a few ms above it in every arm.
That line cannot be the measure itself: the built-in plugin that writes it loads only on a machine
with managed settings, and the Windows VM has none. Figures are the median over runs of each run's
median, events 2 to 10. Event 1 carries warm-up and is reported apart. Separation follows the
generic step 4 rule (with 5 runs, the faster arm's slowest run is left out).

## Results

```
                    Linux (ms)                 Windows (ms)
Arm             run medians        median   run medians           median   first event
A cmd guard     52 53 56 68 107      56     456 460 461 463 470     461        561
B mcp guard      7  9  9 11  12       9      33  34  35  35  36      35        155
C cmd dispatch 102 108 115 122 127  115     819 832 834 837 857     834        918
D mcp dispatch  24 24 25 25 26       25     155 159 160 160 198     160        502
```

All 40 sessions denied the `find /` and let the 10 echoes through.

On Windows, the 61-script list costs about 125 ms per event once it runs in a warm process (D
minus B). The process starts cost the rest of C's 834 ms.

## Failure behaviour (question 4, Linux, one session per case)

| Case                                   | without `onFailure`                                                     | with `onFailure: "block"`                |
|----------------------------------------|-------------------------------------------------------------------------|------------------------------------------|
| server exits after answering a call    | next call restarts it; nothing passes unchecked                         | same                                     |
| server exits while a call is in flight | that one call passes unchecked; the next call restarts it               | that one call is blocked; then restarted |
| server cannot start (bad path, crash)  | every call passes unchecked; only a WARN line in the debug log shows it | every Bash call is blocked, visibly      |

Today's command dispatcher has the same shape: a crashing dispatcher exits 1, which does not block.
So `mcp_tool` is no weaker by default. With `"block"` it fails closed, at the price of a session
in which no matched tool runs while the server is broken.

## Risks a design must answer (ARGUED, not measured)

- **Per-event process state.** A command hook gets the session's cwd and environment. A resident
  server keeps its own from session start. Scripts that read `os.getcwd()` or `CLAUDE_*` variables
  need the event's `cwd` applied per call, and hook_dispatch's isolation restores it afterwards.
- **The JSON-RPC channel is the server's stdout.** hook_dispatch swaps `sys.stdout` per script, but
  a script that writes to file descriptor 1 or starts a child that inherits it corrupts the
  protocol stream. The server should move fd 1 aside at start.
- **Module state across events.** Imported helper modules stay loaded. That is where the saving
  comes from, and also where one event's state can leak into the next.
- **Events without MCP.** `SessionStart` at launch and every `Setup` skip `mcp_tool` hooks, so
  those stay command hooks.
- **Silent fail-open.** Without `onFailure: "block"`, a server that never starts disables every
  guard it carries, and the user sees nothing.
- Measured only on PreToolUse, Bash calls, haiku in `-p` mode. Other events and an interactive
  session were not run.
