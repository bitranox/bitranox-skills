# A container with a read-only root file system (ZFS `readonly=on`)

Back to the index: `../SKILL.md`. Useful for an exposed container, such as a reverse proxy.
Measured on PVE 9.

**A dataset that is simply set `readonly=on` stops the container from starting.** PVE writes
hostname, `/etc/hosts`, `resolv.conf` and the network configuration into it at every start, so
`lxc.hook.pre-start` fails.

## Pattern

1. A PVE hookscript (`pct set <id> --hookscript local:snippets/<file>`) whose `pre-start` phase runs
   `zfs set readonly=off <dataset>` and whose `post-start` phase runs `zfs set readonly=on
   <dataset>`. Both also run when a stop-mode vzdump starts the container again. The file must be
   executable:

   ```sh
   #!/bin/sh
   # PVE calls this as: <file> <vmid> <phase>
   ds=<pool>/subvol-$1-disk-0
   case "$2" in
     pre-start) exec zfs set readonly=off "$ds" ;;
     post-start) exec zfs set readonly=on "$ds" ;;
   esac
   ```
2. **Mask `reboot.target` inside the container** and restart it with `pct reboot <id>`. A reboot
   from inside bypasses the hookscript, so the container stays down.
3. Give every path that is written at run time a tmpfs in the container's `/etc/fstab`:
   `tmpfs /var/log tmpfs rw,nosuid,nodev,size=64M,mode=0755 0 0`.
4. `pct set` on the running container (network, hostname) needs `readonly=off` for that moment.

## What needs to be writable

| Path                 | Why                                                                                                                                               |
|----------------------|---------------------------------------------------------------------------------------------------------------------------------------------------|
| `/var/log`           | Empty at every start, so a service whose log directory lives there refuses to start: ship a `tmpfiles.d` line, `d /var/log/nginx 0755 root adm -` |
| `/var/lib/nginx`     | An nginx that PROXIES writes request and response bodies there; it makes the subdirectories itself                                                |
| `/tmp`               | Size it for the application's large temporary files                                                                                               |
| logrotate            | Keeps its state on the root file system: mask `logrotate.timer` and size the log tmpfs for the time between two restarts                          |
| Python `__pycache__` | Can never be written later: install with the bytecode compiled, `uv tool install --compile-bytecode`                                              |

Test the whole path before the container matters: `pct reboot`, a stop-mode backup, a request
through the service. An untested first attempt took a public proxy down for three minutes.
