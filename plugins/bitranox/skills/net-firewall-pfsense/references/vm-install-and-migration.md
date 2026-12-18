# pfSense in a VM: installing it, and replacing a bare-metal box with it

Part of `bitranox:net-firewall-pfsense` (see SKILL.md). Installation and cut-over notes for
running pfSense CE as a virtual machine (QEMU/Proxmox), measured on 2.8.1. None of this is a
`pfsense.py` verb: these steps happen before the box exists or while it has no network.

## Installing pfSense CE in a VM

- **The CE ISO is the Netgate Installer**, not a self-contained image: it downloads the release
  it installs, so the VM needs internet on its WAN interface during the install, and it offers a
  list of versions to choose from (current and older releases). Pick the version on purpose.
- **Swap size is set only under Advanced Options on the Welcome screen** (default 1G). The ZFS
  disk flow never asks for it. Answering No at the Last Chance (wipe) prompt to go back does not
  return to the disk step: it aborts the whole install and starts again at the copyright notice.
  Set the swap before entering the disk flow.
- **First boot of the default config loops on interface assignment** when the "proceed?" prompt
  gets an empty Enter: the dialog starts again. Answer `y` explicitly. The default config names
  `em0`/`em1`; a VM with virtio NICs has `vtnet0`/`vtnet1`, so assign them by hand.
- **Over a VNC console, type one prompt at a time** and take a screenshot after each: keystrokes
  sent in a batch fall out of step as soon as a dialog restarts. A QEMU VNC console needs shifted
  characters sent as shifted keys (`bitranox:compuse-vnc`, its `--us-shift` handling).
- The console root shell is tcsh, not sh: see "The console shell is tcsh" in SKILL.md.
- **Leave `queues=` off the VM's NICs: pfSense uses one queue pair per NIC whatever the host
  offers.** Its kernel has ALTQ, and FreeBSD's vtnet driver then drops the multiqueue feature
  (`if_vtnet.c`: "Deactivate MQ Feature flag, if driver has ALTQ enabled"). Measured on 2.8.1
  with `queues=2` offered: `dev.vtnet.N.max_vq_pairs: 1` on every NIC, `hw.vtnet.mq_disable: 0`.
  2.8.1 has no tunable that changes this (`sysctl -d hw.vtnet` lists none); newer FreeBSD source
  has `hw.vtnet.altq_disable`, which would trade the extra queues for ALTQ on vtnet. Extra queues
  only add vhost threads on the host. Check on the box: `sysctl dev.vtnet | grep vq_pairs`.

## Handing a secret-bearing file to a VM with no network

A restored `config.xml` or a Tailscale state directory holds secrets, so do not serve it over HTTP
on the LAN. Build a small ISO and attach it as the VM's CD:

```bash
mkdir iso-root && cp config.xml iso-root/          # plus any other files, e.g. a state dir
genisoimage -r -o handover.iso iso-root
```

- **`config.xml` in the ISO root is installed at boot** by pfSense's external config loader
  (measured: the sha256 of `/cf/conf/config.xml` afterwards equalled the source file). Check that
  hash on the box rather than trusting the boot.
- **Other files are copied by hand** after `mount_cd9660 /dev/cd0 /mnt` in the box's shell.
- **A running QEMU VM's CD could not be swapped from the HMP monitor** (`change ide2 ...` and
  `change drive-ide2 ...` both answered `Device not found`). Stop the VM, attach the ISO with
  `qm set <vmid> --ide2 <storage>:iso/handover.iso,media=cdrom`, start it.
- **A package installed BEFORE the restore keeps its old `rc.conf.d` values** (for example
  `tailscaled_enable=NO`) until the package resyncs; a reboot after the restore resynced it.
  Check the package's service actually runs after the restore.
- Delete the ISO from the storage when done: it holds the secrets in clear.

## Replacing a bare-metal pfSense by a VM

- **Give the VM's NICs the old box's MACs** (`qm set <vmid> --net0 virtio=<old WAN MAC>,...
  --net1 virtio=<old LAN MAC>,...`). The cable modem then hands the VM the SAME public address
  without a modem restart, and LAN clients keep their ARP entry for the gateway (measured: same
  public address and gateway MAC after the swap).
- **Keep both VM links down until the old box is off** (`link_down=1` on each `netN`, cleared with
  `qm set` once the old box is powered off). Two devices with one MAC and address on a LAN break
  both. Afterwards, prove there is only one: send ARP requests for the gateway address from a LAN
  host (`arping -c 3 <gateway>`) and count replies per request - one reply each means one device,
  two means a twin still answers.
- **Rewrite the restored `config.xml` for the VM's interfaces before handing it in:** rename the
  physical interface names (`igbN`, `emN`) to the VM's (`vtnetN`), drop interfaces with no VM NIC,
  and diff the result against the original. Use an XML library, never sed
  (`bitranox:files-edit-xml`).
- **The restored config carries the reservations but not the dynamic leases.** The lease table
  (`/var/dhcpd/var/db/dhcpd.leases` for ISC dhcpd) is not in `config.xml`, so the new firewall
  starts with no leases and every host that kept its address only through a long-lived dynamic
  lease gets a new one. Before the cut-over, list the old box's active leases and pick out every
  address something else points at by IP (a service clients were configured with, a port forward
  target, a DNS override, a firewall rule); give each a reservation for the address it holds now
  (`pfsense.py dhcp add --mac M --ip A --hostname H`), first shrinking the pool when that address
  lies inside it (a reservation inside the pool is what `doctor` flags), or copy the lease file
  across with the config. Otherwise the cut-over
  silently moves those hosts and whatever depends on their address stops working.
- **Every Tailscale node behind the firewall needs a `tailscaled` restart after the swap**: see
  `bitranox:net-tailscale`, "Replacing the NAT or firewall in front of running nodes".
