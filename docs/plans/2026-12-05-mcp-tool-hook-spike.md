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

## Where the warm dispatch still spends its time, and one fix

Run in-process on the Windows VM (45 scripts run on a Bash call), split: reading each script's
code from disk on every event 70 ms, the per-script isolation 6 ms, executing the cached code
31 ms. hook_dispatch re-reads the source stat and the `.pyc` per script per event, which a
short-lived process has to do and a resident one does not.

Arm E is arm D plus two server switches: keep each code object, re-read only when the file's mtime
changes (the stat check costs almost nothing, so edited scripts are still picked up), and load
every listed script's code and the shared helpers at server start, without executing any script.
Interleaved with D on the Windows VM, 5 runs each:

```
Arm                        run medians (ms)        median   first event
D mcp dispatch             155 157 159 177 185       159        511
E D + code cache, preload   84  86 105 108 129       105        359
```

Separated; that is 834 -> 105 ms against today's dispatcher (-87%). In-process, the cache alone
took the warm dispatch from 125 to 47 ms on Windows and from 11.5 to 8.1 ms on Linux. What is left
is the executed code (each script's top level runs again per event) and the `mcp_tool` round trip
itself (arm B, 35 ms on Windows, the floor for any `mcp_tool` hook).

## Importing each script once

What the cached exec still pays per event is each script's top level: its imports, class and
function definitions and compiled patterns, in some scripts over 600 lines. In the warm, cached
process on the Windows VM, one `echo` event ran 45 scripts. Four of them took 14 ms together
(`decision-claim-guard` 5.4, `recovery-retry-gate` 4.0, `jig-repetition-nudge` 2.9,
`retry-with-a-flag-nudge` 2.1), each reading and rewriting a state file per event. The other 33
took about 0.5 ms each, 16 ms together.

All 61 PreToolUse scripts define `main()` behind an `if __name__ == "__main__":` guard. So a
resident server can run each script's top level ONCE, under a module name other than `__main__`
so `main()` does not start, and per event call only `module.main()` inside hook_dispatch's
per-script isolation. A prototype did that in-process, interleaved with the cached exec (arm E's
path), 30 `echo` events per arm, two rounds each:

```
                         warm median per event (ms)
                         Linux        Windows
cached exec (as E)       8.5  9.1     43.7  44.7
import once, main()      4.8  4.9     28.6  28.7
```

Five commands, two of them refused (`find /` and a `git add ...; git commit` chain), gave
identical merged answers on both paths, on both OSes. Five commands only show the path works; a
build has to run every hook's own tests through it.

The same process ran its first event cold in 323 ms on Windows: the stdlib imports and every
script's top level. Importing the scripts at server start, without calling `main()`, would move
that before the first event, since the server starts with the session. How much of arm E's
359 ms first event that is, and how much the MCP connection's start, was not measured.

What import-once adds to the risks below: a script's module-level state now lives across events,
so a script written for a fresh process can carry one event's state into the next. An edited
script has to be re-imported when its mtime changes, as the code cache does.

Not measured, and the next candidates: a declarative trigger per script in `dispatch.json` (a
keyword or pattern the command must contain), so the server skips scripts that cannot fire on
the command at all; and the four state-file scripts keeping their state in memory between events.

## The transport itself

Each `mcp_tool` call, from its `Hooks: mcp_tool calling` debug line to the next
`Successfully parsed and validated hook JSON output` line, 55 calls per arm:

```
Arm                        median   p90   min   (ms)
Linux   B mcp guard           2       8     1
Linux   D mcp dispatch       17      33    14
Windows B mcp guard          15      35    13
Windows E dispatch, cached   80     101    61
```

Arm B's server work is 0.01 ms per call (median of the server's own timing; only the first call
of a session, which imports the guard, takes 26 to 64 ms). So B's figure is the stdio round trip
as Claude Code sees it: about 2 ms on Linux, about 15 ms on Windows. On Windows, B's per-event gap
(35 ms) sits 20 ms above its round trip, and that part is Claude Code's own hook phase, which no
transport changes.

Arm F tests another transport: the same guard behind an `http` hook
(`"url": "http://127.0.0.1:8765/pretool"`) answered by a resident stdlib `http.server`
(HTTP/1.1 keep-alive) that was started before the sessions. Interleaved with B on the Windows VM,
5 runs each; the http round trip runs from `Hooks: HTTP hook POST to` to the parsed line:

```
Arm                 per-event gap, run medians (ms)   median   first event   round trip median / min
B mcp_tool, stdio   34 35 35 45 50                       35         170            16 / 5
F http, loopback    32 32 33 37 43                       33         128            13 / 3
```

Not separated: F is about 2 ms faster per event, inside the run-to-run spread. On Linux the http
round trip was 1 ms against 2 ms for stdio (one smoke session). The transport is not where the
time goes, so it is no reason to choose `http` over `mcp_tool`. An `http` hook would also need its
own server lifecycle (nothing starts or restarts it per session) and a port no other local user
can answer on.

## Several sessions, parallel calls, memory

- Three sessions started at once each got their own server process (three PIDs), and each server
  saw only its own session's events. A stdio MCP server belongs to one session.
- Five Bash calls issued in one assistant message reached the server one after another, about
  190 ms apart, as each `tool_use` block finished streaming; the server never had two requests at
  once. The server reads its requests one at a time anyway, and hook_dispatch's isolation swaps
  process-wide state (std streams, cwd, environment), so it must stay serial.
- Memory on Linux: 18 MB after start and preload, 32 MB after 50 events, 33.7 MB after 500 events.
  It levels off, so it does not grow per event; each open session pays it once.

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

## Premises for [87]

Task 0 of the [87] plan, measured on 2026-12-05 with Claude Code 2.1.337 on the Linux dev
container and the Windows dev VM. A throwaway plugin carried a probe stdio server (stdlib, one
tool `pretooluse`, every request served on its own thread) and, in the same `PreToolUse` group, a
command hook that logged its own process context. Sessions ran as
`claude -p --setting-sources project --model haiku --plugin-dir <dir> --debug-file <log>`; the
interactive and `/clear` case ran in tmux. Instruments: the server's own log (pid, cwd,
environment and `uname -s` at start, raw arguments and monotonic timestamps per call), the
command hook's log, the debug log, the transcript, and a process listing 5 s after the session.

The Windows account hit its weekly usage limit at the first model call, so every Windows item
that needs a tool call is UNMEASURED. Server start needs no model call: those items were
measured in `-p --input-format stream-json` sessions that held stdin open for 12 s and sent no
prompt. `M` = MEASURED, `U(...)` = UNMEASURED with the reason. U(limit): usage limit on the VM.
Instruments: srv = the probe server's own log, hook = the command hook's log, dbg = the
`--debug-file` log, where = `where bash` in the launching environment, transcr = the session
transcript, cache = Claude Code's per-server MCP log files, tmux = the interactive session's pane,
ps = a process listing.

| #  | Premise                              | Linux         | Windows               | Instrument   |
|----|--------------------------------------|---------------|-----------------------|--------------|
| 1  | `${CLAUDE_PLUGIN_ROOT}` in .mcp.json | M: yes, all   | M: yes, all three     | srv, dbg     |
| 2  | `bash` + run-python.sh starts it     | M: yes        | M: NO, bash not found | srv, dbg     |
| 3  | Server env and cwd vs cmd hook       | M: same       | M: srv; hook U(limit) | srv, hook    |
| 4  | Server dead before first call        | M: restarted  | U(limit)              | srv, dbg     |
| 5  | Which bash runs the server           | M: /usr/bin   | M: none; WSL absent   | srv, where   |
| 6  | User variables reach it              | M: yes, all   | M: srv; hook U(limit) | srv, hook    |
| 7  | `${...}` substitution, `${cwd}` text | M: see 7      | U(limit)              | srv, transcr |
| 8  | Subagent, Workflow, /clear, tty      | M: all denied | U(limit)              | srv, tmux    |
| 9  | Two tools/call in flight             | M: yes, three | U(limit)              | srv times    |
| 10 | Record of an mcp_tool failure        | M: see 10     | U(limit)              | transcript   |
| 11 | stderr, tool list, strict config     | M: see 11     | M: see 11             | dbg, cache   |
| 12 | Server processes left after          | M: none       | M: none               | ps list      |

Details, one per item:

1. Linux and Windows: the server's `argv` held the expanded script path, an `env` value
   `x-${CLAUDE_PLUGIN_ROOT}-y` arrived expanded, and a server whose `command` was
   `${CLAUDE_PLUGIN_ROOT}/hooks/<script>` started on Linux; on Windows the `command` case was read
   from the shell's error, which quoted the expanded path. On Windows the substituted value uses
   forward slashes (`C:/Users/...`), while the `CLAUDE_PLUGIN_ROOT` variable the server inherits
   uses backslashes.
2. Linux: started, `/usr/bin/bash`. Windows: NOT started. Claude Code runs the stdio `command`
   through `cmd.exe` with its own `PATH`; the debug log read `Der Befehl "bash" ist entweder falsch
   geschrieben oder konnte nicht gefunden werden.` (cmd.exe: command not found), then
   `Connection failed (CONNECTION_CLOSED)`. Git for Windows puts only `Git\cmd` on `PATH`, which
   holds no `bash.exe`, and `where bash` in the launching environment found nothing. Command hooks
   are unaffected because Claude Code runs them through the Git Bash it locates itself. The same
   `run-python.sh` started the server when `command` was the full path of Git's `bin\bash.exe`
   (connected in 537 ms): the launcher works, the bare name does not resolve.
3. Both sides of the Linux session saw the same `CLAUDE_PROJECT_DIR` (the session cwd),
   `CLAUDE_PLUGIN_ROOT`, `CLAUDE_PLUGIN_DATA`, `CLAUDE_CODE_SESSION_ID` (equal to the event's
   `session_id`), `CLAUDE_CODE_ENTRYPOINT=sdk-cli` and `CLAUDECODE=1`; `CLAUDE_CONFIG_DIR` was
   unset on both, because the session was launched without it (a user-set value was not tried: it
   would move the account's config file). The server's cwd at start is the session cwd on both
   OSes, the same directory the command hook runs in. Through Git Bash the server also inherits
   `MSYSTEM=UCRT64` and Git's `usr\bin` on `PATH`; started without bash it does not.
4. Linux: a server that exited 0.2 s after answering `tools/list`, before any call, was started
   again by the first `mcp_tool` call (new pid, start logged 0.9 s after the exit) and that call
   was checked. No WARN; nothing passed unchecked. The WARN line
   `mcp_tool hook skipped - MCP server '<name>' not connected` appears only when the server cannot
   connect at all (item 10).
5. Linux: `$BASH=/usr/bin/bash`, `OSTYPE=linux-gnu`, `uname -s` Linux, `sys.platform` linux.
   Windows with Git's bash given by full path: `$BASH=/usr/bin/bash` (Git's `usr\bin\bash.exe`,
   started by `bin\bash.exe`), `OSTYPE=cygwin`, `uname -s` `MINGW64_NT-10.0-26200`, `sys.platform`
   win32. WSL is not installed on the dev VM (`System32\bash.exe` absent, only the `wsl.exe` stub),
   and nothing was installed to test it. On its `PATH`, `C:\WINDOWS\system32` is the third entry
   and `Git\cmd` comes much later, with Git's `bin` absent, so on a host with WSL a bare `bash`
   would reach `System32\bash.exe` first. That last step is inferred from the order, not run.
6. `BITRANOX_PROBE=1`, `VIRTUAL_ENV`, `BITRANOX_HOOKS_OFF=1` and `BITRANOX_SKILL_WRITER=1`, set in
   the launching environment, reached the server unchanged on both OSes and the command hook on
   Linux.
7. Main session: `${tool_use_id}` was the real id; `${agent_id}`, `${agent_type}` and a field that
   does not exist (`${no_such_field}`) all became `""`, never the literal text. In a subagent:
   the agent's id and `general-purpose`; in a Workflow agent: `workflow-subagent`. A command
   containing the literal text `${cwd}` and `${tool_use_id}` reached the server byte-identical to
   the transcript's `tool_use` input through both `${tool_input.command}` and `${tool_input}`
   (no second substitution pass), and `${tool_input}` equalled the compact JSON of that input.
   The command hook's stdin event in the main session has NO `agent_id`/`agent_type` keys (the
   mcp_tool side has `""`), and it carries two keys the plan's `input` list does not pass:
   `prompt_id` and `effort` (an object, `{"level": "medium"}`). No hook script reads either today.
8. Linux, all denied by the same server pid as the main session: a subagent's `find /`, a
   Workflow agent's `find /`, and in an interactive session the same `find /` before and after
   `/clear`. `/clear` changed `session_id`; the server was not restarted.
9. Linux: three background subagents each ran one Bash call. The server received request 3
   0.41 s and request 4 0.83 s after request 2 while each answer took 3 s, so three calls were in
   flight at once. One session's subagents do call the server concurrently.
10. Server cannot start: per Bash call a `hook_non_blocking_error` attachment
    `{"hookName": "PreToolUse:Bash", "toolUseID": "<id>", "hookEvent": "PreToolUse",
    "stderr": "MCP server '<server>' not connected", "stdout": "", "exitCode": 1}`, plus
    `failedMcpServers` with `errorCode: "CONNECTION_CLOSED"` in a `deferred_tools_delta`
    attachment. Server killed mid-call: the same attachment type with `"stderr": "Connection
    closed"`; it does NOT name the server, and the attachment has no `command` field. A success
    is a `hook_success` attachment with `"command": "<server>/pretooluse"`. Both failures let the
    call run.
11. Server stderr: every line goes to the debug log as
    `MCP server "<server>" Server stderr: ...` at ERROR level, and, with or without `--debug`, to
    `claude-cli-nodejs/<cwd slug>/mcp-logs-plugin-<plugin>-<server>/<timestamp>.jsonl` as
    `{"error": "Server stderr: ...", "timestamp", "sessionId", "cwd"}` (Linux under `~/.cache`,
    Windows under `%LOCALAPPDATA%\...\Cache`). The tool shows in the model's tool list as
    `mcp__plugin_<plugin>_<server>__pretooluse` (Linux init event; Windows U(limit): a session that
    sends no prompt prints no init event). `--strict-mcp-config` keeps the
    plugin's server from starting on both OSes while its hooks still load: each call then logs
    the not-connected WARN and runs unchecked.
12. Linux and Windows: no probe server process 5 s after the session ended. Claude Code ends a
    server with SIGINT (Linux debug log). On Windows one server through Git Bash is three
    processes (`bin\bash.exe`, `usr\bin\bash.exe`, `python.exe`). Only clean session ends were
    tried; a killed `claude` process was not.

Not in the plan's list, seen along the way: Claude Code sends a `server/discover` request
before `initialize`; a server that answers it with JSON-RPC error -32601 connects normally.

### What this changes for [87]

- STOP: premise 2 fails on Windows. `command: "bash"` does not start the server on a default
  Git for Windows install, and on a host with WSL the bare name would most likely reach WSL's
  bash. The launch command needs another design (the user's decision).
- Premise 6 and the subagent half of 8 hold on Linux; on Windows they are unmeasured, not failed.
- The heartbeat checker cannot rely on the failure attachment naming the server: the mid-call
  failure says only `Connection closed`, with no server name, beside any command hook's errors in
  the same group.
- The rebuilt event differs from the stdin event: `prompt_id` and `effort` are missing unless
  they join the `input` list, and `effort` is an object.
