# Host Networking Pitfalls (ifupdown2 on Proxmox VE)

Field notes for changing `/etc/network/interfaces`, bonds and the DHCP client on a PVE node,
especially one reached only over SSH. Each trap below reads as a different problem than it is.
Behaviour marked "observed" was measured with ifupdown2 3.3.0 (the PVE 9 build).

## Dry run, DHCP and dhclient.conf

- The dry run is `ifreload -a -n` (no-act). ifupdown2 has no `--test`; it exits 2 on that
  argument.
- **A `-n` run reports a DHCP failure it never had.** On an interface being switched to
  `inet dhcp`, `ifreload -a -n` prints
  `error: <iface>: dhclient: timeout failed to detect new ip addresses` and still exits 0. No-act
  never applies the stanza, so the addon waits for an address that cannot appear. Treat that line
  as a no-act artifact, never as "DHCP does not work on this LAN".
- **Prove DHCP separately, without touching the interface:** `dhclient -1 -sf /bin/true -v <iface>`
  runs the full DISCOVER/OFFER/REQUEST/ACK exchange; look for `DHCPOFFER` and `DHCPACK` in its
  output. `-sf /bin/true` replaces the script that would configure the address. A successful probe
  DAEMONIZES (`-1` governs failure only), so kill it by PID afterwards, or it lingers as a second
  client on the interface. AppArmor confines dhclient to its own paths, so `-lf`/`-pf` outside
  `/var/lib/dhcp` are denied; read the lease from the `-v` output.
- **A `/etc/dhcp/dhclient.conf` edit needs a FRESH client.** Neither `ifreload -a` nor
  `ifreload -a -f` restarts a running dhclient whose interface stanza is unchanged (observed), so an
  `append domain-name-servers` or `supersede` line changes nothing until the client restarts, in
  practice at the next reboot. Plan the edit as a reboot, and verify it by the CONTENT of
  `/etc/resolv.conf` plus a changed mtime, never by the reload's exit code.

## Applying a change on a remote node

Never run the apply from the SSH session the bridge carries: a dropped session can leave the bridge
half-configured. Arm a rollback first, apply detached, and cancel the rollback only after the new
config is verified from a fresh session:

```bash
cp /etc/network/interfaces /root/interfaces.bak
# edit /etc/network/interfaces, then dry-run it: ifreload -a -n
systemd-run --on-active=300 --timer-property=AccuracySec=1s --unit=net-rollback \
    /bin/sh -c 'cp /root/interfaces.bak /etc/network/interfaces && ifreload -a'
systemd-run --no-block --unit=net-apply ifreload -a
# reconnect, verify address, route and DNS, then cancel the rollback:
systemctl stop net-rollback.timer
```

`AccuracySec=1s` makes the rollback fire when you expect it: a systemd timer may elapse up to
1 minute late by default (measured: a 75 s timer fired after 120 s).

A node reached over a VPN that rides the default route loses the tunnel together with the LAN when
the change fails, so the armed rollback is the way back on a node with no console.

## Changing one bridge option through the API

`pvesh set /nodes/<n>/network/<bridge> --type bridge --<option> <value>` keeps the options you leave
out, with one trap: the address method is worked out from THIS call alone. Without `--cidr` (or
`--address` and `--netmask`) a static bridge is written as `iface <bridge> inet manual`, although
its `address` line stays. So read the interface first (`pvesh get /nodes/<n>/network/<bridge>
--output-format json`) and pass `--cidr` and `--gateway` (`--cidr6` and `--gateway6` for IPv6) again
with the change. The API knows no `--bridge_stp` and `--bridge_fd` (400, `unable to parse option`);
values already in the file are kept.

The call only stages the change. Compare `diff /etc/network/interfaces
/etc/network/interfaces.new`, and drop it with `pvesh delete /nodes/<n>/network` if it is wrong.
`pvesh set /nodes/<n>/network` applies it (`ifreload -a`) and reloads the bridge your ssh session
runs over: use the rollback and the detached start above.

## A trunk NIC without a tag also carries the untagged LAN

On a VLAN-aware bridge a guest NIC with `trunks=41;42` and no `tag=` gets PVID 1 untagged, so a
firewall VM meant to see only VLANs 41 and 42 also receives the bridge's untagged frames, usually
the LAN. Give it a native VLAN nobody uses: `tag=50,trunks=41;42`. Verify on the node, with the VM
running: `bridge vlan show dev tap<vmid>i<n>`; `PVID Egress Untagged` must stand at 50, not at 1.

## A bond that must survive a missing slave NIC

When a slave NIC can be absent (a driver that fails to load after a kernel update), do NOT put
`bond-primary` in the bond stanza. ifupdown2 resolves it to an interface index while building the
bond; with that NIC absent it logs `error: ifname <nic> not present in cache`, then
`vmbr0: bridge port bond0 does not exist`, and aborts the WHOLE bond, so the bridge has no port and
the backup slave carries nothing (observed). A missing `bond-slaves` entry, by contrast, is only
skipped (`skipping slave <nic>, does not exist`). Set the preference after the bond exists:

```text
auto bond0
iface bond0 inet manual
	bond-slaves <nic> <backup-slave>
	bond-miimon 100
	bond-mode active-backup
	post-up echo <nic> > /sys/class/net/bond0/bonding/primary 2>/dev/null || true
```

`ifquery -a -i <file>` checks the syntax only; it cannot exercise a missing NIC. A node with no
console is otherwise first tested by its next boot, so prove the missing-NIC case before that boot
by running the node's own ifupdown2 against the old file (RED) and the new one (GREEN) in an
isolated mount and network namespace, which touches no real interface:

1. Copy the node's `/usr/share/ifupdown2`, `/usr/sbin/ifup` and `/etc/network/ifupdown2` into a
   scratch directory. Point `IFUPDOWN2_ADDON_DROPIN_FOLDER` (in `ifupdown/config.py`) at the
   scratch addons and set `template_enable=0`, so no mako is needed.
2. Give a venv `six` and `setuptools`, plus a stub `systemd.journal.JournalHandler`.
3. As root, `unshare -mn`: bind the scratch over `/etc/network` and `/run/network`, mount a fresh
   sysfs, create veth pairs named like the real NICs (the `dummy` module is often blocked on a host
   with a kernel-module allowlist; veth works), switch the bridge to `inet manual`, and run
   `ifup -a`.
4. Run it once with the NIC absent and once with it present. Absent must give a bond on the backup
   slave with the bridge on top; present must give both slaves with that NIC as primary
   (`cat /sys/class/net/bond0/bonding/primary`).

## An LACP bond with every link up that still loses packets

One damaged port (a weak transceiver, a bad cable) keeps its link and stays in the bond, so only
the flows hashed onto it lose frames. It reads as an unstable network: corosync logs
`Retransmit List`, some connections crawl, and a single ping looks clean. The bond must hash by flow
(`xmit_hash_policy layer3+4`), which places each ping session by its ICMP id.

1. Ping one peer with about six ids at once, one per ping (`ping -e 7001 ...`, `ping -e 7002 ...`).
   Loss that stays on some ids and is 0 on the others means one port; if every id is clean, try
   more ids, since six can miss a port. Never give two running pings the same id: they take each
   other's replies and both report heavy loss.
2. Map the ids to ports, in both directions, because the switch picks the port for the replies:
   `tcpdump -Q out -ni <slave> icmp` on each slave shows which ids it sends, `-Q in` which replies
   it receives. The suspect is the port that carries the lossy ids and none of the clean ones in
   one direction. When neither direction gives one, run the same test on the peer's bond.
3. Repeat with three sizes (`-s 56`, `-s 700`, `-s 1400`). Loss that grows with the size is frames
   being damaged, not congestion (measured on one bad port: 1.2 %, 6.6 %, 11.6 %).
4. Confirm on the hardware, at the RECEIVING end of the suspect direction: the FCS or CRC error
   counter of the switch port for frames the node sends, the CRC counters in `ethtool -S <slave>`
   for frames it receives. For optics compare the receive power in `ethtool -m <slave>` with a
   healthy port (measured: -8.2 dBm on the bad port, -2 to -3 dBm on the others).

## Bridge over an active-backup bond with a WLAN standby slave

A WiFi station may transmit only frames carrying its own MAC. A WLAN standby slave therefore needs
two settings, and the failure without either looks the same: the bond fails over within seconds,
the WLAN is associated, and the gateway stays unreachable for the whole failover.

1. **`fail_over_mac=1` as a bonding MODULE option**, in `/etc/modprobe.d/bonding.conf`:
   `options bonding fail_over_mac=1`. ifupdown2 has no attribute for it, so written in
   `/etc/network/interfaces` it is silently ignored. Without it an active-backup bond forces every
   slave to the bond's MAC, and the WLAN slave associates carrying the wired NIC's MAC. Check with
   `cat /sys/class/net/bond0/bonding/fail_over_mac` (`active 1`). A modprobe.d option takes
   effect only when the bonding module next loads, so it too needs the reboot below.
2. **Unpin the bridge MAC.** PVE ships
   `/var/lib/ifupdown2/policy.d/proxmox-bridge-mac-from-port.json` with
   `bridge_set_static_mac_from_port: yes`, so ifupdown2 pins vmbr0 to the wired NIC's MAC.
   With the bond on the radio, every frame then leaves with a foreign source address and the AP
   drops it. Diagnose with `cat /sys/class/net/vmbr0/addr_assign_type`: `3` means set by userspace,
   that is pinned. Override it in `/etc/network/ifupdown2/policy.d/<name>.json` (a file there
   overrides the shipped default):

   ```json
   {"bridge": {"module_globals": {"bridge_set_static_mac_from_port": "no"}}}
   ```

   Then REBOOT. The kernel skips the bridge's MAC recalculation while `addr_assign_type` is 3, so
   `ifreload` cannot unpin a live bridge; only recreating it clears the pin. An unpinned bridge
   takes the lowest port MAC and follows the bond's MAC changes.

Verify after the reboot: `addr_assign_type` reads `1` and vmbr0's MAC equals bond0's. Then test
the failover behind an automatic restore: arm
`systemd-run --on-active=120 --timer-property=AccuracySec=1s ip link set <nic> up` first (`<nic>`
is the wired slave), then run `ip link set <nic> down`, and watch the bridge MAC switch to the
radio's. Two limits hold either way. Bridged guests stay dark on the WLAN slave, because a station
cannot carry their MACs, so it is a host management lifeline only. And the host's DHCP address may
change on failover, since the new MAC renews its own lease, so reach the node by a stable address
(a static one, or a VPN address).

## WLAN that must stay associated: run the supplicant as a unit

Do not associate a WLAN interface that must stay up (a bond slave, a management lifeline) with a
`wpa-conf` line in `/etc/network/interfaces`. It works at boot (`ifup -a`), so a reboot test
passes, but under `ifreload -a` the ifupdown hook starts the supplicant and kills it again within
the same second (observed): the journal shows `Successfully initialized`, then `nl80211: deinit`
and `CTRL-EVENT-TERMINATING`, `/run/wpa_supplicant*` is gone, and nothing reports an error.

Use the packaged unit instead:

- the config at `/etc/wpa_supplicant/wpa_supplicant-<iface>.conf`;
- `systemctl enable --now wpa_supplicant@<iface>`;
- a drop-in `/etc/systemd/system/wpa_supplicant@<iface>.service.d/restart.conf` holding
  `[Service]`, `Restart=on-failure` and `RestartSec=10`, because the packaged unit has no
  `Restart=` at all;
- the stanza `iface <iface> inet manual`, with no `wpa-conf` line.

The unit runs the supplicant in the foreground, survives reload and reboot, and re-associates on
its own.

**A handshake failing with `4-Way Handshake failed - pre-shared key may be incorrect`** (often
after `WPA: Failed to set PTK to the driver`) on a host with a kernel-module allowlist is usually a
blocked cipher module, not a wrong passphrase. mac80211 requests the CCMP cipher from the crypto
API by alias at handshake time, so it appears in no static dependency list. Read the allowlist's
log before touching the passphrase (`journalctl -t modulejail --since -10m` shows `blocked: ccm`
per attempt) and allow `ccm cmac gcm` with the wireless driver's closure; see
`bitranox:infra-modulejail`.

## A bridge that changes role: snapshots still name it

A `qm`/`pct` snapshot stores the guest config as it was at snapshot time, in its own
`[<snapname>]` section of `/etc/pve/lxc/<id>.conf` (`/etc/pve/qemu-server/<id>.conf` for a VM).
Moving a guest's NIC to another bridge (`pct set <id> --net0 ...,bridge=vmbr1`) changes only the
live section, so a later rollback silently puts the NIC back on the OLD bridge. That matters when
a bridge changes role, for example a LAN bridge that becomes the WAN bridge to a modem: a rollback
then plugs the guest straight into the upstream network, past the firewall.

Before giving a bridge a new role, list every section, live and snapshot, that still names it:

```bash
awk 'FNR==1{s="live"} /^\[/{s=$0} /^net[0-9]+:/ && /bridge=vmbr0([,[:space:]]|$)/ {
  print FILENAME, s, $0 }' /etc/pve/lxc/*.conf /etc/pve/qemu-server/*.conf
```

For each snapshot hit, delete the snapshot (`pct delsnapshot` / `qm delsnapshot`) or rewrite its
`netN` line, writing the conf back whole (read, change, write; `sed -i` fails on pmxcfs).
