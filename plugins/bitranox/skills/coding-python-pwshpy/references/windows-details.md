# Process names, known folders, shortcuts, Windows Update

Reference of the `using-pwsh` skill. Read it before matching processes by name or command line,
resolving a known folder, writing a `.lnk`, or searching Windows Update.

## Process names and command lines

`get_process` names a process as psutil does: on Windows `MemCompression` is `Get-Process`'s
`Memory Compression` and PID 0 `System Idle Process` is `Idle`; match by `pid` where it matters.
A `ProcessInfo` carries no command line, so it cannot tell two `python.exe` apart. On Windows read
it from WMI, `ps.get_cim_instance("Win32_Process", where="Name = 'python.exe'")`, each instance's
`properties["CommandLine"]` (with `ProcessId` and `ParentProcessId` beside it); not `wmic`, which
current Windows 11 no longer ships.

## Known folders and shortcuts

`get_known_folder` takes a `KnownFolder` member or its .NET
`SpecialFolder` name (`Desktop`, `MyDocuments`, `LocalApplicationData`, `ApplicationData`,
`CommonApplicationData`, `Programs`; exact case in the library, any case on the CLI) and returns what
pwsh's `GetFolderPath` returns on that OS (a redirected Windows Desktop included), `None` where pwsh
returns `""`; `Programs` off Windows raises `PlatformUnsupportedError`,
and any other name raises `ValueError`. Never guess
`Path.home() / "Desktop"`. `new_shortcut`'s `target` must be an absolute Windows path or start with
`%NAME%\` (a bare `notepad.exe` is a `ConfigurationError`), and `arguments` is an argv list (a str
is refused, never split), stored joined by `subprocess.list2cmdline`. Values Windows would silently
truncate are refused up front (`ConfigurationError`: target and `.lnk` path 259 characters, joined
arguments 32767, description / working directory / icon 260); an env-prefixed target whose
*expansion* passes 259 is refused by Windows itself (`NativeCallError` 0x80004005, nothing written).
An existing file needs `force=True`; no directory is created.

## Windows Update

`get_windows_update` runs the search in a `spawn` child that re-imports the calling script, so that
script needs an `if __name__ == "__main__":` guard (without it: `NativeCallError`, "worker exited
without a result"); the search returns its whole result on the first iteration, so `.take(n)` does
not shorten it. Select updates by category through `category_details[].category_id` (the
category GUID, lower case, e.g. `0fa1201d-4330-4fa8-8ae9-b877473b6441` for Security Updates),
never through `categories` or `title`, which the Windows Update agent localizes:
`.where(lambda u: any(c.category_id == GUID for c in u.category_details))`.
