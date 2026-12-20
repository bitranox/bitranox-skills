---
name: coding-python-pwshpy
description: Use when issuing or running PowerShell (pwsh) commands, or writing, modifying, or debugging a PowerShell / .ps1 script - prefer pwshpy instead - a genuinely Pythonic PowerShell (typed records + a lazy pipeline over native OS bindings, never a pwsh.exe subprocess, never text parsing), as a Python library (from pwshpy import ps) or the pwshpy CLI (install/run via uv - `uv tool install pwshpy` or `uvx pwshpy`). Better error handling and reporting (real exceptions and real exit codes, nothing silently swallowed) plus clean typed JSON instead of Get-* text. Covers using pwshpy and translating cmdlets / .ps1 to it.
---

# using-pwsh

pwshpy is a genuinely Pythonic PowerShell: typed records + a lazy pipeline over native OS bindings
(win32 / wmi / winreg / psutil / socket / systemd / pwd), never a `pwsh.exe` subprocess and never
text parsing. When you are about to write a PowerShell command or a `.ps1`, shell out to
`pwsh` / `wevtutil` / `sc`, or hand-roll `pywin32` / `win32evtlog` with manual XML - reach for pwshpy
instead. Source and full docs: https://github.com/bitranox/pwshpy (this repo is itself a Claude Code
plugin/marketplace: install anywhere with `/plugin marketplace add bitranox/pwshpy` then
`/plugin install pwshpy`).

## When to use

- About to **issue or run any PowerShell command** - a `Get-*` / `Set-*` cmdlet, a `pwsh` one-liner,
  or a `.ps1` - for OS/admin work (processes, services, event log, registry, scheduled tasks, ACLs,
  local accounts, files, network, credentials, known folders, desktop shortcuts). Prefer pwshpy
  **even for a single one-off command.**
- Want **better error handling and reporting**: a failed command should raise / exit non-zero with a
  clear message, not be silently swallowed. PowerShell's default is a *non-terminating* error you
  must remember `-ErrorAction Stop` (or `$?`/`$LASTEXITCODE`) to catch; pwshpy failures are real
  Python exceptions (`PwshPyError` and subtypes) in the library and a real non-zero exit with a
  message on the CLI - nothing quietly skipped (a listing that skips an item it cannot read logs a
  WARNING naming it, and `strict=True` makes it raise instead).
- About to shell out to `pwsh` / `powershell` / `wevtutil` / `sc`, or hand-roll `pywin32` / `wmi` /
  `win32evtlog` with manual XML parsing.
- Want typed objects instead of text you re-parse; a memory-bounded read of a huge event log; or one
  script that runs on Windows AND Linux.
- On the command line: clean JSON + a real exit code instead of `Get-* | ConvertTo-Json` (and its
  single-item-collapse quirk).
- Need to **hand a Python script to a machine with no Python** (a Windows admin, a colleague):
  `pwshpy pack tool.py` makes one self-extracting file that installs `uv` and runs it - a `.ps1`
  for Windows or a `.sh` for any POSIX `/bin/sh` (not only bash). Declare third-party deps in a
  PEP 723 block or with `--with`.

**Not installed?** pwshpy is one `uv tool install pwshpy` away (or run ad-hoc with
`uvx pwshpy ...`), so reach for it rather than falling back to raw `pwsh`.

**When NOT:** a PowerShell **module-only** cmdlet with no pwshpy wrapper -> still use pwshpy via
`ps.cmdlet("Verb-Noun", **params)` (needs the `[full]` extra). A genuinely interactive PowerShell TUI
is out of scope.

## Core idea

Typed Pydantic records stream through a lazy `Pipeline`
(`.where(pred).select(fn).take(n).first() / .to_list()`) over native bindings. Two backends, same
records: **native** (win32/wmi/winreg/psutil/socket/systemd/pwd - fast, the default) and **.NET**
(the real PowerShell 7 SDK hosted in-process, behind `pip install "pwshpy[full]"`, for the
AD/Exchange/Azure long tail and running any `.ps1`). Never spawns `pwsh.exe`; never parses text.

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

`--jsonl` streams one record per line (lazy end to end); `--json` emits a single array; the default
is a human table. Why prefer it over `pwsh`: typed JSON (no `ConvertTo-Json` single-item-collapse
quirk), a real process exit code, UTF-8 with no BOM, memory-bounded streaming, and real errors (a
failure exits non-zero with a message, not a swallowed non-terminating error). See `pwshpy --help`
and `pwshpy <command> --help`.

An enum field in the JSON is the enum's **value**, never the upper-case member name - filter on the
exact string: service status `"Running"` / `"Stopped"`, event level `"Error"` / `"Warning"` /
`"Information"` / `"Verbose"`, but process status lowercase (`"running"`, psutil's values) and
connection state upper-case (`"LISTEN"`). Service status, start type, event level and registry
value type read as `"Unknown"` when the OS reports a value pwshpy does not name. So the jq above
uses `.status == "Running"`, not `"RUNNING"`. In Python compare the enum member directly
(`s.status is ServiceState.RUNNING`).

## Translate a cmdlet / .ps1

Method: replace each cmdlet with its `ps.*` verb; filter/shape in Python (or `jq` over `--jsonl`);
anything without a wrapper -> `ps.cmdlet("Verb-Noun", **params)`. pwshpy removes these PowerShell
traps for free: single-item collapse, `$null`-operand order, a forgotten `-ErrorAction Stop` (every
failure raises), the `$x = Get-WinEvent` memory blow-up (reads stream, memory-bounded), `Out-File`
UTF-16/BOM, and localized `Administrators` / SID (records key on SID / uid, not a translated name).

| PowerShell | pwshpy (library) | CLI |
|---|---|---|
| `Get-Process` | `ps.get_process()` | `pwshpy get_process` |
| `Get-Service` | `ps.get_service()` | `pwshpy get_service` |
| `Start-Service N` | `ps.start_service("N")` | `pwshpy start_service N` |
| `Get-WinEvent -LogName L` | `ps.get_win_event("L")` (streams) | `pwshpy get_win_event L` |
| `Get-ChildItem P` | `ps.get_child_item("P")` | `pwshpy get_child_item P` |
| `Get-Content P` | `ps.get_content("P")` | `pwshpy get_content P` |
| `Get-ItemProperty HKLM:\SOFTWARE\K` (reg) | `ps.get_item_property(r"HKLM\SOFTWARE\K")` (hive form, never `HKLM:\`) | `pwshpy get_item_property HKLM/SOFTWARE/K` |
| `Get-Acl P` | `ps.get_acl("P")` | `pwshpy get_acl P` |
| `Get-LocalUser` | `ps.get_local_user()` | `pwshpy get_local_user` |
| `Get-ScheduledTask` | `ps.get_scheduled_task()` | `pwshpy get_scheduled_task` |
| `Get-CimInstance C` | `ps.get_cim_instance("C")` | `pwshpy get_cim_instance C` |
| `Get-CimInstance C -Namespace NS \| Invoke-CimMethod -MethodName M` (read-only methods only) | `ps.invoke_cim_method("C", "M", namespace="NS", arguments={...})` | `pwshpy invoke_cim_method C M --namespace NS --arg NAME=VALUE` |
| `Test-Connection H` | `ps.test_connection("H")` | `pwshpy test_connection H` |
| `Resolve-DnsName N` | `ps.resolve_dns_name("N")` | `pwshpy resolve_dns_name N` |
| `Invoke-WebRequest U` | `ps.invoke_web_request("U")` | `pwshpy invoke_web_request U` |
| `Invoke-WebRequest U` (bounded) | `ps.invoke_web_request("U", max_bytes=N)` (longer body raises `ResponseTooLargeError`) | `pwshpy invoke_web_request --max-bytes N U` |
| `Get-ADUser` (module) | `ps.get_ad_user(Filter="*")` / `ps.cmdlet("Get-ADUser", Filter="*")` | `pwshpy get_ad_user -p Filter=*` |
| `Stop-Service N -NoWait` | `ps.stop_service("N", wait=False)` (returns at once, typically `StopPending`) | `pwshpy stop_service --no-wait N` |
| `& prog a b` | `ps.exec(["prog", "a", "b"], timeout=S).check()` | `pwshpy exec --timeout S -- prog a b` |
| `& prog a b` (bounded output) | `ps.exec(["prog", "a", "b"], max_output_bytes=N)` (first N bytes of each stream; `.truncated` says one was cut) | `pwshpy exec --max-output-bytes N --json -- prog a b` |
| `Start-Process P -Wait` (whole tree) | `ps.exec(["P"], wait_tree=True, timeout=S)` | `pwshpy exec --wait-tree --timeout S -- P` |
| `Get-WindowsImage -ImagePath W -Index N` | `ps.get_windows_image("W")` (every image), `index=N` (one; any OS, no DISM) | `pwshpy get_windows_image W [--index N]` |
| Windows Update search (`Get-WindowsUpdate`, `IUpdateSearcher.Search`) | `ps.get_windows_update(criteria=C, timeout=S)` (read-only) | `pwshpy get_windows_update --timeout S` |
| `whoami /user` | `ps.get_current_identity()` (from the token, never `USERNAME`) | `pwshpy get_current_identity` |
| `Register-ScheduledTask` + `-Principal` / `-Trigger` | `ps.register_scheduled_task("\\T", program="P", principal=TaskPrincipal.system(), triggers=[DailyTrigger(at=dt)])` | `pwshpy register_scheduled_task \T --program P --run-as local_system --run-level highest --daily 2026-11-01T03:00:00+01:00` |
| `... -Settings (New-ScheduledTaskSettingsSet ...)` | `settings=TaskSettings(allow_start_if_on_batteries=True, stop_if_going_on_batteries=False, execution_time_limit=timedelta(hours=72))` | `--allow-start-if-on-batteries --dont-stop-if-going-on-batteries --execution-time-limit 72:00:00` |
| `#Requires -RunAsAdministrator` / `-Verb RunAs` | `ps.require_elevation()` / `ps.elevate()` | `pwshpy --elevate <command>` |
| `[Environment]::GetFolderPath('Desktop')` | `ps.get_known_folder(KnownFolder.DESKTOP)` (a `Path`, `None` when missing; any OS) | `pwshpy get_known_folder Desktop` |
| WScript.Shell `CreateShortcut(P)` + `.Save()` | `ps.new_shortcut("P", target=T, arguments=["a", "b"], force=False)` (Windows; returns the stored `ShortcutInfo`) | `pwshpy new_shortcut P --target T [-f] -- a b` |
| WScript.Shell `CreateShortcut(P)` (read) | `ps.get_shortcut("P")` (Windows) | `pwshpy get_shortcut P` |
| *anything else* | `ps.cmdlet("Verb-Noun", **params)` (needs `[full]`) | `pwshpy cmdlet Verb-Noun -p K=V` |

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

Scheduled-task inputs (`from pwshpy import ...`): `TaskPrincipal(user_id=..., logon_type=TaskLogonType.S4U,
run_level=TaskRunLevel.HIGHEST)` with `user_id` a SID or a `WellKnownSid` member on Windows and a decimal
uid on Linux (an account name is refused); `TaskPrincipal.system()` is SYSTEM, elevated. `triggers` is a
sequence of `TaskTrigger`: `OnceTrigger(at=dt)`, `DailyTrigger(at=dt, every_days=1)`,
`BootTrigger(delay=timedelta(...))`, `LogonTrigger(user_id=SID)`; every `dt` must carry a UTC offset.
Logon triggers, `every_days > 1` and a logon type are Windows-only (`PlatformUnsupportedError` on Linux).
The first argument is the whole task path (`-TaskPath \Maint\ -TaskName Repair` is `"\\Maint\\Repair"`),
`-Execute` is `program=` and `-Argument` is `arguments=` as one string, `arguments="/quiet /log"` (CLI
`--program`, `--arguments`). No trigger means the
task runs only on demand (`ps.start_scheduled_task`). `settings=TaskSettings(...)`
takes six fields, each a `New-ScheduledTaskSettingsSet` switch in positive form (a `-Dont...`/`-Disallow...` switch sets its
field to False): `allow_start_if_on_batteries`,
`stop_if_going_on_batteries`, `execution_time_limit` (a whole-second `timedelta`, 0 = no limit),
`multiple_instances` (`TaskMultipleInstances.PARALLEL`/`QUEUE`/`IGNORE_NEW`/`STOP_EXISTING`, on the CLI
`Parallel`/`Queue`/`IgnoreNew`/`StopExisting`), `allow_hard_terminate`, `allow_demand_start`. An unset field
keeps the OS default; Linux refuses a value systemd has no analog for, and only these (`PlatformUnsupportedError`:
`stop_if_going_on_batteries=True`, and any `multiple_instances` but `IGNORE_NEW` without a daily trigger). The CLI
has a flag pair per bool field (`--allow-start-if-on-batteries`/`--disallow-start-if-on-batteries`,
`--stop-if-going-on-batteries`/`--dont-stop-if-going-on-batteries`, `--allow-hard-terminate`/`--disallow-hard-terminate`,
`--allow-demand-start`/`--disallow-demand-start`), `--execution-time-limit` (seconds or `HH:MM:SS`, hours may exceed 23) and
`--multiple-instances`; `pwshpy register_scheduled_task --help` lists them.

**One-shot privileged work as a SYSTEM task.** Register it with `principal=TaskPrincipal.system()`
and NO trigger, then run it with `ps.start_scheduled_task`: a `OnceTrigger` (or `schtasks /SC ONCE`)
stays armed when the launcher dies before its cleanup (an exception, Ctrl-C, a dropped ssh session)
and fires unattended later. Deleting the definition (`unregister_scheduled_task`, COM `DeleteTask`)
or disabling it does NOT stop an instance that is already running, nor its child processes;
`stop_scheduled_task` (COM `Stop`) ends the instance with its whole process tree (observed on a
Windows 25H2 guest within about 5 s, a powershell -> uv -> python chain included). So on success
unregister the definition once the job has started (the run carries on): poll
`ps.get_scheduled_task(folder, task_name=name).first()` until its `last_run_time` is set or its
`state is TaskState.RUNNING`, then unregister. On every failure or interrupt path
(`try`/`except BaseException`, since Ctrl-C raises `KeyboardInterrupt`; never `finally`, which also
runs on success and would stop the job) stop it and unregister it, each in its own
`try`/`except NativeCallError` (the definition may not exist yet), then re-raise. Set
`execution_time_limit`, `multiple_instances=TaskMultipleInstances.IGNORE_NEW` and both battery
fields (`allow_start_if_on_batteries=True`, `stop_if_going_on_batteries=False`) explicitly rather
than inheriting the OS defaults. Under SYSTEM, `USERNAME` and `USERDOMAIN` name the computer account
(`DOMAIN\HOST$`), not SYSTEM, so log the run's identity from the token with
`ps.get_current_identity()`.

`get_process` names a process as psutil does: on Windows `MemCompression` is `Get-Process`'s
`Memory Compression` and PID 0 `System Idle Process` is `Idle`; match by `pid` where it matters.
A `ProcessInfo` carries no command line, so it cannot tell two `python.exe` apart. On Windows read
it from WMI, `ps.get_cim_instance("Win32_Process", where="Name = 'python.exe'")`, each instance's
`properties["CommandLine"]` (with `ProcessId` and `ParentProcessId` beside it); not `wmic`, which
current Windows 11 no longer ships.

Known folders and shortcuts: `get_known_folder` takes a `KnownFolder` member or its .NET
`SpecialFolder` name (`Desktop`, `MyDocuments`, `LocalApplicationData`, `ApplicationData`,
`CommonApplicationData`, `Programs`; exact case in the library, any case on the CLI) and returns what
pwsh's `GetFolderPath` returns on that OS (a redirected Windows Desktop included), `None` where pwsh
returns `""`; `Programs` off Windows raises `PlatformUnsupportedError`. Never guess
`Path.home() / "Desktop"`. `new_shortcut`'s `target` must be an absolute Windows path or start with
`%NAME%\` (a bare `notepad.exe` is a `ConfigurationError`), and `arguments` is an argv list (a str
is refused, never split), stored joined by `subprocess.list2cmdline`. Values Windows would silently
truncate are refused up front (`ConfigurationError`: target and `.lnk` path 259 characters, joined
arguments 32767, description / working directory / icon 260); an env-prefixed target whose
*expansion* passes 259 is refused by Windows itself (`NativeCallError` 0x80004005, nothing written).
An existing file needs `force=True`; no directory is created.

### Read-only CIM methods (`invoke_cim_method`, Windows)

Some WMI values exist only as method results (BitLocker conversion and lock status, key protectors,
TPM readiness). `ps.invoke_cim_method(class_name, method_name, *, where=None, namespace="root/cimv2",
arguments=None)` calls the method on each instance `where` selects (a static method such as
`StdRegProv.GetStringValue` runs once, on the class) and streams one `CimMethodResult` per instance:
`class_name`, `method_name`, `instance_path` (the WMI relative path), `return_value` and
`out_parameters` (unsigned integers reported unsigned).

- Read-only by construction: only methods on `pwshpy.domain.cim_methods.READ_ONLY_CIM_METHODS` run -
  `Win32_EncryptableVolume` (`root/cimv2/Security/MicrosoftVolumeEncryption`): `GetConversionStatus`,
  `GetLockStatus`, `GetKeyProtectors`, `GetKeyProtectorType`, `GetProtectionStatus`,
  `GetEncryptionMethod`, `GetVersion`; `Win32_Tpm` (`root/cimv2/Security/MicrosoftTpm`): `IsReady`,
  `IsOwned`, `IsActivated`, `IsEnabled`, `IsEndorsementKeyPairPresent`, `GetDictionaryAttackParameters`,
  `GetCapLockoutInfo`; `Win32_Process`: `GetOwner`, `GetOwnerSid`; `StdRegProv` (`root/default`):
  `GetStringValue`, `GetDWORDValue`, `EnumKey`, `EnumValues`. Anything else raises
  `CimMethodNotAllowedError` at the call, with no bypass; readers of secrets (the recovery password,
  `GetOwnerAuth`) are deliberately absent. Names match in any case.
- A non-zero `return_value` is DATA, not an exception: it is the method's answer for that instance
  (e.g. `0x80310008` FVE_E_NOT_ACTIVATED from `GetKeyProtectorType` on an unencrypted volume), so one
  locked volume does not hide the others. Check `r.return_value == 0` before reading `out_parameters`.
- `arguments` values are `str`, `int` or `bool`, typed from the method's schema (a decimal `str` fits an
  integer, `"true"`/`"false"` a boolean). No error message repeats an argument value.
- BitLocker needs an elevated process (`NativeAccessDeniedError` otherwise).

```python
from pwshpy import ps

BL = "root/cimv2/Security/MicrosoftVolumeEncryption"
for r in ps.invoke_cim_method("Win32_EncryptableVolume", "GetConversionStatus", namespace=BL):
    if r.return_value == 0:
        print(r.instance_path, r.out_parameters["ConversionStatus"], r.out_parameters["EncryptionPercentage"])
# A protector ID belongs to one volume: select that volume (WQL doubles each backslash).
for vol in ps.get_cim_instance("Win32_EncryptableVolume", namespace=BL):
    one = "DeviceID = '{}'".format(vol.properties["DeviceID"].replace("\\", "\\\\"))
    found = ps.invoke_cim_method("Win32_EncryptableVolume", "GetKeyProtectors", namespace=BL, where=one).first()
    if found is None or found.return_value != 0:
        continue
    for pid in found.out_parameters.get("VolumeKeyProtectorID") or []:
        kind = ps.invoke_cim_method(
            "Win32_EncryptableVolume",
            "GetKeyProtectorType",
            namespace=BL,
            where=one,
            arguments={"VolumeKeyProtectorID": pid},
        ).first()
        print(vol.properties["DriveLetter"], kind.out_parameters.get("KeyProtectorType") if kind else None)
ready = ps.invoke_cim_method("Win32_Tpm", "IsReady", namespace="root/cimv2/Security/MicrosoftTpm").first()
```

## Errors, timeouts and exit codes

Every failure raises a `PwshPyError` subclass, except a bad argument (`ValueError`, CLI exit 22, 87 on Windows);
catch a subclass before its parent:

- `NativeCallError` - an OS call failed, `.check()` saw a nonzero exit, or a `strict=True` listing
  hit an item it cannot read. Its subclasses: `OperationTimeoutError` (`.timeout` holds the limit:
  `exec(timeout=)`, a service start/stop/restart that did not settle - the control WAS issued -,
  `get_windows_update`, `wait_process(timeout=)`, `resolve_dns_name(timeout=)`, `download_file`,
  `invoke_web_request` and `invoke_rest_method` (a connect or read that stalls past `timeout=`,
  default 30 s) and, on Linux, the local-account verbs (`new_local_user`, `remove_local_user`,
  `enable_local_user`, `disable_local_user`, `new_local_group`, `remove_local_group`,
  `add_local_group_member` and `remove_local_group_member`, whose `timeout=`, default 30 s, bounds
  all of the verb's commands together)), `ResponseTooLargeError` (`.limit` holds the cap: an
  `invoke_web_request` / `invoke_rest_method` body longer than `max_bytes=`, CLI `--max-bytes`, exit
  1; at most `max_bytes + 1` bytes are read) and `ElevationDeclinedError` (the UAC prompt or sudo's
  password refused, or a sudo that caches no credential, `timestamp_timeout=0`: `elevate()` first
  runs the program the relaunch runs (its Python interpreter) as `<python> -c pass` under `sudo -n`,
  silently, to learn whether it may run without a password, and if so relaunches under `sudo -n`
  with no prompt; only otherwise does it ask once with `sudo -v` - with no terminal to ask on, that
  fails and raises this error - and, once `sudo -v` succeeds and sudo has cached the credential,
  relaunches under `sudo -n`) and `NativeAccessDeniedError` (a call
  refused for lack of rights: `E_ACCESSDENIED`, `EACCES`, `EPERM`, psutil `AccessDenied`, a systemd
  or Secret Service D-Bus `AccessDenied` or `InteractiveAuthorizationRequired` - a Windows service
  stop denied, a credential vault the keyring refuses,
  `stop_service` as a non-root Linux user, a file or registry key the caller cannot open).
  `NativeAccessDeniedError` is also a `PermissionError`, so `except PermissionError` catches it;
  `errno` holds the POSIX code when the failure carried one. Any other refusal is the plain
  `NativeCallError`, which `except PermissionError` does NOT catch - a missing executable, an error
  from the Secret Service other than a refusal, a shadow-utils command's non-zero exit, and any
  other D-Bus error reply
  from systemd (its message names the D-Bus error). Every `NativeCallError`
  carries `.hresult`, the unsigned 32-bit HRESULT when the native error had one, a Win32 code
  converted with `HRESULT_FROM_WIN32` (so a registry or file open refused with Win32 error 5
  reads `0x80070005`, `E_ACCESSDENIED`), else `None` (always `None` for a Linux or macOS
  failure, where the type and `errno` are the signal): branch on it, never on the localized
  message. `.dbus_error_name` holds the error name of a failed D-Bus call (systemd, Secret Service),
  such as `org.freedesktop.systemd1.NoSuchUnit` (the unit is not loaded), and is `None` for any other
  failure: on Linux branch on that, never on the message text. Catch `NativeAccessDeniedError`,
  `OperationTimeoutError`, `ResponseTooLargeError` and `ElevationDeclinedError` first, then
  `NativeCallError`. The wait and read-back of a Linux service verb (`stop_service(wait=False)` reads back too) raise
  `NativeCallError` when systemd does not answer (only `NoSuchUnit` reads as a stopped unit), while the `get_service`
  listing keeps a field's default. `register_scheduled_task`, `enable_scheduled_task` and `disable_scheduled_task` raise
  `NativeCallError` when a read of the unit file state, the unit or its `ActiveState` fails, while the `get_scheduled_task` listing
  keeps a field's default.
- `ElevationDirectoryError` (Windows, not a `NativeCallError`): `elevate()` called from, or given, a directory on
  a `net use` drive, raised before any prompt and naming the drive's UNC path, because the elevated child would
  run from that path. Change to a local path, or pass that UNC path as `cwd=` if you mean it. The script of a
  `python Z:\tool.py` start raises it too, also before any prompt, when `EnableLinkedConnections` is not set, naming
  the script's UNC path, because the elevated child has no such drive letter; copy the script to a local path, or
  start it by that UNC path, which the elevated account must be able to reach. With the policy set and the machine
  rebooted since, it runs; set but not yet rebooted, it gets the prompt and `elevate(wait=True)` then returns 2. A
  console-script `.exe`, or a `python.exe` running a local script, on the drive is never refused: Windows runs the
  program from the UNC path. An `argv` that differs from `sys.argv`, and a `python -m` start, are not judged.
- `ElevationRequiredError` (`require_elevation()`), `PlatformUnsupportedError` (no analog on this OS),
  `ConfigurationError` (also an enum argument naming no member, or `UNKNOWN` for a write such as
  `set_service`, a `newline` outside `LineEnding`, a `max_bytes` / `max_output_bytes` below 1 - on the
  CLI `--max-bytes 0` / `--max-output-bytes 0` is a usage error, exit 2), `PowerShellError` /
  `FeatureUnavailableError` (.NET, `[full]`; `run`, `cmdlet`
  and the module wrappers `get_ad_user`, `get_ad_group`, `get_ad_computer`, `get_mailbox`, `get_az_vm`
  and `get_az_resource_group` raise `PowerShellError` past their `timeout`, default none), `PackError`,
  `CimMethodNotAllowedError` (`invoke_cim_method` with a method outside the read-only allowlist, raised by the
  call itself, before WMI is contacted).
  `test_connection` returns `reachable=False` past its `timeout`; `elevate(wait=True)` has no limit.
- An HTTP answer urllib does not follow (a refused 3xx such as a redirect loop, 304, 4xx, 5xx)
  makes `invoke_web_request` and `invoke_rest_method` raise `NativeCallError` naming the status and
  the start of the body, as the cmdlets do; pass `skip_http_error_check=True` (CLI
  `--skip-http-error-check`, pwsh's `-SkipHttpErrorCheck`) to read such an answer; there
  `invoke_rest_method` gives None (CLI: `null`) for an empty or whitespace-only body, where
  `Invoke-RestMethod` returns the body text. `download_file` always raises for one. A redirect to a
  scheme other than `http`/`https` raises before anything connects to it.

`get_service()` and `get_scheduled_task()` skip, with a logged WARNING, an item the caller cannot
read; pass `strict=True` (CLI `--strict`) when "not listed" must mean "does not exist" (a raise
then means this caller cannot tell; ask again elevated).
`get_windows_update` runs the search in a `spawn` child that re-imports the calling script, so that
script needs an `if __name__ == "__main__":` guard (without it: `NativeCallError`, "worker exited
without a result"); the search returns its whole result on the first iteration, so `.take(n)` does
not shorten it. Select updates by category through `category_details[].category_id` (the
category GUID, lower case, e.g. `0fa1201d-4330-4fa8-8ae9-b877473b6441` for Security Updates),
never through `categories` or `title`, which the Windows Update agent localizes:
`.where(lambda u: any(c.category_id == GUID for c in u.category_details))`. `exec` drops the output
written before a timeout.

CLI and packed-runner exit codes (an error also writes one `ErrorName: message` line, or a
`pwshpy: ...` line from a runner, to stderr): 0 ok, 1 any other `PwshPyError`, 2 usage error, 13 a
native call refused for lack of rights (`NativeAccessDeniedError`; 5 on Windows, whatever errno or
HRESULT the call reported), 22 a refused value (`ValueError`; 87 on Windows), 64 a relative or empty
`-PwshPyUv` / `--pwshpy-uv`, 70 the runner failed before the script ran (the elevated `.ps1` child,
an elevated run that cannot return to the caller's directory, or a `.ps1` `-PwshPyElevate` on Linux
or macOS with no home for root or no `/bin/sh`: `pwshpy: cannot elevate:`), or `pwshpy --elevate`
refused a directory or script on a `net use` drive (that `pwshpy: cannot elevate:` line too), 77
elevation declined (`pwshpy --elevate`, `-PwshPyElevate`, `--pwshpy-elevate`; stderr line
`pwshpy: elevation declined`), 78 a configuration `config` or `logdemo` cannot load (a bad `--set`,
`.env` line, `LOG_*` variable or configuration file) or a permission setting `config-deploy` refuses
(one `Error:` line per problem), 110 `OperationTimeoutError`, 127 a missing or untrusted `uv` (an
install of uv that failed, or found no curl or wget, counts as missing; run elevated, also an
untrusted managed Python, pack cache, temporary directory, git configuration file, or an old or
untrusted git), or no `sudo` for a runner's elevation. `pwshpy exec`, `pwshpy --elevate <command>`
(a no-op when already elevated) and a runner otherwise return the program's, command's or script's
own code, so check the stderr line too.

## Still writing a `.ps1`? Eleven traps

When a `.ps1` is still the deliverable (pwshpy is not wanted on the target, or the script only
forwards to a native tool), each of these passes a quick test and fails in use. `5.1` is Windows
PowerShell, `7` is pwsh 7 (checked on 5.1.26100 and 7.6.6 unless the notes below the table say
otherwise); a trap listed for one shell does not occur on the other.

| Trap | Shells | Do instead |
|---|---|---|
| `[CmdletBinding()]` or any `[Parameter()]` attribute makes the script advanced, so a forwarded `-v` / `-d` / `-ea` binds to `-Verbose` / `-Debug` / `-ErrorAction` and never reaches the child | 5.1 and 7 | no param block in a forwarding wrapper; read `$args` by hand (it keeps empty strings, quotes and `-v`) |
| A function returns everything written to its output stream: `Write-Output "--- step"` then `return $p.ExitCode` makes `$rc = Step` an array, so `exit (Step)` and `if ($rc -ne 0)` both go wrong | 5.1 and 7 | narrate with `Write-Host`, so the value is the function's only output; or call `exit` inside the function that ran the child |
| `curl` and `wget` are aliases of `Invoke-WebRequest`: `curl -fsSL -o f url` fails on the parameter name, writes no file, and `$LASTEXITCODE` stays empty | 5.1 | spell the binary: `curl.exe` (and `tar.exe`) |
| Native stderr becomes error records: under `$ErrorActionPreference = 'Stop'`, `& tool 2>&1 \| ForEach-Object { ... }` dies with `NativeCommandError` even when the tool succeeded | 5.1 | `& tool > out.txt 2>&1`, then read the file; check `$LASTEXITCODE` and the tool's result before believing it failed |
| `pwsh -File s.ps1 --out=C:\data` is split at the colon before the script runs: it arrives as `--out=C` and `\data` | 7 (`powershell.exe -File` keeps it whole) | document the space form `--out C:\data`; nothing inside the script can repair it |
| A probe reading a file another process may be writing (`Get-FileHash` or `Get-Content` in an "is the cache valid?" check before taking a lock) throws under `Stop` and ends the script | 5.1 and 7 | wrap the probe in `try/catch` returning `$false`, so a race means "re-extract under the lock"; the lock never covers a read made before it |
| A number printed as text by `-f`, `.ToString()`, `Write-Host` args or bare output takes the culture: a German host prints `444,2`, the caller's `float()` raises, `[0-9.]+` keeps `444` | 5.1 and 7 | emit `$v.ToString([cultureinfo]::InvariantCulture)` or an integer; or parse `[0-9.,]+`, swap `,` for `.`; test on the host's real bytes |
| `icacls p /grant:r SYSTEM:F Administrators:F` on a non-English host: the name does not resolve, icacls exits 1332 and applies NONE of the grants; `& echo ok` or `>nul` hides it | 5.1 and 7 | grant by SID: `*S-1-5-18:(OI)(CI)F`, `*S-1-5-32-544:(OI)(CI)F`; fail on `$LASTEXITCODE -ne 0`; read `icacls p` back |
| `Get-Content -Raw f \| ConvertTo-Json` serialises the string with its added `PSPath`, `PSParentPath`, `PSChildName`, `PSDrive`, `PSProvider` and `ReadCount` properties: an object where the reader expects a string | 5.1 | cast it, `[string](Get-Content -Raw f)`, or read with `[IO.File]::ReadAllText($f)` |
| `powershell -File s.ps1 a,b` or `pwsh -File s.ps1 a,b` passes ONE string `a,b`: the comma builds an array only inside PowerShell, so a `[string[]]` parameter gets one element | 5.1 and 7 | split it in the script (`$x = $x -split ','`), or pass the values as separate arguments |
| A `"$t: done"` in a double-quoted string reads `$t:` as a scope/drive-qualified variable: a PARSE error, so the WHOLE script never starts, and a task running it exits non-zero with no output | 5.1 and 7 | write `"${t}: done"` or `"$($t): done"`; parse-check every `.ps1` before shipping it (below) |

Test a forwarding wrapper with an empty string, an embedded double quote, `-v` and a `C:\` path.

**Parse-check a `.ps1` before it ships.** A parse error rejects the whole script before its first
line runs, so not even the first log line appears, and a scheduled task, a remote `-File` run or a
CI step reports only a non-zero exit, which reads as "the task never ran". Run the parser first and
require zero errors, with a local `pwsh`, or where none is installed as the first step on the
target itself, before the real run (the target's own parser, often Windows PowerShell 5.1, is the
one that runs the script there). Ship that check as its own small `.ps1` run with
`-File <check.ps1> <script.ps1>` (an inline `-Command` over ssh loses its `$` variables to the
quoting layers):
`param($path); $e = $null; $null = [System.Management.Automation.Language.Parser]::ParseFile($path, [ref]$null, [ref]$e); $e.Count`
(the `$t:` row is checked on pwsh 7.6.3 only; 5.1 is not re-run; the `ConvertTo-Json` and
`a,b` rows on 5.1.26100 and pwsh 7.6.3).

**The number trap breaks the consumer, not the script.** It bites in the Python (or shell) code
that parses text a Windows host printed, typically over ssh, and nothing on that side hints that a
locale is involved. It breaks only on a value with a fraction, so a probe passes for months on
whole numbers and then meets its first `444,2`; a `[0-9.]+` (or `[\d.]+`) regex is worse than the
`float()` crash, because it silently keeps `444` and the gate compares against the wrong number.
String interpolation and concatenation (`"FREEGB=$v"`, `"FREEGB=" + $v`) use the invariant
culture and print `444.2`; `-f`, `.ToString()`, `Write-Host "FREEGB=" $v` and a bare `$v` print
`444,2` (measured on pwsh 7 under `de-DE`). Where you choose the format, emit an integer or an ISO
string rather than a culture-formatted float. Test the parser on bytes the host really returned: a
retyped `444.2` passes every time and proves nothing. pwshpy records carry numbers typed, so the
trap applies only to text a script prints.

**The icacls trap holds for every native tool given a well-known group name**, from cmd as much as
from a `.ps1`: the names are localized (German `Administratoren`), the SIDs are not. One name that
does not resolve refuses the whole command, so the valid grants and `/inheritance:r` are dropped
too and the path keeps its inherited, wider ACL. The exit code 1332 (observed on a German host;
icacls is native, so the shell does not matter) is `ERROR_NONE_MAPPED` ("No mapping between
account names and security IDs was done"; German "Zuordnungen von Kontennamen und
Sicherheitskennungen wurden nicht ..."). cmd's `&` runs the next command whatever the first
returned, so `& echo locked` reports success after a failure: chain with `&&` or check the exit
code. A local user account's own name (`svcuser`) is not localized and can stay a name; only the
built-in and well-known groups and accounts need the SID. Read `icacls p` back and confirm every
grant is listed and, after `/inheritance:r`, that no inherited `(I)` entry remains.
`net localgroup Administrators` takes no SID; add members with
`Add-LocalGroupMember -SID S-1-5-32-544 -Member <user>`. pwshpy's `add_acl_ace` accepts a SID
string (`S-1-5-32-544`) as the trustee on Windows; pass one, because a name is looked up on the
target machine and the English name of a built-in group fails there the same way (pwshpy raises
instead of failing silently).

## Ship a script to a machine without Python - `pwshpy pack`

Hand someone a Python tool as ONE self-extracting file: it unpacks itself into a per-user cache,
makes sure a current `uv` runs it, runs the script, and returns the script's own exit code, with no
Python and nothing pre-installed. With no `uv` found it installs one; with one found it runs
`uv self update` on it at every start (one stderr line only when the version changed or the update
failed), and installs a current uv when the found one is still older than the minimum the pack
recorded; it stops with exit code 127 naming both versions when that install fails, or at once
when `-PwshPyNoInstallUv` was given. Packed with `--min-uv none` it records no minimum and neither
checks nor updates the uv it finds. Pick the format for the target - a `.ps1` for Windows
PowerShell 5.1 / pwsh 7, or a `.sh` for **any POSIX `/bin/sh`, not only bash** (dash, busybox ash,
macOS `sh`, ...). `unpack` is the inverse, so the recipient can read, edit, and repack it.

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

The artefact forwards every argument to your script untouched (empty strings, quotes, unicode,
`-v`/`-d`) and takes its own switches - `-PwshPyHelp`, `-PwshPyInfo`, `-PwshPyClean`,
`-PwshPyNoInstallUv` and `-PwshPyElevate` on the `.ps1`, `--pwshpy-help`, `--pwshpy-info`,
`--pwshpy-clean`, `--pwshpy-no-install-uv` and `--pwshpy-elevate` on the `.sh` - plus
`-PwshPyUv PATH` / `--pwshpy-uv PATH` to pin the `uv` it runs (absolute path; relative or empty
exits 64). `-PwshPyNoInstallUv` / `--pwshpy-no-install-uv` skips both installing and updating uv:
a uv below the packed minimum then ends the run with exit code 127.
The first `--` ends these switches on both runners: put it in front of words you forward but did
not write (a user's command, a value from a file), so a forwarded `-PwshPyUv` or `-PwshPyClean`
reaches the script instead of steering the run; a literal `--` for the script is written `-- --`,
and the elevated relaunch keeps the same split. The script finds its runner's own path in the
environment variable `PWSHPY_PACK_RUNNER` (absolute, as the runner was started; the elevated
relaunch sets it to the same file), not in `sys.argv[0]`, which is its copy in the cache: read it
(`os.environ.get("PWSHPY_PACK_RUNNER")`) to start the runner again, for example elevated. The
variable is absent when the runner cannot name its file, for example a script piped in or read
from stdin. From PowerShell quote every `--`
(`& .\tool.ps1 '--' @words`, `.\tool.ps1 '--' '--'` for a literal one), with or without `&`:
PowerShell drops the first bare `--` of a script call. A `--` inside `@words` passes unchanged. Run
elevated
(administrator, SYSTEM or root) it only runs a `uv` no other account can modify (on POSIX: root
alone), skipping others with a `pwshpy: skipping uv at` line and refusing an untrusted pin with exit
127, and only a uv-managed Python from the running account's own data directory, found with
`uv python find --system`, checked like the `uv` and named to `uv run --python` (the first elevated
run downloads one, so it fails offline or with `UV_PYTHON_DOWNLOADS` `never` / `manual` and none
installed); uv's cache directory, every directory above it and every entry directly in it (uv's
buckets, such as `wheels-v5`) must pass the same check, else exit 127 (`refusing uv's cache
directory`); every uv call it makes reads no `uv.toml` (`--no-config`). On Windows an
elevated process
does not see a `net use` drive unless `EnableLinkedConnections` is set, and the runner does not
switch to the share: from a directory on one the `-PwshPyElevate` child stops with exit 70 naming the drive's UNC path, and a runner on one (`.\tool.ps1` run there too) cannot
start at all, with the child's own exit code rather than 70 and the parent naming its UNC path. Change to a local path, or to the UNC path if you mean it: from
a UNC directory an elevated `cmd.exe` works in `C:\Windows` instead, and a bare program name can run
an executable on the share as administrator. On Linux and macOS the
`.ps1` `-PwshPyElevate` relaunches root pwsh through a fixed `/bin/sh` stub with root's own home
from the passwd database, so root pwsh writes nothing into the caller's home (no
`~/.cache/powershell` entry) and keeps the caller's module directory out of its module path, while
the script still sees the home variables sudo passed (root's `HOME` under a default sudo, the
caller's where sudoers keeps `HOME`). The runner's own silent no-password check runs that same
`/bin/sh` command, so a NOPASSWD rule naming only `pwsh` does not spare the one `sudo -v`
password prompt (with no terminal to ask on: exit 77), and with no home for root in the passwd
database or no `/bin/sh` the run stops with exit 70.

## Every public name

From `pwshpy`: the facade `ps` (an instance of `Ps`; `build_ps()` builds a fresh one),
`get_config()` (the layered configuration the CLI reads) and `print_info()` (the package metadata
`pwshpy info` prints). Object model: `Pipeline` (the lazy stream the listing calls return) and
`PSRecord` (the frozen base of every record). Inputs: `TaskPrincipal`, `TaskSettings`,
`TaskTrigger`, `OnceTrigger`, `DailyTrigger`, `BootTrigger`, `LogonTrigger`, `PackOptions`,
`RunnerFormat`, `LineEnding` (the `newline` of `write_text` / `write_text_stream`). Enums to
compare against: `ProcessStatus`, `ConnectionState`, `TransportProtocol`, `AddressFamily`,
`ServiceState`, `ServiceStartType`, `TaskMultipleInstances`, `ServiceKind`,
`EventLevel`, `TaskState`, `TaskRunLevel`, `TaskLogonType`, `RegistryHive`, `RegistryValueType`,
`AceType` (allow or deny), `AclEntryKind` (whose ACL entry: owner, user, group, mask, ...),
`FileItemType` (the input of `new_item`), `WellKnownSid` (SID strings), `IntegrityLevel`,
`ImageArchitecture`, `KnownFolder` (also the input of `get_known_folder`). Errors: listed above.
Records (`ProcessInfo`, `ServiceInfo`, `WindowsImage`, `WindowsUpdate`, `CurrentIdentity`,
`ScheduledTaskInfo`, `ShortcutInfo`, `CimInstance`, `CimMethodResult`, `PSObjectRecord`,
`PSInvocationResult`, ...) are what the calls return; read their fields.

CLI commands (`pwshpy <command> --help` for flags; most use underscores, `is-elevated`, `config-deploy`
and `config-generate-examples` hyphens), by area:

- processes and system: `get_process`, `stop_process`, `wait_process`, `get_uptime`, `env`,
  `get_computer_info`, `get_current_identity`, `get_hotfix`, `get_windows_image`, `get_windows_update`,
  `restart_computer --yes`, `stop_computer --yes` (Windows; nothing happens without `--yes`)
- network: `get_net_tcp_connection`, `get_net_udp_endpoint`, `get_net_adapter`, `get_net_ip_address`,
  `resolve_dns_name`, `test_connection`, `invoke_web_request`, `invoke_rest_method`, `download_file`
- storage and files: `get_volume`, `get_child_item`, `get_item`, `get_content`, `test_path`, `new_item`,
  `copy_item`, `move_item`, `remove_item`, `write_text`
- services: `get_service`, `start_service`, `stop_service`, `restart_service`, `set_service`
- event log: `get_win_event`, `clear_event_log`
- scheduled tasks: `get_scheduled_task`, `register_scheduled_task`, `unregister_scheduled_task`,
  `enable_scheduled_task`, `disable_scheduled_task`, `start_scheduled_task`, `stop_scheduled_task`
- accounts: `get_local_user`, `get_local_group`, `new_local_user`, `remove_local_user`,
  `enable_local_user`, `disable_local_user`, `new_local_group`, `remove_local_group`,
  `add_local_group_member`, `remove_local_group_member`
- ACLs (Windows and Linux; on macOS each raises `PlatformUnsupportedError` at the call): `get_acl`,
  `add_acl_ace`, `remove_acl_ace`, `set_owner`
- known folders and shortcuts: `get_known_folder` (any OS), `get_shortcut`, `new_shortcut` (Windows)
- registry and CIM (Windows): `get_item_property`, `registry_keys`, `set_item_property`,
  `remove_item_property`, `new_registry_key`, `remove_registry_key`, `get_cim_instance`,
  `invoke_cim_method` (read-only methods only)
- credentials and elevation: `save_credential`, `load_credential`, `delete_credential`, `is-elevated`,
  the global `--elevate`
- running things: `exec`, `pack`, `unpack`; .NET (`[full]`): `run`, `cmdlet`, `get_command`,
  `get_ad_user`, `get_ad_group`, `get_ad_computer`, `get_mailbox`, `get_az_vm`, `get_az_resource_group`
- configuration and diagnostics: `info`, `config`, `config-deploy`, `config-generate-examples`,
  `logdemo` (a logging demo)

## Install

```bash
uv tool install pwshpy            # the CLI on PATH   (or run once: uvx pwshpy@latest --help)
pip install "pwshpy[full]"        # + the .NET backend for ps.run / ps.cmdlet / module cmdlets
```

## Common mistakes

- Shelling out to `pwsh` / `powershell` / `wevtutil` / `sc`, or hand-rolling `pywin32` /
  `win32evtlog` / `wmi` + XML -> use the `ps.*` verb.
- Parsing `Get-* | Format-*` / `ConvertTo-Json` text -> pwshpy already returns typed records / clean
  JSON.
- Forgetting `--jsonl` when piping the CLI to `jq` / `head` (the default human table is not for
  machines).
- Reaching for a PowerShell module cmdlet and giving up -> `ps.cmdlet("Verb-Noun", **params)` (needs
  `[full]`).
- `.to_list()` on a huge event log -> iterate the pipeline instead (it streams, O(1) memory).
- `pwshpy pack`ing a script whose third-party deps are in neither a PEP 723 block nor `--with` -> the
  pack warns and the script dies on its first import on the target. Declare them; import names are
  never auto-guessed into package names.

## Further reading

The CLI and library API are discoverable from the INSTALL (always your version): run
`uvx pwshpy --help` (and `<subcommand> --help`) for per-command flags, and
`python -c "import pwshpy; help(pwshpy)"`. The narrative docs below are NOT shipped in the wheel; open
each on the default branch (latest, matching your `uv`-installed version) at
`https://github.com/bitranox/pwshpy/blob/master/<path>`:

| Topic                                                                                                | Path under `.../blob/master/`       |
|------------------------------------------------------------------------------------------------------|-------------------------------------|
| Full cmdlet -> pwshpy table (every command, API + CLI columns)                                       | `COMMANDS.md`                       |
| Per-switch / per-parameter porting rationale                                                         | `docs/powershell-switch-mapping.md` |
| Library + the lazy Pipeline (`where`/`select`/`take`/`first`/`to_list`)                              | `docs/library-usage.md`             |
| CLI reference (`--json`/`--jsonl`, per-command flags, the exit-code table)                           | `docs/cli-reference.md`             |
| Power tools (elevation, `exec` + `wait_tree`, Windows Update, credentials, `pack` runner trust rule) | `docs/power-tools.md`               |
| Backends + platforms (native vs .NET, one-script cross-OS)                                           | `docs/backends-and-platforms.md`    |
| Layered configuration (`--set`, profiles, env, `config-deploy`)                                      | `CONFIG.md`                         |
