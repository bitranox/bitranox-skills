# Review: coding-resilience (plan 43, the Rust route)

Change: the route table and the description name coding-rust-resilience. No rule is reworded.

- Decisions: none - a routing row for a new companion, no rule added or changed
- [x] Step 0b: five live rules, none touched; no rejected or removed entry.
- [x] RED test: `test_the_router_routes_to_each_companion_in_body_and_description` failed for
      coding-rust-resilience before the row existed and passes with it.
- [x] Routing probe with the new description (opus and haiku): both load this skill with the Rust
      companion for a Rust client that hangs, and with the Python companion for a Python retry.
- [x] On-invoke size: about 4.5k tokens before, 4.6k after. Description 659 characters.
- [x] ASCII only; no private names.
