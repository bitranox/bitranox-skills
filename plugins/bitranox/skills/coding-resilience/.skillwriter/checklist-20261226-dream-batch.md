# coding-resilience: readiness check

Rules added: readiness is an answered request, not a socket file and not a connect; how to test the
check.

Executed before GREEN:
- A unix socket file still existed after its server was gone, and a connect to it was refused.
- A bound and listening socket, unix and TCP, accepted a connect with nobody calling `accept()`; the
  request sent over it then timed out.

Gaps declined:
- Numbers for the timeout, the deadline and the pause: they depend on the service.
- Which status codes other than 503 mean "serving", and a protocol with no cheap request: the
  service defines them.
- An old instance that still answers during a redeploy: a question of identity, not of readiness.

- [x] Step 0b: `skill_decisions.py show` run for the skill; no rejected or removed decision is
      reversed and every live anchor is still in the text (`skill_decisions.py check`: 0 findings).
- [x] RED: text check of the pre-edit text (`git show HEAD:<path>`): "readiness", "socket file" and
      "ANSWERED request" have zero hits. A behavioural RED cannot fail honestly on a machine whose
      memory store teaches the same lesson, so the text check replaces it.
- [x] GREEN: quote-back with application questions on `opus` (effort medium), the added text pasted
      inline, ending in a `Skill gaps` section; the same kind of probe ran again on the text changed
      because of a gap.
- [x] Every gap is closed in the text or declined above.
- [x] Width, fence, backtick and non-ASCII checks over the added lines printed nothing.
- [x] The socket claims were run, as listed above.
- [x] No session narrative, private name, host or path, and no version history in the added lines.

- [x] Decisions: none - one added bullet; no listed decision is touched and no alternative was weighed
- [x] Weak tier: the same text on `haiku`, text only, 14 questions over the changed text of this
      group, 14 answered as the text says, each with a quote found in the text. Gaps it named are
      limits the text states or choices left to the reader; none asked for a change.
