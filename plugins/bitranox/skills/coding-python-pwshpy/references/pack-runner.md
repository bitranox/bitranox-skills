# The packed runner: uv, switches, elevated runs

Reference of the `using-pwsh` skill. Read it when a packed `.ps1` / `.sh` runs elevated, runs offline,
must pin or not install `uv`, forwards words you did not write, or stops with exit 70, 77 or 127.

## What it does with uv

Hand someone a Python tool as ONE self-extracting file: it unpacks itself into a per-user cache,
makes sure a current `uv` runs it, runs the script, and returns the script's own exit code, with no
Python and nothing pre-installed. With no `uv` found it installs one; with one found it runs
`uv self update` on it at every start (one stderr line only when the version changed or the update
failed; elevated on Windows it does this differently, see "Elevated runs"), and installs a current
uv when the found one is still older than the minimum the pack recorded; it stops with
exit code 127 naming both versions when that install fails, or at once when `-PwshPyNoInstallUv` was
given. Packed with `--min-uv none` it records no minimum and neither
checks nor updates the uv it finds. Pick the format for the target - a `.ps1` for Windows
PowerShell 5.1 / pwsh 7, or a `.sh` for **any POSIX `/bin/sh`, not only bash** (dash, busybox ash,
macOS `sh`, ...). `unpack` is the inverse, so the recipient can read, edit, and repack it.

## Arguments and switches

The artefact forwards every argument to your script untouched (empty strings, quotes, unicode,
`-v`/`-d`) and takes its own switches - `-PwshPyHelp`, `-PwshPyInfo`, `-PwshPyClean`,
`-PwshPyNoInstallUv` and `-PwshPyElevate` on the `.ps1`, `--pwshpy-help`, `--pwshpy-info`,
`--pwshpy-clean`, `--pwshpy-no-install-uv` and `--pwshpy-elevate` on the `.sh` - plus
`-PwshPyUv PATH` / `--pwshpy-uv PATH` to pin the `uv` it runs (absolute path; relative or empty
exits 64) and `-PwshPyVerbose` / `--pwshpy-verbose` to name each `PATH` directory an elevated run
leaves off uv's `PATH` instead of one line with their number.
`-PwshPyNoInstallUv` / `--pwshpy-no-install-uv` skips both installing and updating uv:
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
PowerShell drops the first bare `--` of a script call. A `--` inside `@words` passes unchanged.

Under Windows PowerShell 5.1 the arguments of one `.ps1` run are limited: the runner passes them in
one environment variable (`v1`, then `|` and base64 of the UTF-8 text for each), and 5.1 refuses a
value over 32766 characters, so the script never starts. That is about 24 KB of UTF-8 text, less
than a command line holds. Pass a long list in a file.

## Elevated runs

Run elevated (administrator, SYSTEM or root) it only runs a `uv` no other account can modify (on
POSIX: root alone), skipping others with a `pwshpy: skipping uv at` line and refusing an untrusted
pin with exit 127, and only a uv-managed Python from its own directory, found with `uv python find
--system`, checked like the `uv` and named to `uv run --python` (the first elevated run downloads
one, so it fails offline or with `UV_PYTHON_DOWNLOADS` `never` / `manual` and none installed). That
directory is below root's own home on Linux and macOS. On Windows it is in the machine folder
`<Program Files>\Common Files\pwshpy`, which only administrators can change and which also holds,
never the profile, an elevated run's unpacked payload, uv cache and temporary files (only
administrators can read those), the uv it installs when it finds none it trusts (`uv\bin`) and an
empty git configuration file. Beyond that, uv's cache directory, every directory above it and every
entry directly in it (uv's buckets, such as `wheels-v5`) must pass the same check, else exit 127
(`refusing uv's cache directory`); every uv call it makes reads no `uv.toml` (`--no-config`).

Elevated on Windows it never runs `uv self update`, which starts a PowerShell that loads the profile
scripts and modules of the account's `Documents` folder. With a packed minimum it reads the version
uv's installer script names (about 20 KB, at every start) and, when that is later than the uv it has,
installs that uv into the machine folder and runs it. A trusted uv elsewhere is left as it is
(`pwshpy: the uv at <path> is uv <old> and is left as it is; running uv <new> at <path>`). When the
check or the installation fails it writes `pwshpy: could not check for or install a newer uv (<why>)`
and runs the uv it has, or stops with exit 127 when that one is older than the minimum. uv's
installer and its download get none of the caller's variables that name a source, a proxy or a
certificate (`UV_*`, `INSTALLER_*`, `HTTPS_PROXY`, ...), so behind a proxy only those variables name,
install uv beforehand. A PowerShell you start elevated yourself needs `-NoProfile`
(`pwsh -NoProfile -File tool.ps1`): without it, its profile scripts have run before the runner starts;
`-PwshPyElevate` passes it.

An elevated run on Windows must not wait for a key: its output appears in the caller's window, but
its input is a second, minimized window, so `Press Enter` waits where nobody looks. Pause only when
stdin and stdout are both the console.

Exit code 77 means the prompt was refused. A prompt that ends in another way (the consent window
was killed) ends the runner with the Windows error and exit code 1, so a caller treats every
non-zero code as "the elevated run did not succeed", not only 77.

On Windows an elevated process does not see a `net use` drive unless `EnableLinkedConnections` is
set, and the runner does not switch to the share: from a directory on one the `-PwshPyElevate` child
stops with exit 70 naming the drive's UNC path, and a runner on one (`.\tool.ps1` run there too)
cannot start at all, with the child's own exit code rather than 70 and the parent naming its UNC
path. Change to a local path, or to the UNC path if you mean it: from a UNC directory an elevated
`cmd.exe` works in `C:\Windows` instead, and a bare program name can run an executable on the share
as administrator.

On Linux and macOS the
`.ps1` `-PwshPyElevate` relaunches root pwsh through a fixed `/bin/sh` stub with root's own home
from the passwd database, so root pwsh writes nothing into the caller's home (no
`~/.cache/powershell` entry) and keeps the caller's module directory out of its module path, while
the script still sees the home variables sudo passed (root's `HOME` under a default sudo, the
caller's where sudoers keeps `HOME`). The runner's own silent no-password check runs that same
`/bin/sh` command, so a NOPASSWD rule naming only `pwsh` does not spare the one `sudo -v`
password prompt (with no terminal to ask on: exit 77), and with no home for root in the passwd
database or no `/bin/sh` the run stops with exit 70.
