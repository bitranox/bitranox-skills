# The firewall's own DNS: Tailscale Accept DNS and a stuck pfSense-upgrade

Read from SKILL.md's Diagnose table: both show as public names that do not resolve on the box
itself while LAN clients notice nothing. `doctor` reports both.

## Tailscale's Accept DNS has to be turned off twice

With it on, `tailscaled` points
`/etc/resolv.conf` at `100.100.100.100`, so the box stops resolving public names while LAN clients,
which query unbound directly, notice nothing. Set `installedpackages/tailscale/config/0/acceptdns`
to an empty value rather than deleting the element (observed: the package reads a missing one as
on), and save the package settings so it resyncs. The resync does not re-apply the flag to a node
that is already connected, so also run `tailscale set --accept-dns=false`. Verify:
`/etc/resolv.conf` lists `127.0.0.1` first, `tailscale debug prefs` shows `CorpDNS` false, a public
name resolves on the box, and `pfSense-upgrade -c` reports up to date. An unbound domain override
that forwards the tailnet's domain to `100.100.100.100` is no substitute: on FreeBSD/pfSense
quad-100 is reported not to answer, so verify that on the node first (see `bitranox:net-tailscale`).

## "Another instance of pfSense-upgrade is running" is usually a DNS symptom

The background
package-metadata job runs `pfSense-upgrade`, hangs on a repository it cannot resolve while holding
the upgrade lock, and every later check then reports another instance. Fix the box's DNS first
(`doctor`). Remove a lock only once the box resolves public names and no `pfSense-upgrade` process
is still running (`ps -ax | grep '[p]fSense-upgrade'`).
