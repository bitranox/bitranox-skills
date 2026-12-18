# Comparing two config.xml snapshots without printing their secrets

Part of `bitranox:net-firewall-pfsense` (see SKILL.md). Use it to answer "what changed since
yesterday", or to check what a change wrote, by comparing a saved snapshot with a fresh one.

**Never run `diff` on the two files, not even to read the result yourself.** Whatever a command
prints is in the session transcript, and a diff of two `config.xml` files prints every changed
secret in full, the old value and the new one: an API token swapped in an ACME DNS setting, a
password hash, a VPN key. Keeping the diff out of your reply does not help once it has been printed.

Compare the values in Python and print each changed secret as a fact, never as a value. The script
walks both files, compares every leaf element and writes one line per difference to `changes.txt`;
the block prints that file only when no long string is left in a value outside the masked lines:

```bash
if python3 -I - old.xml new.xml > changes.txt <<'PY'
import re, sys, xml.etree.ElementTree as ET

# A tag naming a secret: its value is compared but never printed.
SECRET = re.compile(r"pass|pw|key|token|secret|hash|prv|crt|psk|auth|community|tls", re.I)

def leaves(path):
    out, root = {}, ET.parse(path).getroot()
    def walk(el, p):
        kids = list(el)
        if not kids:
            out[p] = (el.tag, (el.text or "").strip())
        seen = {}
        for k in kids:
            i = seen[k.tag] = seen.get(k.tag, 0) + 1
            walk(k, f"{p}/{k.tag}[{i}]")
    walk(root, "")
    return out

old, new = leaves(sys.argv[1]), leaves(sys.argv[2])
for p in sorted(old.keys() | new.keys()):
    a, b = old.get(p), new.get(p)
    if a == b:
        continue
    tag = (a or b)[0]
    if SECRET.search(tag) or SECRET.search(p):
        print(f"{p}: secret value changed (not shown)")
    else:
        print(f"{p}: {a[1] if a else '(absent)'!r} -> {b[1] if b else '(absent)'!r}")
PY
then
  n=$(grep -v 'secret value changed' changes.txt | sed 's/^[^:]*: //' |
    grep -cE '[A-Za-z0-9+/=_-]{20,}')
  if [ "$n" -eq 0 ]; then cat changes.txt; else echo "$n long values outside the mask"; fi
else
  echo "compare failed: changes.txt is no result"
fi
```

- A swapped ACME token reads
  `/installedpackages[1]/acme[1]/.../dns_hetznerhetzner_token[1]: secret value changed (not shown)`.
- Identical files print nothing; a missing or unparsable file prints `compare failed`.
- `/revision[1]/time[1]` changes on every save; `revision/description` names what wrote the change.
- Siblings are numbered by position (`rule[12]`), so a rule inserted near the top shifts every rule
  after it: read such a block as one change, not dozens.
- The mask goes by element name only (`ldap_bindpw`, `rocommunity` and the OpenVPN `<tls>` key
  are why `pw`, `community` and `tls` are in it), which is why the block counts long values before
  it prints. A count above 0 is a secret under a tag the pattern misses, or a long harmless value:
  print only the paths of those lines,
  `grep -v 'secret value changed' changes.txt | grep -E '[A-Za-z0-9+/=_-]{20,}' | cut -d: -f1`,
  add a secret tag to `SECRET` and run again.
