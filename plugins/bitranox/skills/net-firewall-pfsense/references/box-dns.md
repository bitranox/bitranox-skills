# The firewall's own DNS, and testing a resolver change

Read from SKILL.md's Diagnose table. The first two sections show as public names that do not
resolve on the box itself while LAN clients notice nothing; `doctor` reports both. The last one is
about what LAN clients get.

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

## Testing a resolver change: compare the status, not `dig +short`

`dig +short` prints nothing for `NXDOMAIN` (the name does not exist) and for an empty `NOERROR` (the
name exists, without that record type). The difference breaks clients: some resolvers, musl's in
Alpine containers among them, take `NXDOMAIN` on the AAAA query as "no such host" although the A
record is there. Observed with `local-zone: "<domain>" typetransparent`, which passes the AAAA query
of a name that has only a local A record upstream, where the name does not exist.

For every overridden name, query A, AAAA, TXT and MX before and after the change and compare the
status and the records:

```bash
for t in A AAAA TXT MX; do
  echo "== $t"; dig +noall +comments +answer @<resolver> <name> $t | grep -E 'status:|IN'
done
```

An internal-only name must answer `NOERROR` for every type. The zone type `transparent` gives that:
for a name with local data it answers a missing type itself with an empty `NOERROR`
(`unbound.conf` manual). For the same reason it hides every other public record (MX, TXT, AAAA, CAA)
of an overridden name that also exists outside: keep `transparent` and add those records as
`local-data` too. `typetransparent` would show them, but brings the `NXDOMAIN` back for the
internal-only names.
