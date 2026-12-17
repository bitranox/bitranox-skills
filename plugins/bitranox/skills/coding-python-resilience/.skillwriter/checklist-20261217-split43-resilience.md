# Review: coding-python-resilience (plan 43, resilience family)

Change: new skill: the Python calls for the rules in coding-resilience, the Python detail of the
timeout cap, and the two asyncio shutdowns that hang.

- Decisions: d-20261217-436f9889, d-20261217-3130b7db, d-20261217-493b38fd, d-20261217-b0e64906, d-20261217-75f3d8d2, d-20261217-97335fe0, d-20261217-85a9197a
- [x] Step 0b: no ledger yet (new skill).
- [x] RED test: `test_resilience_skill_family_text.py` on the base text: 24 failed, 14 passed. With
      the new text: 38 passed.
- [x] RED probe (opus and haiku, base excerpt): both find the swallowed cancel and the wrong cap. On
      "at which call does a socket timeout of 3000000 s raise on Windows" both repeat the base
      text's wrong claim that `settimeout()` accepts it and a later call fails.
- [x] GREEN probe (opus and haiku, router and companion): both find the swallowed cancel, quote
      "Wait for a task you cancelled with `asyncio.wait({task}, timeout=...)`", reject
      `threading.TIMEOUT_MAX`, and name `settimeout()`, `socket.setdefaulttimeout()` and
      `create_connection(timeout=...)` as the calls that raise.
- [x] Nothing the RED arm found is missing from GREEN.
- [x] Second probe on the three sentences reworded after GREEN: both answer all four questions with
      the deciding sentence quoted. One pronoun ("It") became "`wait_for`" after that probe, as opus
      asked.
- [x] Routing probe (asyncio service killed at every stop; `--timeout` passed to a socket): opus
      and haiku load both skills of the family for both tasks, haiku the router as "secondary". A
      slow list loop loads neither.
- [x] Measured, with controls: the Windows limit on CPython 3.10 to 3.15 (2147483 accepted, 2147484
      refused at the call); both asyncio hangs, both remedies and the bound by `asyncio.wait` on
      3.11 to 3.15; the `tenacity` default; the surviving grandchild; the documented check refuses
      every value in its own test list and accepts the cap.
- [x] On-invoke size: about 2.6k tokens. Body under 7,100 characters, description 608.
- [x] ASCII only; no private names.

Two statements of the old text are corrected, not moved:

- It said `settimeout()` accepts a value over the cap on Windows and only the use fails. The call
  itself raises.
- It said to bound the stop path with `asyncio.timeout(...)`. That does not bound the first of the
  two hangs, because it cancels through the task that swallows the cancel.

Gaps the probes reported, each declined:

- The code for the re-raise variant and cancelling the child after `asyncio.wait({child})`: the
  excerpt cut the code block, which holds both (`task.cancelling()`, `finally: child.cancel()`).
- The lower bound of a timeout (0, negative, `bool`): what is allowed belongs to the field.
- What the process does after `stop()` reports a task as still pending. Not measured, so not stated.
