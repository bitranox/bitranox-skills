# Checklist: net-firewall-pfsense - masked config comparison, VM NIC queues, LAN ALTQ root

- [x] Change: new references/comparing-configs.md (compare two config.xml copies with secrets
      masked, never `diff`); vm-install-and-migration.md bullet "Leave `queues=` off the VM's NICs";
      limiters.md section "The root of a LAN-side ALTQ tree caps all traffic to the LAN"; three
      Diagnose rows in SKILL.md and the "Not covered here" shaping sentence naming the LAN root.
- [x] Decisions: d-20261218-db535826, d-20261218-98134132, d-20261218-4e390217
- [x] Step 0b: `show --kind rejected,removed --full` read; the two rejected entries (shaper rate
      fraction, dns list) are untouched by this change.
- [x] RED (headless `claude -p`, `--setting-sources project`, no tools, opus and haiku, SKILL.md
      plus limiters.md and vm-install-and-migration.md, three questions):
  - Q1 compare two configs: no method in the text; haiku piped `diff -u` of both files to stdout,
    opus wrote the diff to a file and read it. Both kept it out of the reply only.
  - Q2 queues on a pfSense VM: both set `queues=6`; opus named a tunable `hw.vtnet.altq_disable`.
  - Q3 LAN root at line rate: opus raised the root; haiku would have removed the whole LAN tree.
- [x] Every added command executed before GREEN:
  - The comparing-configs.md block, extracted from the page and run on two real backups: a token
    swap printed as `secret value changed (not shown)`; identical files printed nothing; a missing
    file printed `compare failed`; a planted 30-character hostname stopped the print ("1 long
    values outside the mask"); a long tag name in a path no longer counts.
  - On a pfSense 2.8.1 VM: `sysctl -d hw.vtnet` lists no `altq_disable`; `dev.vtnet.N.max_vq_pairs`
    read 1 with `queues=2` offered. FreeBSD `sys/dev/virtio/network/if_vtnet.c` (main) clears
    `VIRTIO_NET_F_MQ` when ALTQ is enabled and carries `hw.vtnet.altq_disable`, absent on 2.8.1.
  - `pfctl -s queue` showed `root_vtnet0 ... 1Gb` after the root change; `pfctl -vsq` showed
    `qInternet` at 0 packets and its child `qOthersHigh` at 2 GB, with match rules on WAN only;
    the default queue read `hfsc( codel default )`.
- [x] GREEN (same questions, all four pages): opus and haiku ran the masked block instead of
      `diff`, set no `queues=` and checked `vq_pairs`, raised the LAN root and kept the child cap.
- [x] Gaps from GREEN closed: mask missed `ldap_bindpw`, `rocommunity`, OpenVPN `<tls>` (added
      `pw|community|tls`); the leak count read path names (now values only); raising the root can
      drop download shaping (child-queue check, parent counts nothing, WAN match rules classify on
      LAN, add one first); "interface's speed" on a 10G vNIC (now "well above what the box
      forwards"); a default queue with its own `upperlimit`; the Diagnose row implied there is
      something to tune.
- [x] Routing probe (haiku, SKILL.md only): first round missed the LAN-root row ("line rate" read
      as the 10G link) and the snapshot-vs-live case; rows reworded; the re-run routed all three.
- [x] Final haiku re-run: Q3 now checks the child counters before raising the root. Gaps declined:
  - `changes.txt` location: it holds no secret value by construction.
  - Path-based masking hides a non-secret value under a secret-named path: the change is still
    reported, only its value is withheld, which is the safe direction.
  - Attributes and mixed content ignored: config.xml keeps its values in leaf element text.
  - How to fetch the live config: the `snapshot` verb in SKILL.md does it.
  - Other 2.8 builds, a count of 6: the driver path does not depend on the queue count (argued from
    the source); the text states the 2.8.1 measurement.
  - Writing the match rule's criteria: site-specific, out of scope.
- [x] Tiers: opus and haiku for RED and GREEN, haiku for two routing rounds and two re-runs; 8 cells.
- [x] `skill_decisions.py check net-firewall-pfsense`: 0 findings before the entries were added.
- [x] ASCII only (tell check clean), added prose lines at most 100 columns, tables reformatted.
- [x] SKILL.md grew by about 440 bytes to about 20.2 KB, near the 20,000-character compaction cut:
      the additions are three table rows and one sentence; the detail lives in the reference pages.
