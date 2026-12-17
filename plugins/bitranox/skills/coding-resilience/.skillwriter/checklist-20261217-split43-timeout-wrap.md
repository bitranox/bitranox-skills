# Review: coding-resilience (plan 43, the reason for one timeout cap)

Change: the reason for the portable cap of 2147483 s said only that CPython accepts on Linux what it
refuses on Windows. It now says that a value past the signed 32-bit millisecond count can be refused
on one platform and silently turned into a much SHORTER wait on another.

- Decisions: d-20261217-7a9f8451
- [x] Step 0b: ledger read; d-20261217-7a9f8451 supersedes d-20261217-d17af0b5 with the corrected
      why and evidence and keeps its anchor. The description is unchanged.
- [x] RED test: `test_the_router_says_the_cap_turns_into_a_shorter_wait_on_another_platform` failed
      on 69e412c8's text and passes now; the family file passes 55 of 55.
- [x] Evidence, Windows, CPython 3.10.11, 3.10.22, 3.11.18, 3.12.13, 3.13.15, 3.14.6 and 3.15.2:
      `settimeout(2147484)`, `setdefaulttimeout` and `create_connection(timeout=)` raise
      `OverflowError` at the call; 2147483 is accepted.
- [x] Evidence, Linux: CPython 3.10.22 and 3.11.18 accept `settimeout(4294968)` and time out after
      0.70 s (4294968000 ms modulo `2**32` is 704 ms); 3.12.16 and 3.14.11 wait and read the data;
      2147483 and 2147484 waited correctly on all four.
- [x] On-invoke size: about 4.6k tokens before and after. Body 12,642 to 12,636 characters.
- [x] The router names no Python call (`test_the_router_names_no_language_call` passes).
- [x] ASCII only; no private names, no host names.

Probes: none run for this correction; it changes the stated reason, not the rule or its route, and
is covered by the text test above.
