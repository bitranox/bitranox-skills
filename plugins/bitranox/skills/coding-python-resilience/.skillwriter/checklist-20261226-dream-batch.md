# coding-python-resilience: dream batch of 2026-12-26

Rules added: a client error chain that ends in RequestError, one timeout covering a whole sendall, a
thread that outlives its timeout, Ctrl-C and a retrying worker.

Executed before GREEN:
- httpx2 2.18.2 against a loopback server: a broken gzip body raises `DecodingError`, not caught by
  `TransportError`, caught by `RequestError`.
- `sendall` of 600 KB at 200 KB/s with a 1 s timeout fails at 1.0 s; the same data in 1 KiB pieces
  passes.
- CPython 3.12 and 3.14: leaving the `with` pool, the interpreter exit and `asyncio.run()` each
  waited for the thread; a daemon thread did not. The 3.11 "no limit" was read in the asyncio
  source.
- Ctrl-C with `executor.map` against an Event plus a timed wait: 4.1 s against 1.1 s.
- NOT run here: the Windows `sendall(64 MB)` result. It is a recorded measurement on Python 3.13 and
  the text names that version.

Gaps closed:
- The exit still waits for attempts in flight; the pause between attempts is `event.wait(delay)`.

Gaps declined:
- Concrete retry pauses and timeout values, returning a value from a daemon thread, what a worker
  returns when the event is set: they depend on the program.

- [x] Step 0b: `skill_decisions.py show` run for the skill before the first edit; no rejected or
      removed decision is reversed, and `skill_decisions.py check` reports 0 findings afterwards.
- [x] RED: coverage check of the pre-edit text (`git show HEAD:<path>`): every added rule's key term
      has zero hits. No behavioural RED arm was run.
- [x] GREEN: application questions on `opus` (effort medium), the edited text pasted inline, ending
      in a `Skill gaps` list; every answer was correct.
- [x] Every gap is closed or declined above.
- [x] Passages changed because of a gap were probed again on `opus`; every answer was correct.
- [x] Width, fence, backtick and non-ASCII checks over the added lines printed nothing.
- [x] No session narrative, private name or history line was added; the grep for them over the added
      lines had no hit.

- [x] Decisions: none - reference facts were added; no rule was reversed and no alternative rejected
- [x] Weak tier: the same text on `haiku`, text only, 7 questions over the changed text of this
      group, 7 answered as the text says, each with a quote found in the text. Gaps it named are
      limits the text states or choices left to the reader; none asked for a change.
