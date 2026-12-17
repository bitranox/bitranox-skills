# Review: coding-rust-resilience (plan 43, resilience family)

Change: new skill: what a tokio timeout stops and what runs on, how to stop it, and what the
reqwest timeouts and their defaults bound.

- Decisions: d-20261217-6a772f98, d-20261217-f0d2c0c4, d-20261217-bcbd9e43, d-20261217-1b42a5a3, d-20261217-790a20e4, d-20261217-b518fe39, d-20261217-5dd4c492, d-20261217-170a1ccf
- [x] Step 0b: no ledger yet (new skill).
- [x] RED test: `test_resilience_skill_family_text.py`, extended to the Rust companion: 13 failed, 38
      passed. With the new text it and `test_rust_skill_family_text.py` pass (70 passed).
- [x] RED probe (router text alone; a timeout on a spawned task, `abort()` on a `spawn_blocking`
      closure, the two reqwest defaults, a long download; opus and haiku): both answer the four
      questions correctly from their own knowledge, and opus gives quote NONE for the
      Rust mechanisms (the dropped handle, `abort()`, the two defaults). haiku calls itself
      "about 80 percent sure" of `read_timeout`.
- [x] GREEN probe (this skill; same questions, opus and haiku): both decide all four from the text,
      with "leaves the task running", "cannot be cancelled", "still waiting after 45 seconds" and
      "bounds each silence" quoted. The gain is a quotable rule, not a new answer.
- [x] Nothing the RED arm found is missing from GREEN.
- [x] Routing probe, opus and haiku: a hanging reqwest call and a tool that does not exit while a
      disk scan runs load this skill and the router; a slow CPU-bound parser loads
      `coding-rust-performance-review` alone; a Python retry loads the Python companion.
- [x] Every statement ran on tokio 1.54.2 and reqwest 0.13.5 (rustc 1.95.0, Linux), with a control
      for each. Both code blocks ran in both arms. The first form of the stop-flag block awaited
      the handle after a scan that had finished in time, which panics; the `match` form does not.
- [x] On-invoke size: about 1.8k tokens. Body 4,999 characters, description 570.
- [x] ASCII only; no private names.

Gaps the probes reported, each declined:

- No durations are given. The right numbers depend on the call.
- A step that blocks for long makes the second await as long. The code comment says the await
  returns after the step that was running.
- `shutdown_timeout` needs a `Runtime` of one's own, which `#[tokio::main]` does not give. The
  compiler stops a reader there, so nothing goes wrong silently.
- The async client's wait is stated as "still waiting after 45 seconds", without an end. That is
  what was measured.
- Retry crates, `JoinSet` and `kill_on_drop`: outside the agreed content (see the ledger).
