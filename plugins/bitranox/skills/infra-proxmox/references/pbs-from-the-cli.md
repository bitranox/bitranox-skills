# Proxmox Backup Server from the command line

Back to the index: `../SKILL.md`. Storage options: `../ch07-storage/proxmox-backup-server.md`.
Measured with PBS 4.2 and PVE 9.3. Contents: attach a node, mail, limit a thin line, first
backup over a thin line, was a guest backed up, restore into the same VMID, files out of a VM
backup.

## Attach a PVE node without the secret on a command line

`pvesm add pbs` logs in at once and removes the storage's password file when the login fails, so a
file written beforehand does not help, and `--password` puts the secret into the process list. Add
the storage disabled, write the file, then enable it.

Use one namespace and one token per node, because guest IDs repeat between unclustered nodes.

1. On the PBS, the namespace, the user and its rights. `cert info` shows the fingerprint for step 2:

   ```bash
   proxmox-backup-debug api create /admin/datastore/<ds>/namespace --name <node> \
       --output-format json
   proxmox-backup-manager user create backup@pbs            # once, no password needed
   proxmox-backup-manager acl update /datastore/<ds>/<node> DatastoreBackup --auth-id backup@pbs
   proxmox-backup-manager cert info | grep -i fingerprint
   ```

2. On the PVE node, the disabled storage:

   ```bash
   pvesm add pbs <id> --disable 1 --server <pbs> --datastore <ds> --namespace <node> \
       --username 'backup@pbs!<node>' --fingerprint '<sha256>' --content backup
   ```

3. From a machine that reaches both, the token. Its secret is shown only this once, so pipe it
   straight into the password file and never onto the screen:

   ```bash
   ssh root@<pbs> 'proxmox-backup-manager user generate-token backup@pbs <node>' |
     sed -n 's/.*"value": *"\([^"]*\)".*/\1/p' |
     ssh root@<node> 'umask 077; f=/etc/pve/priv/storage/<id>.pw
       mkdir -p /etc/pve/priv/storage; cat > $f; test -s $f && echo stored'
   ```

4. On the PBS, the token's own rights:

   ```bash
   proxmox-backup-manager acl update /datastore/<ds>/<node> DatastoreBackup \
       --auth-id 'backup@pbs!<node>'
   ```

5. On the PVE node: `pvesm set <id> --disable 0`, then `pvesm status --storage <id>` reads `active`.

No `stored` in step 3 means the secret is lost: `proxmox-backup-manager user delete-token backup@pbs
<node>` on the PBS, then repeat steps 3 and 4.

In a cluster `storage.cfg` is shared: limit such a storage with `--nodes <node>`.

`proxmox-backup-manager ... list` can panic in `text_table.rs` when stdout is not a terminal. In a
script pass `--output-format json` wherever the command has that option.

## Mail for failed prune, verify and garbage collection jobs

On a PBS installed from the package `root@pam` has no mail address, so the default target
`mail-to-root` sends nothing and a failed job stays silent. Set one and prove the path:

```bash
proxmox-backup-manager user update root@pam --email admin@example.com
proxmox-backup-manager notification target test mail-to-root
journalctl -t postfix/smtp --since "-5 min"      # require status=sent
```

## Leave bandwidth for a site with a thin line

Limit it on the server, by the client's address. It then holds for every backup from that site,
and nothing changes on the client:

```bash
proxmox-backup-manager traffic-control create site-a --network 192.0.2.10/32 \
    --rate-in 1MB --burst-in 2MB --comment "leave upload for the site"
proxmox-backup-manager traffic-control list --output-format json
```

`rate-in` is what the server receives, so it limits backups; `rate-out` limits restores. `1MB` is
one megabyte per second, 8 Mbit/s. The network is the address the PBS sees: over a VPN that is the
VPN address. Measured: 1010 kB/s on the wire at `1MB`, ping times at the site unchanged.

## First stop-mode backup over a thin line: send the data beforehand

A stop-mode backup of a container keeps it down until the last byte is sent (6 GB at 1 MB/s took
more than 17 minutes for the first half). Run one backup by hand in snapshot mode while the
container works, then let the schedule use stop mode, which sends only what changed:

```bash
pct config <id> | grep '^mp'                                      # must print nothing
vzdump <id> --storage <pbs-id> --mode snapshot
```

Check the mount points first: when a volume cannot be snapshotted, vzdump falls back to suspend
mode, which interrupts the container. Later runs still read every file (87 s for 6 GB on a laptop
SSD) because that is how changes are found; only the upload shrinks.

## Was this guest backed up?

A job over several guests is ONE `vzdump` task whose UPID carries no guest id
(`...:vzdump::root@pam:`). `pvenode task list --vmid <id>` therefore never shows it and reads as
"no backup". Ask the storage:

```bash
pvesm list <storage> --vmid <id>
```

On a PBS the volume id ends in the START time in UTC (`Z`). The first line of the job's task log
lists its guests.

## Restoring into the same VMID deletes the guest's snapshots

`qmrestore --force` and Restore in the GUI replace the guest: ALL its Proxmox snapshots are gone,
and the backup does not hold them (vzdump says `snapshots found (not included into backup)`). List
them first with `qm listsnapshot <id>`. Restore into a free VMID instead, or copy a snapshot worth
keeping out of the way before the restore (`zfspool` storage, one line per disk):

```bash
zfs send <pool>/vm-<id>-disk-0@<snap> | zfs recv -u <pool>/keep-<id>-disk-0
zfs get -H -o value guid <pool>/vm-<id>-disk-0@<snap> <pool>/keep-<id>-disk-0@<snap>   # equal
```

## Files out of a VM backup whose disk holds LVM

Read-only, on a PVE node, without starting the guest and without activating its volume group on
the host. Only with a backup you trust.

1. Map each disk: `proxmox-backup-client map vm/<id>/<RFC3339 UTC time> drive-scsi0.img`, with the
   repository and namespace options or environment. It prints the `/dev/loopN`.
2. Find the partition offset (`fdisk -l /dev/loopN`) and read the LVM text metadata from the
   start of the physical volume:
   `dd if=/dev/loopN bs=512 skip=<partition start> count=2048 | strings`. Take
   the copy with the HIGHEST `seqno`. Note `extent_size`, `pe_start` and, for the wanted volume,
   each segment's `start_extent`, `extent_count` and `stripes` (physical volume, first extent). This
   works for segments with `stripe_count = 1`; a volume on several disks needs each one mapped,
   and a thin or striped volume needs another table type.
3. Build the volume, one line per segment, everything in 512-byte sectors:
   `<start_extent*extent_size> <extent_count*extent_size> linear /dev/loopN <offset>` with offset =
   partition start + `pe_start` + first extent * `extent_size`. Feed it to
   `dmsetup create restore-lv --readonly`.
4. `mount -o ro,noload,nosuid,nodev,noexec /dev/mapper/restore-lv /mnt/restore` (`noload` is for
   ext3 and ext4; xfs takes `norecovery`).
5. Clean up in this order: `umount`, `dmsetup remove restore-lv`,
   `proxmox-backup-client unmap /dev/loopN`; then check `losetup -a`, `dmsetup ls`
   and `/proc/mounts`.

- `umount: target is busy`: a search started over ssh runs on after the ssh ended. Find it through
  `/proc/*/cwd` and `/proc/*/fd`.
- Listings that work while reading a file gives `Input/output error`: the mapping is gone and the
  listing comes from the cache.
- Absolute symlinks inside the image resolve on the HOST.
