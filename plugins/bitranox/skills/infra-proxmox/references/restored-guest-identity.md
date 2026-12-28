# A Restored CT as a New Machine

`pct restore` of another machine's backup into a new CT id brings far more of that machine than
its data, and none of it shows while the CT is stopped: everything reads normal until the first
start, when it surfaces as a DHCP collision, a mail alert from the wrong host, or a deploy that
overwrites this machine with the other one's config. When the new CT is to be a separate machine
while the source keeps running on the same network, strip the inherited identity OFFLINE, before
the first start, so the copy never runs on the source's LAN.

Work against the stopped rootfs: `pct mount <id>` mounts it under `/var/lib/lxc/<id>/rootfs`
(`pct unmount <id>` afterwards). Do not hard-code a storage path such as a ZFS subvol: where the
volume lives depends on the storage, so take it from `pct config <id>` if you need it.

## Checklist

1. **Network (`net0`: hwaddr AND ip).** `pct restore` keeps the source's `net0`. `--hostname` and
   `--onboot` given to `pct restore` do take effect; a `--net0` given to it does not, and it fails
   silently. Measured on pve-container 6.1.16 (PVE 9.2): `pct restore <id> <archive> --unique 1
   --net0 ...,ip=<new>/24` produced the fresh MAC that `--unique` generates, but net0 still carried
   the source's static `ip=`. Started like that, the copy takes the source's address. So use
   `--unique 1` for the MAC, read the line it left (`pct config <id> | grep ^net0`), then set the
   whole line before the first start with
   `pct set <id> --net0 name=eth0,bridge=vmbr0,hwaddr=<the MAC just read>,ip=<new>/24,gw=<gw>,...`
   (copy every other field from that readback unchanged), and read it back:
   `pct config <id> | grep ^net0` must show the new hwaddr AND the new ip. A duplicate MAC on one
   L2 breaks DHCP for both guests, and a duplicate static ip breaks the source; both surface only
   once the copy first starts.
2. **machine-id.** Blank `<rootfs>/etc/machine-id` (an empty file; systemd generates a new id at
   boot). Then `ls -l <rootfs>/var/lib/dbus/machine-id`: on many images (Ubuntu, Debian) it is a
   symlink to `/etc/machine-id`, already covered by the blanking, so leave the link alone. Never
   write through it from the host: its absolute target resolves to the HOST's own
   `/etc/machine-id` there. Delete it only when it is a regular file. For the other identities a
   clone shares, see `bitranox:net-tailscale` (node key) and
   `bitranox:infra-chrome-remote-desktop` (CRD host id).
   `pct clone` (pve-manager 9.3.1) already truncates the clone's `/etc/machine-id` to an empty
   line for systemd guests (`clear_machine_id` in `PVE/LXC/Setup/Base.pm`), so a reset script must
   accept an empty file as "already blank", not refuse it as malformed. The old id then survives
   only as the name of the directory under `<rootfs>/var/log/journal/`: remove that directory. PVE
   resets neither the SSH host keys nor the mail identity (steps 3 and 4 still apply). Measured
   2026-11-27 on a CT cloned with `pct clone` under pve-manager 9.3.1.
3. **SSH host keys.** Delete `<rootfs>/etc/ssh/ssh_host_*` and regenerate with
   `ssh-keygen -A -f <rootfs>`. On an unprivileged CT, chown the new files to the idmap base
   (`100000:100000` by default) afterwards, because they were created as host root. Inherited keys
   make the two machines indistinguishable to their clients.
   `ssh-keygen -A` run in a chroot of the stopped disk fails, because it opens `/dev/null` and
   `/dev` is empty there: create an empty file `<rootfs>/dev/null` first and remove it
   afterwards. For an unprivileged CT run the chroot as
   `lxc-usernsexec -m b:0:100000:65536 -- chroot <rootfs> ...`: the files get the right owner, and a
   link on the container's disk cannot lead host root elsewhere.
4. **Hostname, DNS and description.** `pct set <id> --hostname <name>` (and check
   `<rootfs>/etc/hostname`), `--nameserver`/`--searchdomain` if the CT is to resolve differently
   from the source, and `--description`: the description is inherited verbatim and describes the
   SOURCE, so it actively misleads the next reader. The mail identity is separate from the
   hostname and is not rewritten by it: `<rootfs>/etc/mailname` and a `myhostname =` line in
   `<rootfs>/etc/postfix/main.cf` still name the source, so the copy's mail goes out as the
   source machine. Rewrite both (or drop `myhostname` so postfix uses the hostname).
5. **The deploy checkout and every unit naming it.** A service may RUN from the source machine's
   checkout: a unit whose `WorkingDirectory=` or `ExecStart=` points there makes the copy run the
   other machine's code, and possibly push to its repo. Grep the units for the source's name and
   paths (`grep -rn <source-name> <rootfs>/etc/systemd/system <rootfs>/usr/lib/systemd/system`)
   and repoint them; do not just delete the directory.
6. **The application's own site data.** Registrations, presets and any address the service
   advertises. Blank an address rather than keep the source's, so a premature start fails loudly
   instead of answering for the machine still serving that site.
7. **Docker containers.** A container with a `restart:` policy starts again with the environment it
   was CREATED with (the source's addresses, names and tokens), whatever the compose and `.env`
   files say after your edits. After the first start, and before any client can reach the copy,
   recreate every stack (`docker compose down && docker compose up -d`), then check each variable
   you changed by name: `docker exec <container> printenv <VAR>`. Do not dump the whole
   environment, which can hold secrets.

8. **Credentials.** A base image hands its logins to every clone: a token inside a git remote URL,
   `~/.config/gh`, `~/.claude`, `~/.netrc`, cloud and registry logins under `/root` and each home,
   and the same tokens again in `/var/log/auth.log` and the journal. Search the stopped rootfs
   before the first start and print file names only:
   `grep -rlE 'ghp_|github_pat_|glpat-' <rootfs>/{root,home,etc,var/log}`. That finds GitHub and
   GitLab tokens only, so look at the named files too. Remove the logins, root's own
   `/root/.ssh/id_*` and the inherited logs, and leave them out of the
   archive described below. Then give the clone its own.

On a CT or VM cloned from one base, two more identities are shared, and neither shows an error:

- **The iSCSI initiator name**, `/etc/iscsi/initiatorname.iscsi`. A target takes two machines with
  one name for one host. Write a new one before the first login to a target:
  `echo "InitiatorName=$(iscsi-iname)" > /etc/iscsi/initiatorname.iscsi`, then restart `iscsid`.
- **root's own key pair**, `/root/.ssh/id_*`. Every clone can log in wherever the first one can.
  Generate a new pair per clone and authorize each one where it is needed.

To find what else a base passes on, run `sha256sum` over the per-machine files on two clones
(add `/etc/hostid` where ZFS is in use): an equal hash is an identity they still share.

Archive everything you remove into a dated tar inside the guest rather than deleting it, so a
wrong call about whose data it was costs one restore.

## The first start can report a failure that did not happen

`pct start <id>` on the restored copy exited 1 with
`failed to connect to monitor socket: Connection refused` and
`unable to get PID for CT <id> (not running?)`, while the CT had started and was running
(pve-container 6.1.16). Read `pct status <id>` before acting on that error. A blind second
`pct start`, or a stop-and-start, against a CT that is already up only adds a fault of your own.

## Verify from ground truth

Check the result itself, never the script that produced it: after the first start, compare the SSH
host key fingerprints (`ssh-keygen -lf <key>.pub`) with the source's and require them to differ,
read `net0`, `/etc/machine-id` and the hostname back, and on an unprivileged CT check that every
file you created from the host is owned by the idmap base (`stat -c '%u:%g' <file>`).

## Changing the network of a RUNNING container

`pct set <id> --net0 ...` from `ip=dhcp` to a static address adds the new address at once and leaves
the DHCP address and its default route in place (systemd-networkd), so a path test can use the old
way and mislead. `--nameserver` and `--searchdomain` are only recorded as pending (`pct pending
<id>`), although `pct set` exits 0: `/etc/resolv.conf` keeps the old server until the next start.
Restart the container. When it must keep running, run `networkctl reload && networkctl reconfigure
eth0` inside and write the new servers into its `/etc/resolv.conf`; where Tailscale manages that
file, the old upstream also stays in `/etc/resolv.pre-tailscale-backup.conf`. Check `ip -br addr`,
`ip route` and `/etc/resolv.conf`.
