# checklist - edit: the full-review option names the architecture reviewer

User request 2026-12-10: add `coding-clean-architecture` to the full review ("yes"). The full
review's table gained it as reviewer 6, so the option this skill proposes lists it too.

Decisions: none - the decision is recorded in the coding-full-review ledger; this skill only names the new reviewer in its proposal.

- [x] Ledger read: the live rule anchor "first propose `bitranox:coding-full-review` as the
      recommended reviewer, in one question, before" is unchanged.
- [x] The option text now reads "data architecture, test design, layering (clean architecture),
      refactoring, performance", in the table's order.
- [x] test_full_review_skill_text.py asserts "layering" in this skill's text; it fails on the
      12.5.0 text and passes on the new one.
- [x] No RED/GREEN probe of its own: the change adds one item to a list a person reads before
      choosing, and the routing of a review request to this proposal is unchanged.
