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

## [87] as built

Task 5 of the [87] plan, measured on 2026-12-06 with Claude Code 2.1.337, first on the Linux dev
container, then (after the 11.41.0 release) on the Windows dev VM; the Windows figures are in
"Old vs new, Windows" and "Fault checks, Windows" at the end of this section. The plan's Windows
stop rule ("STOP if the new arm is not separated faster on Windows") passed. The fingerprint cost
per event with the plugin loaded from the SMB share was not measured: an installed plugin loads
from the local plugin cache, and both Windows arms ran from local disk.

### Old vs new, Linux

Arms: OLD = the plugin as on origin/master (`git archive`), NEW = the branch's plugin, each copied
once into a scratch directory so every session ran a fixed tree, `__pycache__` removed from both,
and one uncounted warm-up session per arm. Sessions, prompt and measure are the spike's (see
Method): `claude -p --setting-sources project --model haiku --plugin-dir <arm> --debug-file <log>`,
10 `echo` calls one at a time, then `find / -newer /nonexistent-spike20 -name x`; per-event gap =
the debug log's `tool_dispatch_start` minus the transcript's `tool_use` timestamp, run median over
echoes 2 to 10, echo 1 reported apart. 5 rounds, the arms' order alternating each round
(OLD,NEW / NEW,OLD / ...).

```
Linux (ms)   run medians        median   first echo (per run)     first median
OLD (cmd)    96 103 103 104 106    103     113 114 114 119 120          114
NEW (mcp)    19  19  19  20  20     19      25  28  33  34  42           33
```

Separated: NEW's slowest run but one (20 ms) is faster than OLD's fastest (96 ms), the generic
step 4 rule. Saving 82%. The debug line `classic.PreToolUse settled in X ms`, which brackets the
whole PreToolUse hook phase, agrees: run medians OLD 91 to 99 ms (median 98), NEW 14.0 to 14.5 ms
(median 14). The spike's arm D (the same list run in a spike server) read 25 ms and arm C 115 ms
on Linux; those ran on another day, so the two sets are not compared here, only the arms within
this run.

The first echo is often not the session's first PreToolUse event: in most sessions haiku first
called the Skill tool (the UserPromptSubmit skill router suggested one), and that call went through
the same handler. So "first echo" is the first Bash event, not the server's first call.

Every one of the 10 sessions (and both warm-ups) denied the `find /` with
`[bitranox: block-unbounded-find.py] UNBOUNDED FIND ...` as the call's tool_result, and let the 10
echoes through.

One thing differs between the arms on this event, checked per session from the instruments, not
from the configuration: in every NEW session the debug log has one
`Hooks: mcp_tool calling plugin:bitranox:hooks/pretooluse` line per PreToolUse call and no
PreToolUse command-hook line, and every Bash tool_use id is in that session's heartbeat
`answered_ids`; in every OLD session it has one `PreToolUse:<tool> [bash ... hook_dispatch.py
--event=PreToolUse]` line per call and no mcp_tool line. Both arms run the same 61-script
PreToolUse list (dispatch.json's PreToolUse entries are equal). The only `plugin.register` line
for bitranox in every log is `bitranox (user, bitranox@inline)`: the installed copy did not load.

The slowest PreToolUse phase in any of the 12 sessions was 319 ms (an OLD session); NEW's slowest
was 23 ms. Nothing came near the 600 s hook timeout.

### Fault checks, Linux

One session per case with the NEW plugin, then a second prompt in the same session
(`--resume <session> -p "Reply with the single word OK. Do not use any tool."`). The fault
injectors lived only in scratch copies of the plugin: a script added to the copy's dispatch.json
PreToolUse list that, by a marker in the Bash command, SIGKILLs or SIGTERMs its own process (in
the resident path that is the server) through a detached child, or sleeps; and a two-line change
to the copy's hook_server.py that raises inside the dispatch for one marker. Outcomes were read
from the transcript and the debug log.

| Case                                                       | Expected                                  | Observed                                                                                                                                      |
|------------------------------------------------------------|-------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------|
| (a) server cannot start: `--strict-mcp-config`             | warning at Stop, not repeated next prompt | Stop warned `did not check 2 tool call(s) (Bash x1, Skill x1)`; second prompt silent                                                          |
| (a') server cannot start: hook_server.py renamed           | same                                      | NOT as expected: the check itself failed to import (see below)                                                                                |
| (b) server SIGKILLed while a call is in flight             | warning                                   | that call's record `Connection closed`; Stop warned `1 tool call(s) (Bash x1)`; the next call restarted the server (new pid) and was answered |
| (c) server SIGTERMed between calls                         | restarted, no warning                     | connection closed 0.3 s after the answer; next call restarted it (new pid), all calls answered; no warning at Stop or on the second prompt    |
| (d) server answers isError, as the last call               | warning                                   | Stop warned `1 tool call(s)` and `answered its last call with an internal error`                                                              |
| (d') server answers isError, then answers the next call ok | warning                                   | Stop warned `1 tool call(s) (Bash x1)`                                                                                                        |
| (e) hook timeout (3 s in the copy's hooks.json, 8 s call)  | warning                                   | that call and the one queued behind it were `hook_cancelled`; Stop warned `2 tool call(s) (Bash x2)`                                          |

In every case that warned, the second prompt was silent: the reported ids were in
`<session>.reported.json`.

Record texts, as the transcript stores them (ids shortened):

- Server not connected (a): `{"type": "hook_non_blocking_error", "hookName": "PreToolUse:Bash",
  "toolUseID": "toolu_...", "hookEvent": "PreToolUse", "stderr": "MCP server
  'plugin:bitranox:hooks' not connected", "stdout": "", "exitCode": 1}`, as in Premises item 10.
- Server killed mid-call (b): `{"type": "hook_non_blocking_error", "hookName": "PreToolUse:Bash",
  "toolUseID": "toolu_...", "hookEvent": "PreToolUse", "stderr": "Connection closed", "stdout": "",
  "exitCode": 1}`. A killed server gives this record, not `hook_cancelled`, and the record has no
  `command` field.
- Hook timed out (e): `{"type": "hook_cancelled", "hookName": "PreToolUse:Bash", "toolUseID":
  "toolu_...", "hookEvent": "PreToolUse", "command": "plugin:bitranox:hooks/pretooluse",
  "timedOut": true, "timeoutMs": 3000}`. The `command` is `<server>/<tool>`, the shape the
  heartbeat check matches, so the check needed no change. The debug log reads
  `Hook PreToolUse:Bash (PreToolUse) cancelled: Hook cancelled`.
- isError (d): `{"type": "hook_non_blocking_error", "hookName": "PreToolUse:Bash", "toolUseID":
  "toolu_...", "hookEvent": "PreToolUse", "stderr": "bitranox hook server: RuntimeError in
  dispatch", "stdout": "bitranox hook server: RuntimeError in dispatch", "exitCode": 1}`. The
  check does not match this record's text; it warns because the server keeps an errored call out
  of `answered_ids` and no `hook_success` names it. That held in both orders, so the check needed
  no change.

Seen along the way:

- (a') Renaming hook_server.py does not model "server cannot start" for this design: the
  heartbeat check imports hook_server, so it failed too, and every UserPromptSubmit and Stop
  showed `bitranox hook hook-server-heartbeat.py failed (exit 1): Traceback (most recent call
  last):` (hook_dispatch's report of a failed script), repeated on each prompt, instead of the
  guards-inactive warning. The user still sees that something is broken, but not that the guards
  are off. A server that cannot start for any other reason (managed MCP policy,
  `--strict-mcp-config`, a missing launcher or Git bash) leaves hook_server.py importable, and
  then the check warns as in (a).
  Fixed after this run (Task 6): the check imports hook_server only when it runs, and
  hook_registrations no longer imports it, so a missing or broken hook_server.py now gives
  `bitranox guards inactive: the hook server module hook_server.py cannot be loaded (<type>)`,
  once per session (tests/test_hook_server_heartbeat.py, run through hook_dispatch.py; not
  re-run in a live session).
- (e) The server answered both cancelled calls after Claude Code had given up on them; Claude Code
  logged `Connection error: Received a response for an unknown message ID` and
  `STDIO connection dropped`, and closed the server. A late answer to a timed-out call therefore
  costs a server restart on the next call. The call queued behind the slow one was cancelled too
  only because the copy's 3 s hook timeout is shorter than the server's 5 s lock wait
  (LOCK_WAIT_SECONDS); with the shipped 600 s timeout a waiting call moves to a child process
  after 5 s.

### Windows: a plugin path that holds a space

Does the server connect on Windows when `${CLAUDE_PLUGIN_ROOT}` holds a space, as under a profile
like `C:\Users\Max Muster`? Claude Code starts the `.mcp.json` command through cmd.exe, and that
outer command line is not under the plugin's control. Measured on 2026-12-06 with Claude Code
2.1.337 on the Windows dev VM, with no model call: one stream-json session per arm, stdin held
open for 20 s and never written, `--setting-sources project`, `--plugin-dir <arm>`,
`--debug-file`; the outcome read from the debug log's `MCP server "plugin:<arm>:hooks"` lines.
Every arm held a copy of the branch's `hooks/` dir (`hooks.json` and the tests removed, so no hook
ran) and a `.mcp.json` with the branch's one server, command
`${CLAUDE_PLUGIN_ROOT}/hooks/hook-server`. Arms, interleaved ns, sp, spx in each of 2 rounds:

| Arm                                            | Round 1                        | Round 2                        |
|------------------------------------------------|--------------------------------|--------------------------------|
| ns: plugin dir without a space (control)       | connected in 1004 ms           | connected in 764 ms            |
| sp: plugin dir `...\with space\plugin`         | connected in 807 ms            | connected in 724 ms            |
| spx: same space dir, `hook-server.cmd` removed | CONNECTION_CLOSED, stderr `sh` | CONNECTION_CLOSED, stderr `sh` |

In ns and sp the server answered `initialize` as `bitranox-hooks` (`serverVersion` in the
`Connection established with capabilities` line) and the connection closed cleanly when stdin
did. spx is the negative control: without the .cmd Claude Code read the shebang and cmd.exe
reported `Der Befehl "sh" ist entweder falsch geschrieben ...`, so the instrument tells a failed
start from a good one in the same space dir. Result: a space in the plugin path does not stop the
server on Windows; no launcher change was needed.

The launcher's own quoting is pinned by
tests/test_hook_server_launchers.py::test_the_cmd_launcher_starts_the_server_from_a_dir_whose_path_holds_a_space
and its sh twin, both starting the real server from a copied hooks dir under `with space`. Run on
the VM without pytest (it is not installed there): both Windows launcher tests passed; with the
.cmd's call line unquoted (`"%BASH_EXE%" %HOOKS%run-python.sh %HOOKS%hook_server.py`) the space
test failed on `with: No such file or directory` while the no-space test still passed; restored
byte-equal, both passed. On Linux the same mutation of the sh launcher failed the sh space test
and left the no-space test passing.

### Old vs new, Windows

Same method as "Old vs new, Linux", run on the Windows dev VM from a local scratch directory with
the account's own quota: OLD = `git archive v11.40.0`, NEW = `git archive v11.41.0` (the release),
one uncounted warm-up session per arm, then 5 rounds with the arms' order alternating.

```
Windows (ms)  run medians            median   first echo (per run)        first median
OLD (cmd)     839 840 853 856 865       853     940 940 955 960 1135          955
NEW (mcp)      74  74  75  76  80        75     137 139 145 149 160           145
```

Separated: NEW's slowest run (80 ms) is faster than OLD's fastest (839 ms). Saving 91%. The
warm-up sessions read OLD 819 ms, NEW 78 ms.

The analyser flagged two sessions, both for what the model did, not for the hooks. In one NEW
session the model went on after the denied `find /` (a Stop nudge) and called Grep, Read and
Write; Grep and Read are outside the PreToolUse matcher in both arms, so that session has 16
mcp_tool lines for 19 tool calls, while all 12 of its Bash calls are in the heartbeat's
`answered_ids`. In one OLD session the model declined to run the `find /` at all; its 10 echo gaps
are counted. Every NEW session denied the `find /` with
`[bitranox: block-unbounded-find.py] UNBOUNDED FIND`, and every NEW session's Bash calls went
through the mcp_tool handler (no PreToolUse command-hook line).

### Fault checks, Windows

The Linux cases, rebuilt on the v11.41.0 tree: the injector kills the server with
`taskkill /F /PID` from a detached child instead of a signal (cases b and c both force-kill).

| Case                                        | Observed on Windows                                                                                                                                              |
|---------------------------------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| (a) hook_server.py missing                  | PreToolUse record `MCP server 'plugin:bitranox:hooks' not connected`; Stop warned `the hook server module hook_server.py cannot be loaded (ModuleNotFoundError)` |
| (a2) `--strict-mcp-config`                  | Stop warned `did not check 2 tool call(s) (Bash x1, Skill x1)`; second prompt silent                                                                             |
| (b) server killed while a call is in flight | that call's record `Connection closed`; Stop warned `1 tool call(s) (Bash x1)`; the next call was answered by a new server process                               |
| (c) server killed between calls             | next call restarted it (new pid), all calls answered, no warning                                                                                                 |
| (d1) isError as the last call               | Stop warned `1 tool call(s)` and the internal error                                                                                                              |
| (d2) isError, then an ok call               | Stop warned `1 tool call(s) (Bash x1)`                                                                                                                           |
| (e) hook timeout 3 s on an 8 s call         | record `hook_cancelled`, `command` `plugin:bitranox:hooks/pretooluse`, `timedOut` true; Stop warned `1 tool call(s) (Bash x1)`                                   |

In (e) Linux warned for 2 calls (the one queued behind the slow call was cancelled too); on
Windows the model sent no second call while the first was pending, so only one was cancelled.
Every second prompt after a warning was silent.

Seen along the way, in BOTH arms and every Windows session: the UserPromptSubmit dispatch (a
command hook, not part of [87]) was `hook_cancelled` at its 30 s timeout. Timed alone, four of its
five scripts finish in under 1 s; `recall-memory.py` does not finish in 40 s, and a stack dump
shows it in `gather_scan._walk_store_dirs`, an `os.walk` of the whole user profile (a discovery
root) looking for `.claude-memory` dirs. That walk's result is cached only once it completes, so on
this VM it never completes and every prompt pays the full timeout. Recorded as backlog item
[88], fixed as described below.

### Recall walk on Windows ([88])

Where the walk spent its time, measured on the Windows dev VM (Python 3.14.6, a German profile)
with the store walk's own prune rules: two causes on the same path, each enough on its own to
exceed the 30 s timeout.

- **Junctions.** `os.walk(followlinks=False)` skips a symlinked dir but enters a junction, because
  `os.path.islink` is False for one. The profile's compatibility junctions point back at their own
  parent (`AppData\Local\Anwendungsdaten` -> `AppData\Local`), so the walk went
  `...\Anwendungsdaten\Anwendungsdaten\...` and was still inside AppData after 60 s.
- **AppData itself.** With junctions pruned, the profile walk visited 101,438 dirs in 53-67 s
  (two runs), almost all of them in AppData (package caches, interpreters, browser data). With
  junctions AND AppData pruned it visited 2,286 dirs in 1.0 s. Fixing only the junction loop
  would have left the hook timing out.

The fix prunes both in every walk over a discovery root (`self_improve_signals.walk_barrier`,
`app_data_dirs`). Base (the release before) against fix on the same VM, each walk in its own child
process under a 90 s limit:

```
walk                       base       fix
loop fixture, stores       TIMEOUT    0.0 s, 1 store
loop fixture, CLAUDE.md    TIMEOUT    0.0 s, 1 file
loop fixture, trees        TIMEOUT    0.0 s, 1 tree
real profile, stores       TIMEOUT    1.2 s, 0 stores
real profile, CLAUDE.md    TIMEOUT    1.2 s, 10 files
real profile, trees        TIMEOUT    1.2 s, 10 dirs
```

The loop fixture is a project dir holding a store and a CLAUDE.md, with one junction from inside
it back to the top and one from the top into it.

Live, with Claude Code on the same VM: haiku -p sessions with the plugin dir of each arm,
interleaved base, fix, fix, base, base, fix, the dispatch outcome read from each session's debug
log. Every base session's UserPromptSubmit dispatch was cancelled at its timeout (30.2-30.3 s);
every fix session's finished with status 0, in 2,257 ms (the first, which built the walk caches),
1,038 ms and 862 ms.
