# Errors and exit codes in full

Reference of the `using-pwsh` skill. Read it when you branch on an error type, `.hresult`, `.errno` or
`.dbus_error_name`, set a timeout, or interpret an exit code of the CLI or a packed runner.

## Error types

A failed call raises a `PwshPyError` subclass, a bad argument `ValueError` (CLI exit 22, 87 on
Windows). `ps.cmdlet` and the module wrappers (`ps.get_ad_user`, ...) are the exception: the
cmdlet's error stream comes back in the result's `.errors` with `.had_errors` set, and nothing is
raised. Catch a subclass before its parent:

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

`exec` drops the output written before a timeout.

## Listings that skip an item

`get_service()`, `get_scheduled_task()`, `get_volume()` and `get_child_item(..., recurse=True)` skip,
with a logged WARNING, an item the caller cannot read; pass `strict=True` (CLI `--strict`) when "not listed" must mean "does not exist" (a raise
then means this caller cannot tell; ask again elevated).
The path given to `get_child_item` is never skipped: when it cannot be listed, the call raises.
A Windows drive with no medium in it is left out of `get_volume()` without a warning.

## Exit codes

CLI and packed-runner exit codes (an error also writes one `ErrorName: message` line, or a `pwshpy:
...` line from a runner, to stderr): 0 ok, 1 any other `PwshPyError` (also Ctrl-C, with `Abort:` on
stderr), 2 usage error (also a malformed `--set`), 13 a native call refused for lack of rights
(`NativeAccessDeniedError`; 5 on Windows, whatever errno or HRESULT the call reported), 22 a refused
value (`ValueError`; 87 on Windows), 64 a relative or empty `-PwshPyUv` / `--pwshpy-uv`, 70 the
runner failed before the script ran (the elevated `.ps1` child, an elevated run that cannot return
to the caller's directory, or a `.ps1` `-PwshPyElevate` on Linux or macOS with no home for root or
no `/bin/sh`: `pwshpy: cannot elevate:`), or `pwshpy --elevate` refused a directory or script on a
`net use` drive (that `pwshpy: cannot elevate:` line too), 77 elevation declined (`pwshpy
--elevate`, `-PwshPyElevate`, `--pwshpy-elevate`; stderr line `pwshpy: elevation declined`), 78 a
configuration `config` cannot load (a refused `--set` value, `.env` line, `LOG_*` variable or
configuration file; for `logdemo` only a `LOG_*` variable) or a permission setting `config-deploy`
refuses (one `Error:` line per problem), 110 `OperationTimeoutError`, 127 a missing or untrusted
`uv` (an install of uv that failed, or found no curl or wget, counts as missing; run elevated, also
an untrusted managed Python, pack cache, uv cache, temporary directory, install folder for uv, git
configuration file, or an old or untrusted git), or no `sudo` for a runner's elevation. `pwshpy
exec`, `pwshpy --elevate <command>` (a no-op when already elevated) and a runner otherwise return
the program's, command's or script's own code, so check the stderr line too.
