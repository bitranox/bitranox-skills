# skill-writer checklist - docs-write-readme (2026-12-25, shipped skill and catalogue)

Change: must-hold rule 11 (a shipped Claude Code skill can be found), the topics of such a repo, and
references/skill-catalogue.md: look the repo up in the public catalogue, correct a row, propose one.

## PLAN
- [x] Skill loaded, ledger read; no rejected or removed entry is contradicted.
- [x] Type: technique. Test: fifteen questions about repos with a missing section, no topics, twenty
      topics, a mention in another row, a right row, an old name, a closed and an open pull request,
      a developer skill, a private repo, no plugin files, an installer line and an unmerged README.

## RED (text without the change, opus and haiku)
- [x] The README section was added by both tiers from the old text, so its rule stays as it was.
- [x] No tier looks the catalogue up unasked. opus takes "register it" as consent to a text the user
      has not seen and writes "prepared with Claude" into it. haiku puts the uv command into the row.
- [x] No tier adds claude-code-plugin; both name "ships a skill" as undefined.

## GREEN (opus and haiku, 2 cells per round)
- [x] Executed: the lookup commands (a renamed repo, a mention in another row, a name without a hit),
      reading the topics of a repo with none and of a full one, both plugin commands in an empty
      configuration folder, a plugin name that does not exist. gh's source: added and removed topics
      are written in one request.
- [x] Not executed: adding a topic, a fork, a pull request.
- [x] Round 1: every question answered as intended. haiku reported the missing row and did not
      propose one; the page now says to propose it, also when nobody asked.
- [x] Round 2: haiku proposes the row; everything else holds on both tiers.
- [x] After round 2 only two wordings changed: AUTHOR is the GitHub login, as both tiers had read it,
      and the routing row for the installation page names update and uninstall again (re-probed).
- [x] Routing (SKILL.md alone, 9 tasks, 2 cells): every task goes to the right page. Eight questions
      about rules whose row in "Common mistakes" went away are answered from the remaining text.

## REFACTOR
- [x] Gaps closed: lookup for a public repo only, a wrong old count, what SKILL and AUTHOR stand for,
      the title, a catalogue that forbids the installer line, an open pull request that corrects a row.
- [x] Declined, judgement: which topic is the most general; how long to wait for an answer; one
      question for two repos or one each; title and text of a correction.
- [x] Declined, no conflict: "the repo has its topics" and "ask first"; the second says how.
- [x] Eight rows of "Common mistakes" removed: each repeated a rule that is stated above it.

## Quality
- [x] Text test and the script's tests pass; width, fences and code spans of the added lines are
      clean, except the catalogue row template and the commands, which cannot be wrapped.
- [x] The body is 19,796 characters, pinned by a test, with rules 1 to 11 at the top.
- [x] Present tense, no version history, no private name.

Decisions: d-20261225-14e6aff0, d-20261225-1e27de46, d-20261225-fa3c46fc, d-20261225-63bbeff3, d-20261225-6f1c1d77, d-20261225-91d7371c, d-20261225-f6a330b6, d-20261225-1e0a9e79, d-20261225-ab82daf6
