# Review: coding-python-use-modern-libraries (plan 43, two shared rules move out)

Change: the vetting sentence and the bullet on library APIs named in a brief move to
coding-use-modern-libraries. The skill opens by telling the reader to load that router, and its
description ends with it.

- Decisions: none - neither moved rule had an entry here; the router's ledger holds them (see the coding-use-modern-libraries checklist of the same name)
- [x] Step 0b: ledger read; no rejected entry is touched, and no anchor is in the moved text.
- [x] RED test: 6 failed, 61 passed over the library and resilience family tests; 67 pass with the
      new text.
- [x] Loss check: 10 of 281 base lines are gone. Eight are the reflowed "Adding an entry" paragraph,
      two the last lines of the moved bullet; every rule in them is in the router or still here.
- [x] RED and GREEN probes: in the router's checklist of the same date.
- [x] Routing probe (opus and haiku): both load this skill for a YAML library pick and for a Python
      brief that names httpx2 calls.
- [x] On-invoke size: about 9.1k tokens before and after. Body 25,096 to 24,919 characters,
      description 588 to 581.
- [x] The added lines are ASCII only; no private names.
