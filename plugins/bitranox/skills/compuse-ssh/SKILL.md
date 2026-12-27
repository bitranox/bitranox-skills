---
name: compuse-ssh
description: Use when running commands over SSH or driving a remote host - checking or killing remote processes, quoting an inline remote command, backgrounding a remote command, running remote Windows PowerShell, an SSH login asking for a password, a changed or unknown host key ("host key verification failed", "remote host identification has changed"), setting up SSH key-based auth, a remote command failing with exit code 255, or a slow, stalled, or failed remote download or transfer.
---

# computer-use-ssh

## Quick reference

| Situation | Rule |
|---|---|
| Check/kill a remote process by name | `ssh host '... pgrep/pkill -f X ...'` makes the remote shell's OWN argv contain `X`, so it self-matches (false positive; `pkill` kills your ssh shell mid-command). Prefer signals that can't match an argv: `systemctl is-active <unit>`, a cgroup dir, a listening port (`ss -ltnH \| grep :PORT`), pidfile + `kill -0`. |
| Must use pgrep/pkill remotely | Bracket the first char (`[x]pattern`) AND keep that keyword out of any `echo` label in the same command (the label re-introduces the literal). To be sure, exclude the current shell: `... \| grep -vw "$$"`. |
| Listing what RUNS on a remote host | Print program names only, `ps -eo pid,user,comm`. A full command line (`ps aux`, `ps -ef`, `/proc/<pid>/cmdline`, the process lines of `systemctl status`) can carry a token or password, which then sits in your transcript and has to be rotated. To tell two processes apart, ask for the one argument you need. Put this into a subagent's brief too. |
| Quoting an inline remote command | Nested quotes and `awk '{print $1}'` / `cut -d" "` inside `ssh '...'` get eaten by the outer shell (the `$1` or the `"` is consumed). Prefer a detached on-host script (scp it, then run it) over a long inline one-liner. |
| Code that builds the remote command from a Python argv list | Join it with `shlex.join(argv)`, never `" ".join(argv)` and never by passing the list items as separate ssh arguments: ssh concatenates its trailing words with single spaces and the REMOTE shell splits that string again, so an argument with a space becomes two words and a backslash is eaten. Measured through `sh -c`, the step the remote shell performs: `["printf", "%s,", "a b", "c\\d"]` joined with spaces printed `a,b,cd,`; joined with `shlex.join` it printed `a b,c\d,`. This covers a POSIX remote shell only; a Windows host's `cmd.exe` does not parse POSIX quoting (ship a `.ps1`, see below). |
| Code that builds ssh PATH options (`-o UserKnownHostsFile=`, `-i`) or a `ProxyCommand` string | Refuse `%`, double quotes and (for a known-hosts path) whitespace in those paths when the configuration is LOADED, rather than escaping them per layer. ssh expands `%`-tokens in these paths itself (`ssh -G -o UserKnownHostsFile=/kh%h host.example` prints `/khhost.example`), and a `ProxyCommand` is expanded twice: the outer ssh turns `%%` into `%`, then the inner ssh expands the token again, so `%%h` inside a `ProxyCommand` still arrives as the host name (measured, OpenSSH 10.2p1). `UserKnownHostsFile` takes "one or more files ... separated by whitespace" (ssh_config(5)), so a path with a space is read as two files. Verify a built command with `ssh -G ...` and, for a `ProxyCommand`, with one whose body is `ssh -G ... >&2; exit 1`, which prints the inner ssh's view without connecting anywhere. Windows OpenSSH has been observed to keep POSIX single quotes in a `ProxyCommand` literally; use double quotes there, which is one more reason to keep quote characters out of the paths themselves. |
| Backgrounding a remote command | `ssh host '... &'` drops the session (exit 255), or hangs until the process exits, when the backgrounded process holds the tty/pipe. Use `setsid CMD </dev/null >/dev/null 2>&1 &` or a detached on-host script. The redirections must bind to WHAT `&` backgrounds: in `cd DIR && nohup CMD >log 2>&1 </dev/null &` the `&` backgrounds the whole `cd && nohup` list as a subshell that keeps ssh's stdout open, so ssh hangs until CMD exits although CMD itself is fully redirected (measured with bash as the remote shell; dash returned at once). Group it, `cd DIR && { setsid CMD >log 2>&1 </dev/null & }; echo started`, or redirect the subshell, `(cd DIR && exec CMD) >log 2>&1 </dev/null & echo started`. |
| `ssh` (directly or inside any wrapper) in a `while read ... done < list` loop | ssh reads the loop's stdin and swallows the remaining lines, so a 10-item list runs one item and exits 0, reading as a clean pass. Give the inner command `< /dev/null` or `ssh -n`, and make the runner print each item's start line so a one-item run is visible. |
| Long remote reload/restart over SSH | A long step (`services_*_configure()`, `nginx -t && reload`, `apt upgrade`) can outlive the SSH session (a network drop, a ServerAlive or caller timeout); the remote command keeps running ORPHANED and SUCCEEDS. Never infer failure from a dropped SSH connection - re-query the real state afterward (`systemctl is-active`, the listening port, DNS, an HTTP probe). |
| A remote command that REBOOTS the host as its last step (an installer, a prep tool) | The reboot drops the session, so the command's exit code and its output read exactly like a failure even when every step succeeded, and the result you needed is lost. Split it: run the tool in its no-reboot mode and read its result while the session is up (with no such mode, have it write its result to a file on the host and read that once the host is back), then send `systemctl reboot` as a SEPARATE call whose dropped connection is expected (exit 255 there is not a failure). Read `/proc/sys/kernel/random/boot_id` before, and after the host answers again require a DIFFERENT value: a host that answers with the same boot_id never rebooted. |
| Scripted ssh (subprocess, timer, sweep) | `-o ConnectTimeout=N` bounds only the TCP connect and the initial handshake and key exchange (ssh_config(5)). Authentication and the remote command are unbounded, ServerAlive is off (Debian: 300 s with BatchMode), and `subprocess.run` without `timeout=` waits with ssh, so one flaky peer hangs the whole job. Give every call a TOTAL bound: `subprocess.run(..., timeout=T)`, catching `TimeoutExpired` and recording it as a failed read (e.g. rc 124), not a crash. Add `-o ServerAliveInterval=5 -o ServerAliveCountMax=2` so ssh drops a stalled session itself. A multi-target sweep also needs a whole-run deadline below the scheduler's own timeout, or the unit is killed (systemd: exit 143), raises a false failure alert, and every target after the hung one goes unread. When code tells a HUNG call (killed by that outer bound, rc 124) apart from an UNREACHABLE host, set `-o ConnectTimeout` BELOW the outer bound: without it an unreachable host also ends at the outer bound and is filed as hung (measured against an unroutable address under `timeout 4`: no ConnectTimeout gave rc 124; `-o ConnectTimeout=2` gave ssh's own rc 255 with `Connection timed out`). |
| Slow/large remote download (GB image, model, tarball) | Detach it so a dropped session can't kill it mid-transfer: `scp` a script that does the download, launch it `setsid bash script >LOG 2>&1 </dev/null &`, then poll LOG + the file SIZE from separate short ssh calls (a file pushed TO a Windows host: see the next row). CONFIRM it moves: measure the byte delta over ~10s - a plausible rate (MB/s for a GB payload), NOT 0. Resume across retries with `curl -C -`. Do NOT put a `pkill -f <name>` in the SAME command that launches `<name>`: the launcher's own argv contains `<name>`, so pkill kills the launcher before `setsid` runs. |
| Pushing a large file TO a Windows OpenSSH host | The receiver's size reads 0 bytes (or the old size, when overwriting) until the write handle closes (observed with Windows OpenSSH), so a receiver-side `dir`/size poll makes a healthy transfer look stalled. Measure the SENDER: read `rchar` in `/proc/<pid>/io` twice ~30 s apart (a plausible MB/s, NOT 0) (`pgrep -x scp` matches the process NAME, never argv; `ls -l /proc/<pid>/fd` confirms which file it is on). A matching size is not integrity either: a killed transfer can leave a structurally invalid file at exactly the old size. Gate on a hash taken on both ends (`sha256sum` here, `Get-FileHash -Algorithm SHA256` there) or on a tool that parses the format (`Get-WindowsImage -ImagePath` for a .wim). |
| Streaming INTO a remote file (`src \| ssh host 'cat > f.part && mv f.part f'`) | When `src` fails, the remote `cat` sees an ordinary end of input and exits 0, so the `mv` publishes a truncated file under the final name; `pipefail` reports it only afterwards (measured). Rename in a second call, after BOTH ends exited 0: `set -o pipefail; src \| ssh host 'cat > f.part' && ssh host 'mv f.part f'`. |
| ANY remote command fails - ROOT-CAUSE it, never wave it off | Exit 255 = usually ssh ITSELF failed (connect, auth, host key, dropped session) - the remote command may never have run; any OTHER code IS the remote command's own exit. The remote command can exit 255 too (its own inner ssh or rsync failing), so read stderr for which host it names before deciding. Get evidence before acting: read stderr, rerun a no-op probe with `ssh -v host 'echo ok'` (shows the DNS/connect/auth/host-key stage), then read the REMOTE state and logs (`systemctl status`, `journalctl -u <unit>`, the app's own log). "Flaky network" is a hypothesis to TEST with that probe, never a diagnosis to assume - a blind retry of a mutating command (restart, install, migration step) double-fires it. |
| Code that RETRIES an ssh call on exit 255 | Never decide on 255 plus words in stderr: a remote tool can exit 255 and print `Connection refused` itself, and an ssh started ON the remote host prints the very line yours would (both measured), so the retry runs a non-idempotent command twice and buries the first error. Give your ssh a fresh log per attempt, `ssh -E LOG`, which holds only its own messages, and retry only when LOG has a line from before the command could start: `ssh: connect to host`, `ssh: Could not resolve hostname`, `kex_exchange_identification:` or `during banner exchange`. 255 without one means the command may have run (a session cut mid-command left LOG empty): re-query the real state instead. Report the first attempt's error beside the last. |
| Waiting for a remote condition (`until ! ssh host cmd \| grep -q X`) | The loop reads ssh's OWN failure (a timeout, a refused connect, an auth failure: exit 255) as "X absent" and exits as if the condition held, because the pipe hands `grep` empty input either way. Capture the read and its exit code separately, `out=$(ssh host cmd); rc=$?`, and sort by `rc` BEFORE judging X: 255 (or a timeout's 124) is UNKNOWN, so keep waiting, count it, and give up at the deadline as unknown, never as done; any other code is the remote command's own answer, so judge X from it and from `$out`. For `pgrep`, which answers by exit code, 0 is still running and 1 is gone; for a command that prints its answer, rc 0 plus `grep` on `$out`. |
| A filter in a remote capture (`ssh host 'tool \| grep -v NOISE'`) prints nothing while the tool runs | A filter whose stdout is a pipe (to ssh, a file, a background task) block-buffers about 4 KiB, so its lines appear only when the tool exits. Give every filter in a live pipeline line buffering (`grep --line-buffered`, `sed -u`, gawk with `fflush()`; mawk and `stdbuf -oL` can still hold lines, see the live-watch row of `bitranox:compuse-bash`), or filter locally after ssh. Tell: the output file stays at 0 bytes while the remote process lives, and killing it flushes everything at once with old timestamps. Measured: a bpftrace capture showed none of its 9 events live over 7 minutes. |
| A remote tool reports failure as a JSON envelope on stdout | Read stdout's envelope FIRST and report its error field. A wrapper that surfaces only stderr (or its first line) shows ssh's own warnings, a stale host key or `Permanently added '<host>' to the list of known hosts`, as the cause while the real error sits unread in stdout. Quote stderr only when stdout carried no envelope, and skip its `Warning:` lines when you do. |
| A remote download "stalls"/"fails" - ROOT-CAUSE it, do not assume "slow network" | 0 bytes + `curl: (22) ... 404` is a WRONG URL/asset name, not flakiness - retrying or detaching a wrong URL wastes hours. Read the actual curl exit code + HTTP status FIRST; if unsure of the asset, fetch the tool's own installer/source to get the exact name (e.g. ollama published `ollama-linux-amd64.tar.zst`, not `.tgz`, at v0.33.1 on 2026-08-28 - asset names change, so read the release page rather than trusting this one). Only call it "slow" once you have SEEN a plausible partial transfer. |
| Remote Windows PowerShell | NEVER inline `ssh host 'powershell -Command "...\|..."'` - the pipe and quotes pass through bash -> ssh -> `cmd.exe` and cmd eats them, returning mangled-but-plausible output. ALWAYS write a `.ps1` and run it with `-File`. A probe that must stay inline: keep it strictly pipe-free and check ONCE that it returns a real, non-empty value before building a wait-loop on it - a `\|` inside a format string makes every call return nothing, and with stderr discarded a poller logs those blanks as measurements. A LONG job: a local `timeout` or a dropped session does NOT stop the Windows-side process tree, so have the `.ps1` append progress and a final `RC=<n>` line to a log on the host, read that log in a later call, and judge the job by that line, never by the ssh exit code. |
| Comparing a Windows host's answer (`[ "$(ssh host hostname)" = NAME ]`) | Windows ends the line with CRLF, and `$(...)` drops the `\n` but keeps the `\r`, so the right answer never equals NAME although both look the same in a log. Strip it first: `h=${h%$'\r'}`, or `.strip()` in Python. `printf '%q\n' "$h"` makes it visible. |
| A Windows op over SSH fails: Credential Manager 1312, DPAPI, a missing drive map | Pubkey SSH is a NETWORK logon (type 3): no interactive desktop, no DPAPI master key, no per-user drive maps, so these fail as if permission were denied. Run the work in the user's interactive session instead: put it in a `.ps1`/`.cmd` that writes its own output file (a `>` inside `/tr` is passed as an argument, not a redirect: the task runs with no shell), register it with `schtasks /create ... /ru <user> /it /f`, start it with `schtasks /run /tn <name>`, then read the file back over SSH. `/it` runs it only while that user is logged on interactively (an autologin console), so confirm that first, or nothing runs and the missing file reads as a failed command. Use `/ru SYSTEM` only for work that needs no user profile. Prefer this over driving the GUI by VNC OCR. |
| A Windows/SMB op fails the same way every time (error 67, 1312, RPC 1702) | A repeatable low-level error is not proof the operation is impossible, and "it works from my other machines" means keep digging. Rule out YOUR command construction first: build a UNC path from string parts inside the `.ps1` (`'\\' + $server + '\' + $share`), because a literal `\\` passed through bash -> base64 -> PowerShell -> `cmd.exe` collapses to `\`; run a scp'd `.ps1` FILE, not a nested-quoted inline command; call the operation through a native cmdlet or .NET API that raises a specific error message, not a bare code; and validate the credentials on their own before suspecting the share. Then check that VM's own config (1312 over SSH is usually the network-logon limit in the row above). Report it impossible only after that, naming what you ruled out. |
| Running the Windows ssh CLIENT (`ssh.exe`) on a Windows host from inside an ssh session | Observed with OpenSSH for Windows 9.5p2 and 10.0p2: `ssh.exe` started inside a non-interactive sshd session never exits, whatever its stdin (`-n`, `-T`, a redirect, a pipe), so a client probe run that way hangs until killed and reads as a network or auth fault. Run client probes in the console session instead: a `.cmd` that writes its own stdout, stderr and a done-marker file, registered with `schtasks /create ... /it` and started with `schtasks /run` (the "Credential Manager 1312" row above has the details and the logged-on-user precondition), then read the files back. Side effect to undo: `ssh-add` run from the sshd session loads the key into that user's ssh-agent SERVICE, which the console-session run then uses; remove it afterwards with `ssh-add -d <key>`. |
| A packaged (MSIX/AppX) app run over SSH while the same user also has a desktop session (winget fails `0x80070005`, access denied, localised) | Windows keeps ONE AppX container per user, so a `winget.exe`, or its COM server `WindowsPackageManagerServer.exe` (UniGetUI and `Microsoft.WinGet.Client` start it too), alive in that user's OTHER logon session blocks the SSH one, and the other way round; AppModel-Runtime/Admin logs events 208 and 212 ("cannot add process to Desktop AppX container"). `Microsoft.WinGet.Client` starts the same COM server, so it is no way round. Run winget over SSH as a SEPARATE admin account that never logs on to the desktop, and register for it once, in Windows PowerShell 5.1, `Add-AppxPackage -RegisterByFamilyName -MainPackage` for `Microsoft.DesktopAppInstaller_8wekyb3d8bbwe` and `Microsoft.Winget.Source_8wekyb3d8bbwe`: a network logon never registers the source package, so `search` fails `0x8a15000f` while `list` works. Measured on Windows 11 26H2: with the separate account both directions ran with 0 AppModel events. |
| Host wants a password | NEVER ask for, type, or accept an SSH password - it leaks into the transcript, shell history, and logs. Use key auth - and `-i <keypath>` ALONE is not enough: on key rejection ssh falls back and PROMPTS, hanging an unattended run. Always `ssh -i <keypath> -o BatchMode=yes -o PreferredAuthentications=publickey` so it fails fast instead. If there is no key, STOP and propose the user set one up (see below); when the user insists on one password login to install the key, use the askpass key install below, where the password goes from the user's own dialog to ssh and never through you. |
| A `-J` jump, above all in a check that a login is REFUSED | `-J` starts a second ssh for the jump host, and your command line's `-i` and `-o BatchMode=yes` do not reach it. With `DISPLAY` set it asks for a password in a graphical dialog, so a password typed there lets a login through that the key alone would not get (measured: BatchMode on the command line, asked 3 times, the `-i` key never used). What does reach the jump ssh is a config file (`~/.ssh/config`, or the one given with `-F`): put `BatchMode yes` and the `IdentityFile` there. In a refusal check also set `SSH_ASKPASS_REQUIRE=never` and `< /dev/null`, and read `ssh -v`, which covers both legs. A refusal by the TARGET counts only when the jump host has its own `Authenticated to ... using "publickey"` line; without one, the `Permission denied` came from the jump host. |
| Remote interactive `sudo`, or `ssh -t` | `-t` allocates a pty only when the CLIENT's own stdin is a terminal. From a pipe, an editor's run-shell or an unattended job runner ssh runs the command WITHOUT one, so remote interactive `sudo` has no tty to prompt on and fails as repeated `Permission denied` - which reads as a wrong password. ssh's OWN password prompt is unaffected there (it reads `/dev/tty`, which a redirected stdin does not take away), so "the login works but `sudo` does not" is how you IDENTIFY this - it is a diagnostic, never a licence to feed a password in; the no-password rule below still binds. Reach the step a way that needs no tty: `sudo -n`, a NOPASSWD rule, or a key for the account you need. |
| Connecting on your OWN/trusted subnet | Hosts get reimaged, so keys change. Keep a separate FILE and record new hosts: `StrictHostKeyChecking accept-new` with `UserKnownHostsFile ~/.ssh/known_hosts_fleet`, scoped in `~/.ssh/config` to the subnet ranges ONLY; a CHANGED key is refused: `ssh-keygen -R <host> -f ~/.ssh/known_hosts_fleet`, retry once. NOT `/dev/null` - that re-prints `Warning: Permanently added ...` on every call and corrupts merged-output reads (next rows). Untrusted hosts: `accept-new` and verify a changed key out of band. |
| A no-op probe to test REACHABILITY | Use `ssh host 'echo ok'` or `ssh host 'exit 0'`, NEVER `ssh host true`. The default Windows ssh shell is `cmd.exe`, which has NO `true` builtin - it exits non-zero, so every HEALTHY Windows host reports unreachable. Pick a verb valid on BOTH shells and judge by the ssh EXIT CODE, not by matching output text. |
| TCP 22 accepts (it may even send the banner) but ssh fails `Connection timed out during banner exchange` | An answering port proves the host's network stack runs, not that sshd's userland is scheduled: the host is asleep, wedged or livelocked, not the network. A Windows laptop or tablet with Modern Standby (`powercfg /a` lists S0 low power idle) enters standby on its idle timeout even while an SSH session is active; the System log's Kernel-Power 506/507 (enter/exit, reason Idle Timeout) line up with each outage. Fix it with `powercfg /change standby-timeout-ac 0` (screen-off can stay). Measured: two outages matched 506/507 to the minute after package-manager load had been blamed. |
| Reading a remote FILE into a variable | Keep stdout and stderr SEPARATE (`capture_output` / `2>/dev/null`). A helper that MERGES them splices the ssh client's own `Warning: Permanently added '<host>' to the list of known hosts.` into the file CONTENT - and only on the FIRST connect, so the corruption is intermittent and reads as bad data: `json.loads` fails `Expecting value: line 1 column 1` for a file that is really ABSENT, a byte-for-byte compare fails for a file that is fine. A helper you cannot un-merge: wrap the read in sentinels and keep only what lies between them, `echo __BEGIN__; cat <f> 2>/dev/null; echo __END__` (cmd.exe: `echo __BEGIN__& type <f> 2>NUL & echo __END__`). Read the merged bytes (`od -c`) before blaming the file. |
| Key auth refused on a FRESH Alpine account | `adduser -D <user>` leaves the shadow password field `!`, which sshd treats as a LOCKED account and rejects pubkey auth despite a valid `authorized_keys`; the guest's `/var/log/messages` says `User <u> not allowed because account is locked`. Unlock with `sed -i -E 's#^(<u>:)[^:]*:#\1*:#' /etc/shadow`. An interrupted adduser/addgroup leaves busybox edit-locks that fail the next one with `can't create '/etc/group+': File exists`: `rm -f /etc/group+ /etc/passwd+ /etc/shadow+` first. Alpine ships no sudo: `apk add sudo` plus `/etc/sudoers.d/<u>` with `<u> ALL=(ALL) NOPASSWD: ALL`, mode 440. Verify the real gate, `ssh <u>@<host> 'sudo id'` printing uid=0, and never mask the setup with `2>/dev/null \|\| true`. The symptom points at keys; the cause is the account state. |
| Picking a SHARED key path that exists on several boxes | Select by READABILITY, not existence: `os.access(p, os.R_OK)` / `test -r`. A shared credentials path can be mounted but root-only on THIS box, so an existence test returns a key you cannot load - ssh then fails `Load key: Permission denied` -> `Permission denied (publickey)` with EMPTY stdout, and the cause surfaces far downstream as "the command returned nothing". |
| A deployed `/etc/ssh/ssh_config.d/` block has no effect for one user | For each option ssh keeps the FIRST value it finds: command line, then `~/.ssh/config`, then the system files. A `Host` block of the same name in the user's own file therefore wins for every option it sets (only `IdentityFile` adds up: the user's key is tried first). Check as that user with `ssh -G <alias>`. Give a deployed alias a name nobody uses, since a system block also changes that alias for every user of the host. |
| `scp` to a DIFFERENT remote user | scp carries the user INSIDE the path (`root@host:/p`), not as a flag, so a `--user`-style option never reaches it. Parse the user from the path when resolving which key to use, or a `root@` destination silently resolves the wrong user's key and every copy fails `Permission denied (publickey)`. |
| `scp` FROM a Windows OpenSSH host | Write the remote SOURCE path with forward slashes: `scp user@host:C:/Users/name/result.json ./`. A backslash path, accepted as an upload destination, fails as a download source with `scp: C:\\Users\\name\\result.json: No such file or directory` although the file exists, so it reads as a missing file, not as path syntax (observed against Windows OpenSSH). In a run-fetch-tidy script, gate the tidy on the fetch: test the local copy (`test -s ./result.json`) before any step deletes remote files. The fetch fails AFTER the remote job succeeded, so an ungated tidy deletes the only copy of the output and anything the job downloaded; the whole run must be repeated. |

## Why inline remote commands break

A command in `ssh host '...'` is parsed by the LOCAL shell, then the REMOTE shell, then (for Windows) `cmd.exe`, then PowerShell. Each layer strips a level of quoting and can self-match patterns. Code that starts ssh with an argv list skips the local shell but not the remote one, which is why the remote command needs `shlex.join` (table above). A file moved with `scp` and run by path crosses none of those layers, which is why a detached on-host script beats a clever one-liner for anything non-trivial.

An SSH session is a flaky external resource: it can drop, hang, or time out mid-command. Never infer failure from a dropped connection - retry under a timeout and re-query the real state. For the self-healing patterns (retry+backoff, timeouts, graceful degradation), see `bitranox:coding-resilience`.

**The remote tools are not the ones you have locally.** On a BSD host - FreeBSD, pfSense, or a macOS CI runner - `grep` and `sed` are the BSD builds, and GNU backslash escapes are NOT special there: `\s` and `\+`, and `\t` in `sed`, match literal characters (`\t` and `\d` in `grep` do so under GNU too, without `-P`), and a pattern that ENDS in a backslash aborts with `grep: trailing backslash (\)`. That compounds with the quoting layers above, because local-bash -> ssh -> remote-`sh` can mangle a backslash before grep ever sees it, so a pattern verified locally arrives malformed. Use POSIX classes and literal characters instead (`[[:space:]]`, `[[:alnum:]]`, an actual tab), or - better for anything structured - `scp` the file back and parse it in Python, where you get real regex and real error messages.

## Authentication and host keys

- **Never ask for, type, or accept an SSH password.** A password in a command or prompt leaks into
  the session transcript, shell history, and logs. Use key-based auth only - and never read or
  `cat` the private key either; you reference it, you do not look at it.
- **Log in with a key path, never a secret.** The user creates an SSH key, stores the private key
  with owner-only permissions (`chmod 600`) in a safe location OUTSIDE any repo, and passes you only
  the PATH. Connect with `ssh -i /safe/path/id_key user@host` - you use the key by path and never
  see its contents or any passphrase. (More secure variant: a passphrase-protected key loaded into
  `ssh-agent`; you use the agent, the passphrase never reaches you.)
- **If a host still needs a password, STOP and propose the setup** - do not work around the prompt
  (the one exception is the next bullet). Ask the user to: generate a key, add its public half to
  the host's `~/.ssh/authorized_keys`, store the private key safely, and hand you the path. Then
  log in by path.
- **The one exception: the user insists on ONE password login to install the key.** Only then, and
  only to install a key, run it so the password reaches ssh without reaching you: the user types it
  into a dialog on their own desktop:

  ```bash
  SSH_ASKPASS=/usr/bin/ssh-askpass SSH_ASKPASS_REQUIRE=force DISPLAY=<the user's display> \
    ssh -o PubkeyAuthentication=no -o NumberOfPasswordPrompts=1 user@host '<key-install command>'
  ```

  With `force`, ssh hands its password prompt to the askpass program and reads the password from
  it, never from argv, a file or your transcript (measured: called once with the prompt
  `user@host's password:` and no tty). It needs a client whose `man ssh` lists
  `SSH_ASKPASS_REQUIRE`, an askpass program at that path, and a graphical display the user sits at
  (`echo $DISPLAY`); missing any, fall back to the bullet above. Record the host key BEFORE this
  call (see "Connecting on your OWN/trusted subnet" in the table): with the key unknown, ssh sends
  its yes/no host-key question to the same dialog, where the user expects a password, and asks
  again until it gets `yes`, `no` or the fingerprint (measured). Send the whole key install in that
  SAME call, so one prompt is enough, then log in by key for everything else. On a Windows host make
  the install `powershell -NoProfile -EncodedCommand <UTF-16LE base64>` (no quoting layers; cmd's
  8191-character line holds about 3,000 characters of script once encoded), and for a member of
  Administrators write the key to the file named under "Key-only login needs two settings" below.
- **Testing a client's password-prompt handling** (an askpass route, a `BatchMode` guard) needs a
  host that actually prompts; a key-only host never calls the askpass program. Start a throwaway
  unprivileged sshd on a loopback port instead: `references/throwaway-sshd-password-prompt.md`.
- **Installing a key for root when only the sudo user can log in.** Ubuntu's default
  `PermitRootLogin prohibit-password` accepts a root KEY but refuses a root PASSWORD, so a fresh host
  gives you the sudo account only - and writing root's `authorized_keys` through `sudo` needs the tty
  a non-terminal client cannot get (see the table). Append the public half to the SUDO USER's OWN
  `~/.ssh/authorized_keys` instead (no `sudo`, no `-t`), or paste it at the console; then work from
  that account with `sudo -n`, or install root's key from a session that does have a tty.
- **Installing a key on a Proxmox VE node.** There `/root/.ssh/authorized_keys` is a symlink to
  `/etc/pve/priv/authorized_keys` on pmxcfs, a FUSE filesystem where append is not guaranteed, so do
  not rely on `ssh-copy-id` or `>>`: read the file, add the line, and write it back WHOLE, to
  `/etc/pve/priv/authorized_keys` itself. Use a temp file beside it and a rename; a rename onto the
  `/root/.ssh` path replaces the SYMLINK with a node-local file, and the node drops out of the
  cluster's shared keys. Refuse when `test -e /root/.ssh/authorized_keys` fails on the existing
  link: pmxcfs is not mounted, and a key written under `/etc/pve` then lands on the local disk,
  hidden once it mounts. Match an existing entry on the base64 key blob, not the whole line, or a
  different comment field adds a duplicate. Back up OUTSIDE `/etc/pve` (a copy inside it replicates
  cluster-wide); on a clustered node the write needs quorum (`pvecm status`). sshd also reads
  `~/.ssh/authorized_keys2`, so while one exists a successful login proves nothing about the
  canonical file: rename it aside, log in again, and only then delete it.
- **Host keys on the user's OWN/trusted subnet: accept new keys and self-heal changed ones, in a
  SEPARATE known_hosts file - not `/dev/null`.** Hosts there get reimaged, so a key legitimately
  changes and the "HOST IDENTIFICATION HAS CHANGED" error is expected there. Keep the FILE and let
  ssh record each new host:
  ```
  Host 192.0.2.* 198.51.100.*
      StrictHostKeyChecking accept-new
      UserKnownHostsFile ~/.ssh/known_hosts_fleet
  ```
  SCOPE it to those ranges in `~/.ssh/config`, never globally. A separate file keeps the churn out
  of the real `~/.ssh/known_hosts` while still recording each key ONCE.

  **`UserKnownHostsFile=/dev/null` is what produces the `Warning: Permanently added ...` line on
  EVERY call.** ssh is not being chatty; it is recording the key permanently, into the bit bucket,
  so every connect is a first connect. That is the same line that splices into file content through
  a stdout/stderr-merging helper (see the table above) - so `/dev/null` CAUSES that corruption, and
  a persistent file ends it after the first connect instead of forcing you to discard stderr.

  **Is a host's key recorded? Ask `ssh-keygen -F`, never `grep`.** Debian and Ubuntu ship
  `HashKnownHosts yes` in `/etc/ssh/ssh_config` (the OpenSSH default is `no`), so ssh writes each
  new entry as `|1|<salt>|<hash> <keytype> <key>`: neither the name nor the address is in the file,
  and a `grep` for either returns 0 for a host that IS recorded. Run
  `ssh-keygen -F <name> -f <file>` and `ssh-keygen -F <address> -f <file>`: a printed
  `# Host ... found` line means recorded (exit 0), no output means not in that file (exit 1; a
  missing file exits 255). Check both, and count a find under either as recorded: ssh records the
  name it was given and, with `CheckHostIP` at its default `no`, not the address beside it; a
  non-22 port is looked up as `'[host]:port'`. Check the right FILE too: a `Host` pattern matches
  the name typed, not the address it resolves to, so `ssh host.example` skips a
  `Host 192.0.2.*` block and records into the default file;
  `ssh -G <name> | grep -i '^userknownhostsfile'` lists the files that apply; check each. Lines
  starting `|1|` are hashed. Existing plaintext lines are not converted, so a file can mix both,
  and `grep` then finds only the old plaintext entries.

  Why `accept-new` and not `no`: accept-new records a NEW host but REFUSES a changed or revoked
  key before anything runs (OpenSSH 10.2: the REMOTE HOST IDENTIFICATION HAS CHANGED banner,
  `Host key verification failed.`, exit 255, command not run), whereas `no` logs in and RUNS the
  command under the warning and never replaces the stale entry. Self-heal rather than reverting
  to `/dev/null`: drop the stale entry with
  `ssh-keygen -R <name ssh printed> -f ~/.ssh/known_hosts_fleet` and retry ONCE - safe, because
  the refused command never ran. Key that on ssh's OWN messages (`ssh -E <logfile>` sends them to
  a file of yours), never on stderr: a remote command that itself runs ssh or rsync relays its
  inner ssh's banner, offending line, refusal and exit 255 through the remote stderr, and on a
  fleet with the same tooling it can name the same known-hosts path.
  `fleet_ssh.py --trust-changing-host-keys` (`bitranox:compuse-toolbox`) does exactly this.

  **A command-line `-o StrictHostKeyChecking=no` has NO scope** - it disables the check for
  whatever host that invocation is pointed at, so a script carrying the flag weakens every host
  it is ever aimed at, not just the trusted subnet. Prefer the `~/.ssh/config` block above and
  let the script call plain `ssh`; if the flags must be inline, have the script refuse a target
  outside the intended ranges before it connects.

  The self-heal is a conscious trade-off (you own the network): it replaces a changed key without
  checking it. NEVER apply it to internet/untrusted hosts - there keep `accept-new` (new ok, changed
  rejected) and verify the fingerprint before replacing a key.

  **Verify a changed key out of band before you replace it, wherever no trusted-subnet block
  covers the host.** A changed key is exactly the warning a man-in-the-middle produces, and
  `ssh-keygen -R` plus a reconnect accepts whatever answers on the address. On a VM you can reach
  through its hypervisor (typically a guest destroyed and recreated on a reused address), read the
  key the guest really holds instead. On Proxmox VE, with the QEMU guest agent installed and
  running in the guest and enabled in the VM's options, run on the node:
  `qm guest exec <vmid> -- ssh-keygen -lf /etc/ssh/ssh_host_<type>_key.pub`, where `<type>` is the
  key type ssh named in its warning (`ed25519`, `ecdsa`, `rsa`); reading another type's file
  compares the wrong key. No agent: read the same file at the VM console. If its SHA256
  fingerprint equals the one ssh printed, run the `ssh-keygen -f <file> -R <name>` line ssh printed
  in its warning (for a non-22 port the entry is `[host]:port`, so a bare `-R <host>` removes
  nothing) and reconnect; if it differs, stop, because
  something other than that guest answers on the address. When you destroy such a VM, remove its
  entry too, so its stale key does not outlive it: `ssh-keygen -f <file> -R '[host]:port'`, or the
  bare host when it listens on port 22.

### Setting it up (ask the user's OS, then walk them through it)

When a host needs auth, first ask which operating system the user is on, then guide them. Afterwards
they hand you only the private-key PATH and you log in with `ssh -i <keypath> user@host`.

**Linux / macOS:**
1. Generate a key: `ssh-keygen -t ed25519 -f ~/.ssh/id_ed25519` (a passphrase + `ssh-agent` is the
   safer choice; a no-passphrase key works but is a credential at rest, so store it well).
2. Install the public half on the host: `ssh-copy-id -i ~/.ssh/id_ed25519.pub user@host` (or append
   `id_ed25519.pub` to the host's `~/.ssh/authorized_keys` by hand). On a Proxmox VE node use the
   write-it-whole procedure above instead - its root `authorized_keys` is on pmxcfs.
3. Private key stays at `~/.ssh/id_ed25519` (`chmod 600`); the user gives you that path.

**Windows:**
1. Ensure the OpenSSH client exists (Windows 10/11 usually ship it; check with `ssh -V`). If missing,
   install it - winget: `winget install Microsoft.OpenSSH.Beta`; or the built-in optional feature in
   an elevated PowerShell: `Add-WindowsCapability -Online -Name OpenSSH.Client~~~~0.0.1.0`.
2. Generate a key: `ssh-keygen -t ed25519 -f $env:USERPROFILE\.ssh\id_ed25519`.
3. There is no `ssh-copy-id` on Windows - install the public key on the host by hand, e.g.
   `type $env:USERPROFILE\.ssh\id_ed25519.pub | ssh user@host "cat >> ~/.ssh/authorized_keys"`
   (not on a Proxmox VE node: there use the write-it-whole procedure above).
4. Private key is at `C:\Users\<you>\.ssh\id_ed25519`; the user gives you that path.

### Setting up the SSH *server* on the host (per OS, if it has none)

If the host has no SSH server yet, walk the user through enabling one (ask the OS):

**Linux (Debian/Ubuntu):** `sudo apt install openssh-server && sudo systemctl enable --now ssh`
(RHEL/Fedora: `sudo dnf install -y openssh-server && sudo systemctl enable --now sshd`).

**macOS:** built in - enable Remote Login: `sudo systemsetup -setremotelogin on`
(or System Settings > General > Sharing > Remote Login).

**Windows (elevated PowerShell):**
```
Add-WindowsCapability -Online -Name OpenSSH.Server~~~~0.0.1.0
Start-Service sshd
Set-Service -Name sshd -StartupType Automatic
# the install's rule may EXIST but cover only the Private profile; enable it for every profile:
if (Get-NetFirewallRule -Name OpenSSH-Server-In-TCP -ErrorAction SilentlyContinue) {
    Set-NetFirewallRule -Name OpenSSH-Server-In-TCP -Enabled True -Profile Any
} else {
    New-NetFirewallRule -Name OpenSSH-Server-In-TCP -DisplayName 'OpenSSH Server (sshd)' -Enabled True -Direction Inbound -Protocol TCP -Action Allow -LocalPort 22 -Profile Any
}
```
The default ssh shell on Windows is `cmd.exe`; to make it PowerShell set the `DefaultShell` value under `HKLM:\SOFTWARE\OpenSSH`.

**With `DefaultShell` set to `pwsh` or `powershell`, PowerShell parses the ssh command string, not
`cmd.exe`.** Separate commands with `;`, never `&`: in PowerShell 7 a `&` after a command starts a
background JOB that dies with the session, so `ssh host 'pwsh -File x.ps1 & del x.ps1'` printed a
`Job1 BackgroundJob` table, exited 0 and never ran the script (measured). Read the value
(`Get-ItemProperty HKLM:\SOFTWARE\OpenSSH`) before choosing separators or quoting; the `cmd.exe`
rules in the table above assume it is unset.

**Port 22 times out (filtered) while `sshd` is running: check the rule's PROFILE before anything
else.** Observed on Windows Server 2025: `OpenSSH-Server-In-TCP` already existed but was scoped to
the Private profile, and a fresh NIC outside a domain is Public, so a "create the rule if it is
missing" step found it and changed nothing. Compare
`Get-NetFirewallRule -Name OpenSSH-Server-In-TCP | Select-Object Enabled, Profile` with
`Get-NetConnectionProfile`, and enable it with `-Profile Any` as above.

**Key-only login needs two settings, and a restart from outside the session.** In
`C:\ProgramData\ssh\sshd_config` set `PasswordAuthentication no` AND
`KbdInteractiveAuthentication no`: with only the first, sshd was observed still offering
keyboard-interactive, which prompts for the same password. Confirm a key login works first: for a
member of Administrators the stock config reads the key from
`C:\ProgramData\ssh\administrators_authorized_keys`, not the profile's `.ssh`. Only Administrators
and SYSTEM may have access to that file; with a wider list sshd can ignore ALL of it (observed), and
the client sees just `Permission denied (publickey)`. After writing it, set the access by SID (names
are localised), `icacls <file> /inheritance:r /grant "*S-1-5-32-544:F" "*S-1-5-18:F"`, and read it
back with `icacls <file>`: an explicit entry for anyone else survives that and needs
`/remove "*<SID>"`. Then restart sshd from the console, WinRM (`Invoke-Command`) or a one-shot
SYSTEM scheduled task (registered with no trigger, as in `bitranox:coding-python-pwshpy`), never
from inside an ssh session: `Restart-Service sshd` run there ends with the session it runs in, even
as a detached `Start-Process`, and the restart never completes. Verify from the client with
`ssh -o PreferredAuthentications=none user@host`: its refusal lists the methods still offered, and
`Permission denied (publickey)` means keys only.

**A detached helper can end with the ssh session that started it.** A program tested over ssh that
hands work to a helper meant to outlive it (an uninstaller's delayed delete, a relauncher) was seen
to lose the helper when the command returned and the session closed; with the session held open 20 s
the helper finished. Keep the session open past the helper's expected end (append a wait to the same
remote command), or start the program from a scheduled task, before you call the helper broken. Do
not rely on the close to stop anything either: a session cut mid-command was seen to leave its
process tree running (row "Remote Windows PowerShell").

**In `cmd.exe`, a digit right before `>` is taken as part of the redirection.** Recording an exit
code with `echo RC=%ERRORLEVEL%>> rc.txt` expands to `echo RC=0>> rc.txt`, which cmd reads as a
redirect of handle 0, so the RC line never reaches the file and the run's result is lost. Any
single-digit code is eaten the same way (`RC=1>>` appends `RC=` with no digit). Put the
redirection first: `>> rc.txt echo RC=%ERRORLEVEL%`.

**Waiting for a Windows host to have NO process from its DefaultShell's folder (swapping or
updating that pwsh): poll with `scp`, not `ssh`.** Every ssh command starts the DefaultShell, so
the poll itself holds the folder it waits on; `scp` runs `sftp-server` and starts no shell. Have
the job write a result file and fetch it with `scp` every 10-20 s. Measured: scp polling let a
pwsh swap finish 9-80 s after start (3 runs); one open `ssh host Start-Sleep 90` kept it waiting
until that session ended.

## Hook / script

`block-pgrep-self-match` (PreToolUse on Bash and PowerShell) catches the echo-label pgrep self-match, including `ssh ... 'pgrep ...'`. `warn-inline-powershell` (PreToolUse on Bash and PowerShell) is the one that fires on an inline remote `-Command`, and it points back here.

For remote PowerShell, use a small wrapper doing these steps. None ships with this skill, so first check whether your environment already provides one (a local script on PATH) before writing your own:

```bash
# 1. syntax-check locally, so a typo fails here rather than half-running on the target
pwsh -NoProfile -Command '$null = [ScriptBlock]::Create((Get-Content -Raw ./job.ps1))'
# 2. ship it and run the FILE - a path has nothing for cmd.exe to eat
scp ./job.ps1 user@host:C:/Windows/Temp/job.ps1
ssh user@host 'powershell -ExecutionPolicy Bypass -File C:/Windows/Temp/job.ps1'
# 3. fetch the result with a forward-slash SOURCE path, and tidy only once the copy is here
scp user@host:C:/Windows/Temp/result.json ./ && test -s ./result.json &&
    ssh user@host 'cmd /c del C:\Windows\Temp\job.ps1 C:\Windows\Temp\result.json'
```

That sequence is what avoids the cmd-quoting trap.

**A probe `.ps1` run by Windows PowerShell 5.1 must not set `$ErrorActionPreference = 'Stop'`
around native commands.** Over ssh the native command's stderr is redirected, and 5.1 turns ANY
stderr line into a terminating `NativeCommandError`, even with `2>$null` on the call: a
`python.exe` printing one warning aborts the script after its first run. Use `'Continue'` and
check `$LASTEXITCODE` after each native call yourself, or run the script under pwsh 7, where
stderr no longer feeds `$ErrorActionPreference` (checked on pwsh 7.6: a native stderr line under
`'Stop'` did not stop the script) and `$PSNativeCommandUseErrorActionPreference = $true` turns a
non-zero EXIT CODE into the error instead.

To parse-check SEVERAL files, never append them after `-Command`: pwsh joins every word after
`-Command` into the command TEXT, so the paths are parsed and run as code instead of reaching the
block as `$args` (measured: `pwsh -Command '$args.Count' ./x.ps1` failed parsing
`$args.Count ./x.ps1`; a real deploy script executed the file it meant to check). Put the check in
its own `.ps1` and run `pwsh -File check.ps1 a.ps1 b.ps1` (the `ParseFile` checker in
`bitranox:coding-python-pwshpy`), with a deliberately broken file as the negative control.
