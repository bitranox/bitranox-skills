# Review: coding-python-resilience (plan 43, the timeout cap on Linux)

Change: "On Linux both limits are about 9.2e9 s, so Linux CI never sees it" was false for CPython
3.10 and 3.11. It now says those versions accept a value past the 32-bit millisecond count and wrap
it into a much shorter wait, while 3.12 and 3.14 waited the full time (3.13 and 3.15 not measured on Linux). The last test bullet no longer
says to test the cap on Windows only: it asserts the skill's own check refuses the cap + 1 on every
platform, because the platforms fail in different ways.

- Decisions: d-20261217-8e1491cf
- [x] Step 0b: ledger read; d-20261217-8e1491cf supersedes d-20261217-493b38fd with the corrected
      why and evidence and keeps its anchor. The description is unchanged.
- [x] RED test: `test_resilience_skill_family_text.py`, two new tests for this skill (with one for
      the router): on 69e412c8's text 3 failed and the 12 router rule tests in the same run passed;
      55 pass with the new text.
- [x] Windows, CPython 3.10.11, 3.10.22, 3.11.18, 3.12.13, 3.13.15, 3.14.6 and 3.15.2:
      `settimeout(2147484)`, `socket.setdefaulttimeout(2147484)` and
      `create_connection(timeout=2147484)` raise `OverflowError: timeout doesn't fit into C timeval`
      at the call; 2147483 is accepted.
- [x] Linux, a socketpair with data arriving after 3 s, `recv(1)` under each timeout:
      CPython 3.10.22 and 3.11.18 accept `settimeout(4294968)` and raise `TimeoutError` after
      0.70 s (4294968000 ms modulo `2**32` is 704 ms); 3.12.16 and 3.14.11 wait and read the data.
      0.5 s timed out after 0.5 s, and 2147483 and 2147484 waited and read the data, on all four.
      3.13 was not measured on Linux, and no claim is made about 2147484 timing out early.
- [x] On-invoke size: about 2.6k tokens before, 2.7k after. Body about 7,040 to 7,333 characters.
- [x] ASCII only; no private names, no host names.

Probes: none run for this correction; the change is a fact and a test instruction, covered by the
text tests above.
