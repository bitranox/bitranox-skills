# skill-writer checklist - coding-full-review (2026-12-11, contribs)

- [x] Change: step 4 names where the fix-dispatch rules live (bullets under no heading; the one
      starting "Every fix dispatch carries the implementer contract") and which parts of
      implementer-prompt.md a fixer's dispatch copies ("Load These Skills First", "Committing",
      the gate.py paragraph and the scratch-output paragraph under "Your Job"). Stage 1 and the
      report: a reviewer stopped by the platform's safety classifier is NOT RUN with the stop as
      its reason, not redone in the session and not re-dispatched with reworded content; any lens
      can trip it on device-access or shell-building code.
- [x] Entries: E035, E076 (E074 dropped as covered).
- [x] Decisions: none - no ledger rule touched; the reviewer-prompts.md heading itself is outside
      this skill and was left alone.
- [x] Verified: reviewer-prompts.md has only the "Severity rubric" `##` heading (the fix bullet
      sits under it, around line 137); implementer-prompt.md sits at the skill root with
      "Load These Skills First" and "Committing" headings and the two paragraphs under "Your
      Job". The safeguard case is the entry's own observation, not reproducible here.
      hooks/tests/test_full_review_skill_text.py passed; `skill_decisions.py check`: 0 findings.
- [x] GREEN probe (haiku, text only): fixer dispatch -> "Search for the bullet that starts 'Every
      fix dispatch carries the implementer contract' ... copies these four pieces"; stopped lens
      -> "Record that lens as NOT RUN ... Do not do its review yourself ... Do not re-dispatch it
      with the device code paraphrased". Applied all new rules.
