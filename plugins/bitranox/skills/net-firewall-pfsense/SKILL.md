---
name: net-firewall-pfsense
description: Use when working on a pfSense firewall - a host reachable inside its subnet but dead beyond it with nothing logged, "ARP Table Static Entry", DHCP reservations, unbound host overrides, pfctl tables, snort2c blocking a CDN, a config.xml snapshot, or any change you would otherwise make by hand-writing PHP over SSH.
---

# pfSense from the command line

pfSense has no CLI for its own configuration, so changes get made by hand-writing PHP and pushing
it over SSH through four quoting layers. `scripts/pfsense.py` does that part, so the effort goes
into deciding what to change.

SKILL.md holds the rules; a row or section that names a `references/` page has the detail there,
so open that page with the Read tool when the task reaches it.

## Before you change a firewall

Read that site's own change rule first, if it has one, in the project's CLAUDE.md, network docs or
runbook; it outranks the defaults here, and nothing in this tool will point you at it. A site may
require a hypervisor disk snapshot or a dated config copy in a named folder, and may forbid a RAM
snapshot. Where no rule says otherwise, on a firewall that runs as a VM also take a hypervisor
snapshot: `snapshot` saves the config, not the disk.

`snapshot`, and the one each `--apply` takes, writes to the tool's private state directory, which
is not the site's backup folder. Where the site keeps one, copy the file there or point
`--snapshot-dir <folder>` at it, and check that it arrived. The file is named
`config-<host>-<YYYYmmddHHMMSS>.xml`. A backup folder inside the site's git repo is accepted when
the repo ignores it and tracks nothing in it; the rule and the warning it can print are below.

A gateway or routing change on a box reached only over the network, with no console and no
hypervisor snapshot, can cut the one path back in: before it, read
`references/remote-changes.md` for the dead-man guard and the places that name a gateway.

## Diagnose first

| Symptom                                                                   | Look at                                                  |
|---------------------------------------------------------------------------|----------------------------------------------------------|
| Reachable inside its subnet, dead beyond it, nothing logged anywhere      | a DHCP reservation with static ARP armed - `doctor`      |
| An address answers, but for hardware no reservation names                 | a reservation that outlived its device - `doctor`        |
| Two hosts on one reserved address, "Dynamic and static leases present"    | a reservation inside the DHCP pool - `doctor`            |
| A download or CDN times out after DNS resolves and the redirect is served | `snort check <host>`, then `snort why <ip>`              |
| `pkg` and system upgrades fail to resolve                                 | Tailscale Accept DNS - `doctor`, `references/box-dns.md` |
| "Another instance of pfSense-upgrade is running"                          | broken box DNS - `doctor`, `references/box-dns.md`       |
| A name resolves to the wrong address                                      | `dns list`                                               |
| An internal name has an A record, yet Alpine (musl) clients fail on it    | `NXDOMAIN` on AAAA - end of `references/box-dns.md`      |
| A public address answers, yet `ifconfig` shows it nowhere                 | a proxyarp virtual IP - `vip list`                       |
| A dummynet limiter is on a rule but shapes nothing                        | `references/limiters.md`                                 |
| A host should give way to others, with no fixed cap                       | the ALTQ section of `references/limiters.md`             |
| Every connection of every host drops at once while the line is full       | `gw_down_kill_states`, `references/remote-changes.md`    |
| A shaper is set, yet latency under load still rises                       | measure the line, `references/limiters.md`               |
| Installing pfSense CE in a VM, or replacing a bare-metal box by a VM      | `references/vm-install-and-migration.md`                 |
| Setting `queues=` (multiqueue) on a pfSense VM's NICs                     | `references/vm-install-and-migration.md`                 |
| DMZ, VPN or trunk traffic to the LAN capped near the internet line speed  | the ALTQ root section of `references/limiters.md`        |
| What changed between two `config.xml` copies (a snapshot, the live one)   | `references/comparing-configs.md`: never a plain `diff`  |
| Hosts got new addresses after a config restore onto a new box             | leases are not in `config.xml`: the same reference       |

**The first row is the one that gets missed.** Every instinct points at firewall rules, aliases,
policy routing and gateways, and none of them is it.

Ticking "ARP Table Static Entry" on a reservation pins ONE MAC to that address permanently. It
breaks whenever that is not the MAC currently using the address, which happens more ways than it
sounds: a device with several interfaces answering from the other one (a speaker with `eth0` and
`wlan0`, a managed switch, a laptop docked and undocked), hardware replaced, a NIC changed by a
firmware update. The firewall then sends to a MAC that no longer answers.

Traffic inside the subnet keeps working, because peers ARP each other directly on the wire and
never consult the firewall. Anything beyond the subnet has to traverse it, and dies. This fails at
layer 2, before a rule is ever evaluated, so no rule matched, no counter moved and no log line
exists. It stays broken until someone thinks to look at ARP.

Leave that box unticked unless you can name the single interface it belongs to.

## Verbs

Run `pfsense.py --help` and `pfsense.py <verb> --help` for the current flags.

| Verb                                                      | Answers                                               |
|-----------------------------------------------------------|-------------------------------------------------------|
| `doctor`                                                  | what is quietly wrong, live or from a snapshot file   |
| `info`                                                    | version, DHCP backend, resolver, interfaces, packages |
| `snapshot`                                                | save `/conf/config.xml` under a timestamped name      |
| `dhcp list` / `add` / `rename` / `rm` / `rm-static-arp`   | reservations, and the static-ARP fix                  |
| `dns list` / `add` / `rm`, `dns alias add` / `rm`         | unbound host overrides and their aliases              |
| `nat list` / `retarget`                                   | port forwards, and moving them to a new address       |
| `vip list` / `rm`                                         | virtual IPs, proxyarp ones included                   |
| `arp [--permanent]`                                       | the live ARP table                                    |
| `table list` / `show` / `test` / `del`                    | any pf table - snort2c, ISP aliases, bogons           |
| `rules [--counters] [--nat]`                              | the live ruleset, with per-rule counters              |
| `snort check` / `why` / `unblock` / `verify` / `fixsteps` | a Snort block and its durable fix                     |
| `snort suppress`                                          | write a suppression into a Snort suppress list        |

Every verb that changes the firewall is a dry run until `--apply`. The verbs that edit
`config.xml` (`dhcp add`, `rename`, `rm`, `rm-static-arp`; `dns add`, `rm`, `alias add`,
`alias rm`; `nat retarget`; `vip rm`; `snort suppress`) snapshot it first and abort if the
snapshot fails. `dhcp add --mac M --ip A --hostname H` refuses a MAC or address that is already
reserved and an address outside the interface's subnet (the interface is the one holding the
address, or `--interface lan`); `dhcp rename --mac M --hostname H` sets one reservation's
hostname. Both take a hostname as one label (letters, digits, inner hyphens), as the GUI does.
`table del` and `snort unblock` change LIVE pf state, which a `config.xml` snapshot neither
captures nor restores, so they take none - undo those by re-adding the entry.

With `--json` every verb prints `{ok, command, data, skipped}`, including on exit 2; `ok` means it
ran without error, so it stays true on a well-formed "no" (exit 1) such as `doctor` findings and
is false on exit 2.

A removal that removed nothing is a failed action, exit 2, not a "no": `dhcp rm`,
`dhcp rm-static-arp`, `dns rm`, `dns alias rm` or `vip rm` whose entry matched but whose write
changed nothing, and a
`table del` or `snort unblock` that leaves every requested address present - a single address
included. Only some of several addresses left present is a partial outcome: exit 1, naming them.

A snapshot is a whole `config.xml`, with password hashes, private keys and certificates in it, so
it is written to a private per-user state directory (`--snapshot-dir` to choose another). Writing
one into a git work tree is refused unless git ignores that folder and nothing in it is tracked
(git must ignore the snapshot FILE as well as the folder, so `configs/*` with a negation such as
`!configs/*.xml` is refused; the rule must come from a .gitignore in the checkout or the clone's
`.git/info/exclude`, never a per-user `core.excludesFile`; a force-added file in it makes it
tracked), or you pass `--allow-repo-snapshot`. The snapshot file itself is always written 0600. A
folder the tool creates is made private (0700); an existing one keeps its mode, and if the
FOLDER's mode lets others read it the tool warns "is readable by others" and writes anyway. On a
share whose modes the mount sets (SMB/CIFS), chmod cannot clear that warning: the share's own
permissions decide who can read the snapshot, so check those instead.

```bash
pfsense.py --host 192.0.2.1 --user admin --ssh "ssh -i /path/to/key" doctor
pfsense.py --fw home dns add --name nas.example.com --ip 192.0.2.10 --apply
pfsense.py --fw home --json dns list                  # every override, its aliases under it
pfsense.py doctor --config config-20260101.xml      # a saved snapshot, no network
```

Options of `pfsense.py` itself (`--fw`, `--host`, `--user`, `--ssh`, `--timeout`, `--json`) go
before the verb; after it they are refused as unrecognized arguments. `--apply`, `--snapshot-dir`
and `--allow-repo-snapshot` also go after a verb that changes something, but a read verb
(`snapshot` and every list verb) takes them only in front:
`pfsense.py --fw home --snapshot-dir /srv/backups snapshot`.

`--fw <name>` reads a target from `~/.config/bitranox/pfsense.ini`; there is deliberately no
default host, because the wrong firewall is one careless run away.

```ini
[home]
host = 192.0.2.1
user = admin
ssh = ssh -i /path/to/key -o BatchMode=yes
```

## Traps

**Never merge the streams.** The ssh client's post-quantum warning is on stderr. `2>&1 | grep -v`
is not the fix, it is the damage: it splices client diagnostics into whatever the parser reads,
then filters some of them back out. Keep them apart and there is nothing to filter.

**The console shell is tcsh, not sh.** A root shell on the box (console option 8, or one typed over
a VNC console) rejects sh habits: `2>&1` fails `Ambiguous output redirect` (send both streams to a
file with `>& file`, or pipe both with `|&`), the exit code is `$status`, a `\"` inside double
quotes fails (put anything holding a double quote in single quotes), and an unquoted `[x]` pattern
is globbed and fails `No match` (quote it). `pfsense.py` sends only `php` with its script on stdin,
which any shell runs alike; a command line you write for `ssh <box> '...'` runs in the remote user's
login shell, so read it first (`ssh <box> 'echo $SHELL'`) before using sh syntax there.

**An empty tag means enabled.** `<enable></enable>` reads back as `""`, so
`if (config_get_path("unbound/enable"))` is false for a running resolver. Compare against `null`.

**Host overrides live at `unbound/hosts`.** The GUI calls them Host Overrides, and
`unbound/hostoverride` returns an empty list rather than an error, so the mistake looks like
"there are none".

**Check the DHCP backend before reloading it.** 2.8 can run ISC dhcpd or Kea, and they need
different service calls. `info` reports which.

**`snort2c` exists even with no Snort installed**, so an empty table means nothing is blocked, not
that Snort is watching. `info` lists the packages.

**A `pkg` upgrade of a base component does not restart it.** `pkg-static upgrade` of unbound or
openvpn replaces the binary on disk while the running daemon keeps executing the old one: pkg runs
no pfSense service hook for base components (observed: only `pfSense-pkg-*` packages resync), so
"upgraded" in its output does not mean the fix is active. Restart the service the pfSense way,
`pfSsh.php playback svc restart unbound` (a playback script, never interactive `pfSsh.php` on
stdin, which can hang), then confirm the daemon started after the upgrade
(`ps -axo lstart,command | grep '[u]nbound'`) and that `drill @127.0.0.1 example.com` still
resolves. The unbound restart interrupts DNS for every LAN
client for a moment. A daemon with no running process picks up the new binary at its next start.

**Run `pfSsh.php` as `playback <script>`, never with PHP piped to its stdin.** It does not exit on
EOF: the call hangs until the command timeout and leaves `pfSsh.php` processes behind. By then
`write_config()` and the reconfigure may already have run, so the timeout says nothing about
whether the change applied; read the state back. Feeding a script to the `php` CLI on stdin, as
`pfsense.py` does, exits normally. A script file of your own takes its arguments after its path,
`php /tmp/x.php --apply`; written as `php -f /tmp/x.php --apply`, the `--apply` goes to the `php`
CLI, which prints its usage and exits 1 without running the script, so nothing is written.

**Start a daemon from an ssh session detached.** A playback or `php` script run over ssh that
starts daemons (`setup_gateways_monitor()`, `svc start dpinger`) has hung until the command
timeout, and the dpinger processes it started were gone once the session ended: no gateway
monitoring for minutes. Detach the call (`daemon -f -o <log> <command>`, a script of your own as
`daemon -f -o <log> php /tmp/x.php --apply`) and then check on the box that the daemons run:

```sh
daemon -f -o /tmp/svc.log pfSsh.php playback svc start dpinger
pgrep -x dpinger
```

**After `services_unbound_configure()`, restart unbound and check that it answers.** It has left
unbound stopped (observed: `unbound-checkconf` clean, every lookup timing out, and running the
reconfigure again did not bring it back). `dns add` and `dns rm` with `--apply` do this
themselves: after the write they restart unbound and resolve a name through `127.0.0.1` (the added
name; after a removal, an override that remains, else `localhost.`), and when unbound does not
answer they exit 2 saying the change is already in `config.xml`, so repair the resolver rather than
retry the edit. After a hand edit or any other call of the reconfigure, do it yourself: run
`pfSsh.php playback svc restart unbound`, then resolve a name on the box
(`host <name> 127.0.0.1`) and from another host, with a timeout. Reach the firewall by IP for
this: once unbound is down, its own name does not resolve either.

**A reservation's DNS name moves only when unbound is rewritten.** With "Register DHCP static
mappings" on in the DNS Resolver (`unbound/regdhcpstatic`), unbound answers each reservation's
hostname from `/var/unbound/host_entries.conf`, which only `services_unbound_configure()` rewrites;
a reservation removed, renamed or moved without it keeps answering with its old name and address.
`dhcp add`, `dhcp rename` and `dhcp rm` with `--apply` run that reconfigure when the option is on,
then restart unbound and resolve `localhost.` as above; resolve the reservation's own name
yourself (`host <hostname>.<domain> 127.0.0.1`). Dynamic leases take another path: with
"Register DHCP leases" (`unbound/regdhcp`), the `dhcpleases` daemon writes them to
`/var/unbound/dhcpleases_entries.conf`, and it keeps a freed dynamic entry there until dhcpd
restarts. So a name can still resolve to a dynamic address its host no longer holds (a host that
moved to a reservation, or was retired): read that file for the old address, and if it is still
there, restart the DHCP service (Status > Services) and read it again.

**A `php -f` script that calls `filter_configure_sync()` itself can die after `write_config()`.**
Observed on pfSense 2.8.1: the call fatal-errors on an undefined `filter_generate_dummynet_rules()`
(`filter.inc` line 380) unless the script also includes `shaper.inc`, which the GUI loads and a
bare script does not. By then `config.xml` already holds the change while pf and unbound still run
the old rules, and pfSense mails a PHP crash report. Do not reload from inside the script: after
`write_config()`, run `/etc/rc.filter_configure_sync` and `pfSsh.php playback svc restart unbound`
as separate commands, then read the live state back (`rules`, `rules --nat`,
`/var/unbound/host_entries.conf`) rather than trusting the script's exit.

## Retiring a host

A host reachable from outside leaves objects in up to six places: Resolver overrides and their
aliases, DNS Forwarder copies, a DHCP reservation, port forwards, pass rules and a public virtual
IP. Build the whole list from a `snapshot` before asking to retire it and put it in the question;
`references/retiring-a-host.md` has the inventory, the verb for each kind and the checks after.
It also covers moving a site to another host (`nat retarget`, `dns alias`). Two rules decide what
goes on the list:

- Addresses get reused. Remove an object found by IP only when its name or description also
  names the retiree; an override or reservation for the host that holds the address now stays.
- A proxyarp virtual IP is on no interface, so `ifconfig` never shows it; `choparp` answers for
  it. Inventory VIPs from `config.xml` (`virtualip/vip`, or `vip list`), never from `ifconfig`.

## Not covered here

pfBlockerNG, certificate and acme renewal, and traffic shaping in general are inspection-shaped
and change between releases. Drive them from the GUI or `pfSsh.php playback`, and take a
`snapshot` first. The shaping this skill does cover is a dummynet limiter, a low-priority ALTQ
queue and the root of a LAN-side ALTQ tree: read `references/limiters.md` before attaching or
setting any of them, or when a limiter is on a rule but shapes nothing.

If you edited `config.xml` out of band rather than through the config API, the running config is
stale until `rm -f /tmp/config.cache && /etc/rc.filter_configure_sync`. That reloads the filter
only, not the DNS Resolver or DHCP: also run `services_unbound_configure()` (then restart unbound
and check it answers, see Traps) and the DHCP backend's own call (`services_dhcpd_configure()`
for ISC, `services_kea_configure()` for Kea). Edit the raw file with an XML parser, never sed (see
`bitranox:files-edit-xml`). Going through the API instead avoids all of this.

## Common mistakes

- Deleting an entry by its position in a listing. Every later position shifts, so the next delete
  from the same listing hits the wrong row and still exits 0. Select by MAC or by name.
- Reading ARP absence as "the device is gone". ARP is a cache that expires after minutes of
  silence, and a fixed-address reservation leaves no DHCP lease either, so neither source can
  prove absence. ARP is good for positive evidence only.
- Clearing `snort2c` and calling it fixed. The rule re-adds the address on the next packet. The
  fix that sticks has three parts, which `snort fixsteps` prints for the case at hand: suppress the
  rule that fired (`snort suppress`), add the range as a LITERAL entry in the Snort pass list (a
  firewall alias there is a no-op), and `snort unblock --apply` what is already blocked; then
  resync Snort and run `snort verify`. Read `references/snort.md` before writing the suppression:
  a rule is `GID:SID`, never a bare SID, and a suppression scoped to an address covers only it.
