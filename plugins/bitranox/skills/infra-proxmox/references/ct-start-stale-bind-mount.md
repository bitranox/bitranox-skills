# CT will not start: a stale network mount under a bind mount

A container whose `mpN` bind mount points at a host path on NFS or CIFS fails to start when that
host mount has gone stale (the file server restarted, the share was re-exported, a nightly
stop-mode `vzdump` restarted the CT while the share was away). The CT-won't-start checks (lock,
`pct fsck`, the unit journal) point nowhere near it, and `journalctl -u pve-container@<id>` shows
only `status=1/FAILURE`.

## Read the status number as an errno

The start log (`pct start <id> --debug`, or the task log) carries a line like:

```text
run_buffer: ... Script exited with status 116
... lxc.hook.pre-start for container "<id>"
```

The pre-start hook is PVE's `lxc-pve-prestart-hook`, a Perl script. Perl's `die` exits with the
current errno (`$!`) when one is set, so the status is an errno number, not a hook-specific code.
Translate it before guessing: `python3 -c "import os; print(os.strerror(116))"` prints
`Stale file handle` (ESTALE, 116 on Linux). An ESTALE from the pre-start hook means a bind-mount
source could not be stat'ed.

## Find the stale source

For each `mpN:` line of `pct config <id>`, stat its host path with a bound, since a stale or hung
network mount can block forever:

```bash
pct config <id> | awk -F'[ ,]' '/^mp[0-9]+:/ {print $2}' | while read -r src; do
  timeout 5 stat -- "$src" >/dev/null 2>&1 && echo "ok    $src" || echo "FAIL  $src"
done
```

systemd still lists the `.mount` unit as `active (mounted)`: the unit state is not evidence that
the mount works.

## Remount, and check the remount really is new

`umount` then `mount` of the host path is the fix, then `pct start <id>`. For CIFS it can come
back STILL stale: when another running CT bind-mounts the same path, that bind pins the old
superblock, and the kernel CIFS client reuses it for the new mount. Check the device number
(the `major:minor` field, the third column of `/proc/self/mountinfo`) before and after:

```bash
grep ' <host path> ' /proc/self/mountinfo | awk '{print $3}'
```

The same number after the remount means the old superblock came back. Either mount with
`-o nosharesock` (a fresh connection and superblock; verify the number changed), or stop the CT
that holds the old one first. To find the holder, look for the same `major:minor` in
`/proc/<CT init pid>/mountinfo` of each running CT (`lxc-info -n <id> -p -H` prints the pid).

## CT down after a stop-mode backup: the hookscript mounted in the wrong namespace

A CT whose hookscript changes a host mount in `pre-start` (`zfs set readonly=off <dataset>`, a
`mount`, a remount) starts fine with `pct start`, but stays stopped after `vzdump --mode stop` with
`Read-only file system` in the log. For every mode but suspend, vzdump first moves itself into a
private mount namespace, and it restarts the CT from there, so the hook runs there too and its
mount change stays there. The CT itself is started by systemd in PID 1's namespace, which never
sees the change.

Run the mount-changing command in PID 1's namespace, and read the result back there:

```bash
nsenter --mount=/proc/1/ns/mnt -- zfs set readonly=off <dataset>
nsenter --mount=/proc/1/ns/mnt -- findmnt -no OPTIONS <mountpoint>    # must start with rw
```

Test such a hook on every path that starts the CT: `pct start`, `pct reboot`, a node boot with
`onboot: 1`, and `vzdump <id> --mode stop`. Before each run put the mount back to the state the hook
must change (`readonly=on` here), or what an earlier start left behind passes the test.
