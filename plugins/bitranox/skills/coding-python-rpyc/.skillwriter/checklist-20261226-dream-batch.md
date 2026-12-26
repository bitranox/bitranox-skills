# coding-python-rpyc: 5.x against 6.x

Rules added: rpyc 5.x and 6.x do not talk to each other, with both error texts; one major on both
ends; check a connection by `conn.root`.

Executed before GREEN:
- Client 6.0.2 against server 5.3.1 and client 5.3.1 against server 6.0.2: `connect()` returned and
  `conn.root` raised the two quoted errors. The same major on both ends worked.

Gaps declined:
- Compatibility of different 5.x minors: not measured; `install.md` already advises against mixing.
- Which end to move, and handling of a failed check: the application decides.

- [x] Step 0b: `skill_decisions.py show` run for the skill; no rejected or removed decision is
      reversed and every live anchor is still in the text (`skill_decisions.py check`: 0 findings).
- [x] RED: text check of the pre-edit text (`git show HEAD:<path>`): "invalid message type" and "not
      enough values" have zero hits. A behavioural RED cannot fail honestly on a machine whose
      memory store teaches the same lesson, so the text check replaces it.
- [x] GREEN: quote-back with application questions on `opus` (effort medium), the added text pasted
      inline, ending in a `Skill gaps` section; the same kind of probe ran again on the text changed
      because of a gap.
- [x] Every gap is closed in the text or declined above.
- [x] Width, fence, backtick and non-ASCII checks over the added lines printed nothing.
- [x] Both error texts and the behaviour of `connect()` were run, as listed above. A rule against
      `ping()` was left out: it works between equal majors.
- [x] No session narrative, private name, host or path, and no version history in the added lines.

- [x] Decisions: none - the skill has no ledger entry on versions and no alternative was weighed
- [x] Weak tier: the same text on `haiku`, text only, 14 questions over the changed text of this
      group, 14 answered as the text says, each with a quote found in the text. Gaps it named are
      limits the text states or choices left to the reader; none asked for a change.
