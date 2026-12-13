# Review: engineering practices around the layers (systemprompt fold)

Change: new section "Engineering practices around the layers" with the language-neutral rules of
the retired core prompt that no other skill carried, and a Testing Strategy line adding
property-based and golden-file tests.

- Decisions: d-20261211-1b9e40cb, d-20261211-0c55bbf8, d-20261211-117a49ee, d-20261211-65bd8ce3, d-20261211-420380b8, d-20261211-72a903da, d-20261211-515c0d4c, d-20261211-bee01785, d-20261211-ad19f982, d-20261211-5c474951, d-20261211-7ec88a54, d-20261211-dff26ee4
- [x] Step 0b: the two existing rules (router family, other languages by role) keep their anchors.
- [x] RED test: `test_clean_architecture_engineering_practices_text.py` fails on 12.7.1 (12
      failed); the family test's new ROUTER_SECTIONS entry fails on 12.7.1.
- [x] RED probe (12.7.1 text, opus and haiku): asked about a port plus strategy registry for one
      payment provider, neither found a rule on the registry.
- [x] GREEN probe 1 (edited text): both answered "no port, no registry" from the
      extension-point bullet; opus reported it conflicting with "Invert dependencies with a
      port". Gap closed: the bullet now limits itself to a strategy, plugin hook or registry
      that chooses between implementations, and says a port that keeps an outer dependency out
      of the inner layers is required regardless.
- [x] GREEN probe 2 (revised text, opus and haiku, plus "use case calls the SDK directly"): both
      answered port yes, registry no, quoting both sentences.
- [x] Gaps declined: "domain or application layer for the port" (Core Patterns owns it),
      "what counts as scheduled", "is a mature SDK a stable dependency" (the bullet names a
      provider SDK).
- [x] On-invoke size ~9k before, ~9.9k after; every new anchor starts under body character
      17,800 and MUST_HOLD sections still start inside 19,700.
