# Retiring or moving a host: the inventory, the removals and the cutover verbs

Read from SKILL.md's "Retiring a host", which states the two rules that decide what goes on
the list. Observed on pfSense 2.8.1.

## Build the inventory

Take a `snapshot` and parse it with an XML parser for the host's IP AND its names, grouped by
parent path; a plain grep also hits harmless `<username>admin@<ip></username>` audit strings.
Expect:

- `unbound/hosts`: Resolver overrides, often with aliases for public names. An alias that another
  override also claims can be missing from `/var/unbound/host_entries.conf`, so read that file for
  the names an override really answers.
- `dnsmasq/hosts`: DNS Forwarder copies, inert while the Forwarder is off but still there.
- `dhcpd/<interface>/staticmap`: a DHCP reservation for the host's MAC and IP, removed with
  `dhcp rm`.
- `nat/rule`: port forwards, disabled ones included.
- `filter/rule`: pass rules. A forward whose `associated-rule-id` is empty has no linked rule, so
  any pass rule for it is a separate rule that deleting the forward leaves active. Find those by
  destination.
- `virtualip/vip`: the host's public address, usually mode `proxyarp` on WAN. A proxyarp VIP is
  not configured on the interface, so `ifconfig` shows nothing for it; the `choparp` process
  answers ARP for it (`ps -axwwo command | grep '[c]hoparp'` lists each address per interface).
  `vip list` reads the VIPs from the config.

`dns list` shows each override's aliases under it, so it covers every name an override carries;
a name unbound answers from DHCP registration is no override and is not in it. To check one name
completely, also read `/var/unbound/host_entries.conf` for what unbound
really answers and resolve the name on the box (`host <name> 127.0.0.1`).

## Whose address is it now?

Before treating a hit on the retiree's IP as its leftover, check whether a live host holds that
address now: it answers (ping, then its ARP entry), or a Resolver override or DHCP reservation
names it under another name. An override, reservation or forward that names the current holder
stays; put the hits for both hosts in the question, saying which host each belongs to, rather
than claiming the config names the address nowhere else.

## Remove by content

Remove by content (host and IP, target, destination), never by position. The verbs:

| Object                                | Verb                          |
|---------------------------------------|-------------------------------|
| Resolver override                     | `dns rm --name <fqdn>`        |
| one alias of an override              | `dns alias rm --alias <fqdn>` |
| DHCP reservation                      | `dhcp rm --mac <mac>`         |
| virtual IP                            | `vip rm --address <ip>`       |
| port forward that moves to a new host | `nat retarget ... --to <ip>`  |

No verb removes a Forwarder entry, a port forward or a pass rule, so do those in the GUI or in a
`pfSsh.php playback` script that rebuilds each list by content. The verbs reload what they
change; after a playback script, reload with `/etc/rc.filter_configure_sync` and
`pfSsh.php playback svc restart unbound`. Read `/var/unbound/host_entries.conf` over ssh. Verify
that `rules`, `rules --nat` and `host_entries.conf` name the IP nowhere and that the remaining
sites still answer. Public DNS records at the registrar sit outside the firewall.

`vip rm` does what the GUI's delete does (`deleteVIP()` in
`/usr/local/pfSense/include/www/firewall_virtual_ip.inc`). It refuses, before any snapshot or write,
while a port forward (a disabled one included), an outbound NAT mapping, an OpenVPN server or
client, an IPsec phase 1 or a gateway still uses the address: retarget or remove that first. With
`--apply` it removes the VIP, restarts `choparp` detached for a proxyarp VIP, reloads the filter,
and checks that `choparp` no longer answers for the address and still answers for every other
proxyarp address on that interface; for another mode it checks the interface no longer carries it. A
failed check exits 2.

## Moving a site to another host

A cutover changes the target of the site's port forwards and the names its overrides carry.

`nat retarget --to <ip>` points port forwards at a new address. Select them with `--descr` (the
whole description), `--dest` (the address the forward listens on, or a network name such as `wanip`;
not its current target) and `--port` (as stored, `443` or `80-81`), at least one of the three; given
together, a forward must match all of them. `nat list` shows each forward's fields. The selection
must match exactly `--expect` forwards (default 1), so a selection that grew or shrank is refused,
not half applied. A pass rule the forward links (`associated-rule-id`) moves with it. A separate
pass rule is left alone, because it may serve other forwards: the verb lists the separate rules
naming the old and the new address and warns when none names the new one, so add or edit that rule
yourself. With `--apply` it reloads the filter and checks that `pfctl -sn` redirects to the new
address, exit 2 when it does not.

`dns alias add --name <override> --alias <fqdn>` and
`dns alias rm --alias <fqdn> [--name <override>]` edit an override's aliases; `rm` needs `--name`
only when several overrides carry the alias. An alias that leaves may be another host's own name: an
old host name kept as an alias of the site that replaced it stops resolving with it. Before removing
an alias, check whether that name must keep answering for another host; if so, give that host its
own override with `dns add` first. Both verbs restart unbound and resolve a name afterwards, as
`dns add` and `dns rm` do.
