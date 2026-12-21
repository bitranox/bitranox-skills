# Still writing a `.ps1`? Eleven traps

Reference of the `using-pwsh` skill. Read it before writing or changing a `.ps1` that ships.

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
require zero errors, with a local `pwsh`, or where none is installed as the first step on the target
itself, before the real run (the target's own parser, often Windows PowerShell 5.1, is the one that
runs the script there). Ship that check as its own small `.ps1` run with `-File <check.ps1>
<script.ps1>` (an inline `-Command` over ssh loses its `$` variables to the quoting layers):
`param($path); $e = $null; $null = [System.Management.Automation.Language.Parser]::ParseFile($path,
[ref]$null, [ref]$e); $e.Count` (the `$t:` row is checked on pwsh 7.6.3 only; 5.1 is not re-run; the
`ConvertTo-Json` and `a,b` rows on 5.1.26100 and pwsh 7.6.3).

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
