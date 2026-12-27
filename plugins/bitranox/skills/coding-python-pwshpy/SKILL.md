---
name: coding-python-pwshpy
description: Use when issuing or running PowerShell (pwsh) commands, or writing, modifying, or debugging a PowerShell / .ps1 script - prefer pwshpy instead - a genuinely Pythonic PowerShell (typed records + a lazy pipeline over native OS bindings, never a pwsh.exe subprocess, never text parsing), as a Python library (from pwshpy import ps) or the pwshpy CLI (both installed with uv). Better error handling and reporting (real exceptions and real exit codes, nothing silently swallowed) plus clean typed JSON instead of Get-* text. Covers using pwshpy and translating cmdlets / .ps1 to it. Also when a Python script must run on a machine without Python (`pwshpy pack` makes one `.ps1` / `.sh`) or a script must relaunch itself as administrator / root.
---

# using-pwsh

pwshpy is a genuinely Pythonic PowerShell: typed records + a lazy pipeline over native OS bindings
(win32 / wmi / winreg / psutil / socket / systemd / pwd), never a `pwsh.exe` subprocess and never
text parsing. When you are about to write a PowerShell command or a `.ps1`, shell out to
`pwsh` / `wevtutil` / `sc`, or hand-roll `pywin32` / `win32evtlog` with manual XML - reach for pwshpy
instead. Source and full docs: https://github.com/bitranox/pwshpy (also a Claude Code plugin:
`/plugin marketplace add bitranox/pwshpy`, then `/plugin install pwshpy`).

## When to use

- Any PowerShell command - a `Get-*` / `Set-*` cmdlet, a `pwsh` one-liner, or a `.ps1` - for OS/admin
  work (processes, services, event log, registry, scheduled tasks, ACLs, local accounts, files,
  network, credentials, known folders, desktop shortcuts), **even a single one-off command.**
- You want a failure to raise / exit non-zero with a clear message. PowerShell's default is a
  *non-terminating* error you must remember `-ErrorAction Stop` (or `$?`/`$LASTEXITCODE`) to catch.
- You want typed objects or clean JSON instead of text you re-parse, a memory-bounded read of a huge
  event log, or one script that runs on Windows AND Linux.
- A Python script must reach a machine with no Python: `pwshpy pack`, below.

**When NOT:** a PowerShell **module-only** cmdlet with no pwshpy wrapper -> still use pwshpy via
`ps.cmdlet("Verb-Noun", **params)` (needs `[full]`). A genuinely interactive PowerShell TUI is out of
scope.

## Install

Install or update uv itself first, see
<https://github.com/bitranox/pwshpy/blob/master/INSTALL.md#install-or-update-uv>. Then copy the line
you need whole: its options keep out releases younger than 7 days, except pwshpy's own packages.

```bash
# the CLI on PATH
uv tool install --managed-python --python 3.15 --compile-bytecode --exclude-newer "7 days" --exclude-newer-package "pwshpy=false" --exclude-newer-package "lib-cli-exit-tools=false" --exclude-newer-package "lib-layered-config=false" --exclude-newer-package "lib-log-rich=false" --exclude-newer-package "lib-registry=false" pwshpy

# the CLI plus the .NET backend, for run / cmdlet / module cmdlets
uv tool install --managed-python --python 3.15 --compile-bytecode --exclude-newer "7 days" --exclude-newer-package "pwshpy=false" --exclude-newer-package "lib-cli-exit-tools=false" --exclude-newer-package "lib-layered-config=false" --exclude-newer-package "lib-log-rich=false" --exclude-newer-package "lib-registry=false" "pwshpy[full]"

# run once, without installing
uvx --managed-python --python 3.15 --exclude-newer "7 days" --exclude-newer-package "pwshpy=false" --exclude-newer-package "lib-cli-exit-tools=false" --exclude-newer-package "lib-layered-config=false" --exclude-newer-package "lib-log-rich=false" --exclude-newer-package "lib-registry=false" pwshpy@latest --help
```

`from pwshpy import ps` in your own code needs pwshpy in that project, not the CLI above. Put the
same cooldown into its `pyproject.toml` first (merge it into a `[tool.uv]` table that is there):

```toml
[tool.uv]
exclude-newer = "7 days"

[tool.uv.exclude-newer-package]
pwshpy = false
lib-cli-exit-tools = false
lib-layered-config = false
lib-log-rich = false
lib-registry = false
```

Then run `uv add pwshpy` (with the .NET backend: `uv add "pwshpy[full]"`) and commit the `uv.lock`.

`[full]` also needs the .NET 10 runtime and PowerShell 7.6 on the machine (`PWSHPY_POWERSHELL_HOME`
names a PowerShell directory it does not find by itself). Reading the event log on Linux
(`get_win_event`, library and CLI) needs `[journald]`: write it in place of `[full]` in the line
above, or `[full,journald]` for both. It is compiled during the installation, which takes a C
compiler, `pkg-config` and the systemd headers (`libsystemd-dev`).

## Core idea

Typed Pydantic records stream through a lazy `Pipeline`
(`.where(pred).select(fn).take(n).first() / .to_list()`; `.sort_by(key)` buffers what reaches it) over
native bindings. Two backends, same records: **native** (win32/wmi/winreg/psutil/socket/systemd/pwd -
fast, the default) and **.NET** (the real PowerShell 7 SDK hosted in-process, behind `[full]`, for the
AD/Exchange/Azure long tail and running any `.ps1`).

## Library - `from pwshpy import ps`

```python
from pwshpy import ServiceState, ps

# running services whose name contains "sql" -> one JSON line each
for s in ps.get_service().where(lambda s: s.status is ServiceState.RUNNING and "sql" in s.name.lower()):
    print(s.model_dump_json())
```

`ps.get_service()` returns a lazy `Pipeline[ServiceInfo]`; filter and shape in Python, not with
cmdlet switches. Records are Pydantic (`.model_dump()` / `.model_dump_json()` for free). Status/level
fields are canonical English `str` enums (locale-independent), never a localized OS string.

## CLI - prefer `pwshpy` over `pwsh` (even for one-liners)

```bash
pwshpy get_service --jsonl | jq -c 'select(.status == "Running" and (.name | test("sql"; "i")))'
```

`--jsonl` streams one record per line (lazy end to end); `--json` emits a single array, for one record
too (`pwshpy exec --json -- prog | jq '.[0].exit_code'`); the default is a human table that stops
after 1000 rows. Output is UTF-8 without a BOM. Log lines go to stderr, so never `2>&1` into `jq`. A
command has the name of its `ps` method, with a few exceptions (`references/names.md`). See
`pwshpy <command> --help`.

An enum field in the JSON is the enum's **value**, never the upper-case member name - filter on the
exact string: service status `"Running"` / `"Stopped"`, event level `"Error"` / `"Warning"` /
`"Information"` / `"Verbose"`, but process status lowercase (`"running"`, psutil's values) and
connection state upper-case (`"LISTEN"`). Service status, start type, event level and registry
value type read as `"Unknown"` when the OS reports a value pwshpy does not name. So the jq above
uses `.status == "Running"`, not `"RUNNING"`. In Python compare the enum member directly
(`s.status is ServiceState.RUNNING`).

## Errors and exit codes

- **A failed call raises** a `PwshPyError` subclass; a bad argument raises `ValueError`. No
  `-ErrorAction Stop` needed. Catch a subclass before its parent: `NativeAccessDeniedError` (also a
  `PermissionError`), `OperationTimeoutError`, `ResponseTooLargeError`, `ElevationDeclinedError`, then
  `NativeCallError`. Beside them: `PlatformUnsupportedError` (no analog on this OS),
  `ConfigurationError`, `ElevationRequiredError`, `PowerShellError` / `FeatureUnavailableError`
  (`[full]`), `PackError`.
- **`ps.cmdlet` and the module wrappers (`ps.get_ad_user`, ...) do NOT raise on the cmdlet's errors.**
  They return a `PSInvocationResult`: check `.had_errors` and `.errors` before you use `.output`. The
  CLI (`pwshpy cmdlet`, `pwshpy get_ad_user`) exits 0 in that case too; `--streams` shows the errors.
  `ps.run(script)` and `pwshpy run` do raise / exit non-zero.
- `ps.exec` raises for a non-zero exit only with `.check()`; without it read `.exit_code`.
- **Branch on the type, `.hresult` (Windows) or `.dbus_error_name` (Linux), never on message text**: it
  is localized.
- **A listing can be incomplete.** `get_service()`, `get_scheduled_task()`, `get_volume()` and
  `get_child_item(..., recurse=True)` skip an item the caller cannot read with a logged WARNING; pass
  `strict=True` (CLI `--strict`) when "not listed" must mean "does not exist".
- `test_connection` answers `reachable=False` instead of raising, and its CLI command exits 0.

| Exit code     | Meaning                                                                                  |
|---------------|------------------------------------------------------------------------------------------|
| 0             | ok                                                                                       |
| 1             | any other `PwshPyError`; also Ctrl-C                                                     |
| 2             | usage error                                                                              |
| 13 (Win: 5)   | refused for lack of rights (`NativeAccessDeniedError`)                                   |
| 22 (Win: 87)  | a refused value (`ValueError`)                                                           |
| 64            | packed runner: a relative or empty `-PwshPyUv` / `--pwshpy-uv` path                      |
| 70            | packed runner: failed before the script ran; `--elevate` from a `net use` drive          |
| 77            | elevation declined                                                                       |
| 78            | a configuration `config` cannot load, a permission setting `config-deploy` refuses       |
| 110           | `OperationTimeoutError`                                                                  |
| 127           | packed runner: a missing or untrusted `uv`, Python, git or directory; no `sudo`          |

`pwshpy exec`, `pwshpy --elevate <command>` and a packed runner otherwise return the program's own code
(a program killed by signal S gives `256 - S`), so read the one stderr line too: `ErrorName: message`
from the CLI, `pwshpy: ...` or `pwshpy pack: ...` from a runner.

## Read the reference before you touch its subject

- `references/errors.md` - before you branch on an error (missing or refused), set a timeout (a download or web request too), or explain an exit code
- `references/scheduled-tasks.md` - before you register a scheduled task, or run one job as SYSTEM
- `references/windows-details.md` - before you match processes by name or command line, resolve a known folder (a redirected Desktop too), write a `.lnk`, search updates (security only, by category)
- `references/cim-methods.md` - before you call a CIM / WMI method (BitLocker, TPM, process owner)
- `references/ps1-traps.md` - before you write or change a `.ps1` of your own (a wrapper that loses a forwarded `-v`), or parse text a Windows host printed (decimal comma)
- `references/pack-runner.md` - before you run a packed file elevated or offline, pin its `uv`, or explain its exit 70 / 77 / 127
- `references/names.md` - before you look up whether pwshpy has a type or a command

## Translate a cmdlet / .ps1

Method: replace each cmdlet with its `ps.*` verb; filter/shape in Python (or `jq` over `--jsonl`);
anything without a wrapper -> `ps.cmdlet("Verb-Noun", **params)`; a whole script ->
`ps.run(ps.get_content("s.ps1"))` (`run` takes the script's text, not its path). pwshpy removes these
PowerShell traps for free: single-item collapse, `$null`-operand order, a forgotten
`-ErrorAction Stop`, the `$x = Get-WinEvent` memory blow-up (reads stream), `Out-File` UTF-16/BOM, and
localized `Administrators` / SID (records key on SID / uid, not a translated name).

| PowerShell | pwshpy (library) | CLI |
|---|---|---|
| `Get-Process` | `ps.get_process()` | `pwshpy get_process` |
| `Get-Service` | `ps.get_service()` | `pwshpy get_service` |
| `Start-Service N` | `ps.start_service("N")` | `pwshpy start_service N` |
| `Get-WinEvent -LogName L` | `ps.get_win_event("L")` (streams) | `pwshpy get_win_event L` |
| `Get-ChildItem P` | `ps.get_child_item("P")` | `pwshpy get_child_item P` |
| `Get-Content P` | `ps.get_content_lines("P")` (streams; each line keeps its `\n`) | `pwshpy get_content P` |
| `Get-Content P -Raw` | `ps.get_content("P")` (one string) | `pwshpy get_content P` |
| `Get-ItemProperty HKLM:\SOFTWARE\K` (reg) | `ps.get_item_property(r"HKLM\SOFTWARE\K")` (hive form, never `HKLM:\`) | `pwshpy get_item_property HKLM/SOFTWARE/K` |
| `Get-Acl P` | `ps.get_acl("P")` | `pwshpy get_acl P` |
| `Get-LocalUser` | `ps.get_local_user()` | `pwshpy get_local_user` |
| `Get-ScheduledTask` | `ps.get_scheduled_task()` | `pwshpy get_scheduled_task` |
| `Get-CimInstance C` | `ps.get_cim_instance("C")` | `pwshpy get_cim_instance C` |
| `Get-CimInstance C -Namespace NS \| Invoke-CimMethod -MethodName M` (read-only methods only) | `ps.invoke_cim_method("C", "M", namespace="NS", arguments={...})` | `pwshpy invoke_cim_method C M --namespace NS --arg NAME=VALUE` |
| `Test-Connection H`, `Test-NetConnection H -Port P` | `ps.test_connection("H", port=P)` (TCP, default 443, no ICMP; read `.reachable`) | `pwshpy test_connection H -p P` (exits 0 either way) |
| `Resolve-DnsName N` | `ps.resolve_dns_name("N")` | `pwshpy resolve_dns_name N` |
| `Invoke-WebRequest U` | `ps.invoke_web_request("U")` | `pwshpy invoke_web_request U` |
| `Invoke-WebRequest U` (bounded) | `ps.invoke_web_request("U", max_bytes=N)` (longer body raises `ResponseTooLargeError`) | `pwshpy invoke_web_request --max-bytes N U` |
| `$env:X`, `Get-ChildItem env:` | `ps.environment()` (every variable) | `pwshpy env` |
| `Get-Credential` | `ps.get_credential()` (prompts) | - |
| `Get-ADUser` (module) | `ps.get_ad_user(Filter="*")` / `ps.cmdlet("Get-ADUser", Filter="*")` | `pwshpy get_ad_user -p Filter=*` |
| `Stop-Service N -NoWait` | `ps.stop_service("N", wait=False)` (returns at once, typically `StopPending`) | `pwshpy stop_service --no-wait N` |
| `& prog a b` | `ps.exec(["prog", "a", "b"], timeout=S).check()` | `pwshpy exec --timeout S -- prog a b` |
| `& prog a b` (bounded output) | `ps.exec(["prog", "a", "b"], max_output_bytes=N)` (first N bytes of each stream; `.truncated` says one was cut) | `pwshpy exec --max-output-bytes N --json -- prog a b` |
| `Start-Process P -Wait` (whole tree) | `ps.exec(["P"], wait_tree=True, timeout=S)` | `pwshpy exec --wait-tree --timeout S -- P` |
| `Get-WindowsImage -ImagePath W -Index N` | `ps.get_windows_image("W")` (every image), `index=N` (one; any OS, no DISM) | `pwshpy get_windows_image W [--index N]` |
| Windows Update search (`Get-WindowsUpdate`, `IUpdateSearcher.Search`) | `ps.get_windows_update(criteria=C, timeout=S)` (read-only) | `pwshpy get_windows_update --timeout S` |
| `whoami /user` | `ps.get_current_identity()` (from the token, never `USERNAME`) | `pwshpy get_current_identity` |
| `Register-ScheduledTask` + `-Principal` / `-Trigger` | `ps.register_scheduled_task("\\T", program="P", principal=TaskPrincipal.system(), triggers=[DailyTrigger(at=dt)])` | `pwshpy register_scheduled_task '\T' --program P --run-as local_system --run-level highest --daily 2026-11-01T03:00:00+01:00` |
| `... -Settings (New-ScheduledTaskSettingsSet ...)` | `settings=TaskSettings(allow_start_if_on_batteries=True, stop_if_going_on_batteries=False, execution_time_limit=timedelta(hours=72))` | `--allow-start-if-on-batteries --dont-stop-if-going-on-batteries --execution-time-limit 72:00:00` |
| `#Requires -RunAsAdministrator` / `-Verb RunAs` | `ps.require_elevation()` / `ps.elevate()` | `pwshpy --elevate <command>` |
| `...IsInRole(...Administrator)` | `ps.is_elevated()` | `pwshpy is-elevated` (exit 1 when not) |
| `[Environment]::GetFolderPath('Desktop')` | `ps.get_known_folder(KnownFolder.DESKTOP)` (a `Path`, `None` when missing; any OS) | `pwshpy get_known_folder Desktop` |
| WScript.Shell `CreateShortcut(P)` + `.Save()` | `ps.new_shortcut("P", target=T, arguments=["a", "b"], force=False)` (Windows; returns the stored `ShortcutInfo`) | `pwshpy new_shortcut P --target T [-f] -- a b` |
| WScript.Shell `CreateShortcut(P)` (read) | `ps.get_shortcut("P")` (Windows) | `pwshpy get_shortcut P` |
| *anything else* | `ps.cmdlet("Verb-Noun", **params)` (needs `[full]`) | `pwshpy cmdlet Verb-Noun -p K=V` (strings only; a switch needs `pwshpy run`) |

`ps.exec` takes an argv list, never one command string. More cmdlets: `COMMANDS.md`, below.

Registry keys (`get_item_property`, `registry_keys`) take the hive form `HKLM\SOFTWARE\...` or
`HKLM/SOFTWARE/...` (long names such as `HKEY_LOCAL_MACHINE` too). The PowerShell drive form
`HKLM:\SOFTWARE\...` is refused with `Unknown registry hive: 'HKLM:'`.

Example - porting `$svc = Get-Service Spooler; if ($svc.Status -ne 'Running') { Start-Service Spooler };
Get-WinEvent -LogName System | ? { $_.Level -eq 2 } | Export-Csv report.csv`:

```python
from pwshpy import EventLevel, ps

ps.start_service("Spooler")  # idempotent: a no-op if already running, so the status check is gone
errors = ps.get_win_event("System").where(lambda e: e.level is EventLevel.ERROR)  # Level 2 -> ERROR enum
ps.write_records("report.jsonl", errors, jsonl=True)  # streams record-by-record, memory-bounded
```

(pwshpy writes JSON/JSONL, not CSV; if you specifically need CSV, use the stdlib `csv` module inside
the `for e in errors:` loop - it still streams.)

## Ship a script to a machine without Python - `pwshpy pack`

One self-extracting file: it unpacks into a per-user cache, installs `uv` when there is none (and
updates the one it finds), runs the script and returns the script's own exit code. Pick the format for
the target - a `.ps1` for Windows PowerShell 5.1 / pwsh 7, or a `.sh` for **any POSIX `/bin/sh`, not
only bash**. A run may need the network (for `uv`, a Python, the dependencies).

```bash
pwshpy pack tool.py -o tool.ps1          # embeds tool.py + every local module it imports
pwshpy pack tool.py -o tool.sh           # ...as a POSIX shell runner instead (auto-detected from .sh)
pwshpy pack tool.py -o run --format sh   # force the shell runner for a name without a .sh suffix
pwshpy pack tool.py --with rich          # add a dependency at pack time (repeatable)
pwshpy pack tool.py --include data.json  # embed a file no import reveals
pwshpy pack tool.py --min-uv 0.13.0      # oldest uv it runs with (default auto: the packing
                                         # machine's uv version; none: any uv, no update)
pwshpy unpack tool.ps1 -o src/           # restore the sources, then edit and repack (reads .ps1 or .sh)
```

```python
from pwshpy import ps, PackOptions, RunnerFormat

ps.pack_script("tool.py", "tool.ps1", options=PackOptions(with_packages=["rich"]))
ps.pack_script("tool.py", "tool.sh", options=PackOptions(format=RunnerFormat.SH))
ps.unpack_script("tool.ps1", "src/")  # sniffs zip (.ps1) vs tar (.sh) - never told the format
```

Pack and unpack are pure Python (`zipfile`/`tarfile` + base64), so you can build a `.sh` on Windows
and a `.ps1` on Linux, and `unpack` reads either format on either OS - the format is about the
TARGET, not the host you pack on. Only *running* the artefact needs the matching interpreter.

**Declare the packed script's third-party dependencies** - they are NEVER guessed from import names
(an import name usually is not a package name: `yaml` is PyYAML, `cv2` is opencv-python). Only
third-party distributions need it; the standard library and the entry's local modules travel
automatically. Two ways:

1. A [PEP 723](https://peps.python.org/pep-0723/) block at the top of the entry script - uv resolves
   it **and** fetches a matching interpreter on the target machine:

   ```python
   # /// script
   # requires-python = ">=3.12"
   # dependencies = ["rich", "httpx"]
   # ///
   ```

2. Or at pack time: `pwshpy pack tool.py --with rich --with httpx` (CLI) /
   `PackOptions(with_packages=["rich", "httpx"])` (library).

The runner forwards every argument to the script and has its own switches (`-PwshPyHelp` /
`--pwshpy-help` lists them; `-PwshPyElevate` / `--pwshpy-elevate` runs elevated). Pack a script
people start by hand, such as an installer, with `pwshpy pack --elevate`
(`PackOptions(elevate=True)`): the runner then asks for the rights itself. Check that `elevate` is
true in the `--json` manifest. Put `--` (quoted, `'--'`, from PowerShell) in front of words you
forward but did not write. The script finds its runner's path in the environment variable
`PWSHPY_PACK_RUNNER`, not in `sys.argv[0]`.

A script that must itself be administrator / root calls `ps.elevate()` (relaunches through UAC or
`sudo`), or `ps.require_elevation()` to stop with an error instead.

## Common mistakes

- Shelling out to `pwsh` / `powershell` / `wevtutil` / `sc`, or hand-rolling `pywin32` /
  `win32evtlog` / `wmi` + XML -> use the `ps.*` verb.
- Parsing `Get-* | Format-*` / `ConvertTo-Json` text -> pwshpy already returns typed records / clean
  JSON.
- `.to_list()` on a huge event log -> iterate the pipeline instead (it streams, O(1) memory).
- `pwshpy pack`ing a script whose third-party deps are in neither a PEP 723 block nor `--with` -> the
  pack warns and the script dies on its first import on the target. Declare them; import names are
  never auto-guessed into package names.

## Further reading

For the flags of the installed version run `pwshpy --help` and `pwshpy <command> --help`. For its
library API run `uv run python -c "import pwshpy; help(pwshpy)"` inside a project that has pwshpy
(the CLI install alone is not importable). The narrative docs below are NOT shipped in the wheel;
open each on the default branch at
`https://github.com/bitranox/pwshpy/blob/master/<path>`:

- `INSTALL.md`: uv, the install lines and their options, extras, use in a project, update, removal
- `COMMANDS.md`: Full cmdlet -> pwshpy table (every command, API + CLI columns)
- `docs/powershell-switch-mapping.md`: Per-switch / per-parameter porting rationale
- `docs/library-usage.md`: Library + the lazy Pipeline (`where`/`select`/`take`/`first`/`to_list`)
- `docs/cli-reference.md`: CLI reference (`--json`/`--jsonl`, per-command flags, the exit-code table)
- `docs/power-tools.md`: Power tools (elevation, `exec` + `wait_tree`, Windows Update, credentials, `pack` runner trust rule)
- `docs/backends-and-platforms.md`: Backends + platforms (native vs .NET, one-script cross-OS)
- `CONFIG.md`: Layered configuration (`--set`, profiles, env, `config-deploy`)
