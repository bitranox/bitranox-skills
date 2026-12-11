# Review: house rules for scripts (systemprompt fold)

Change: new section "House rules for scripts" (strict-mode header with `-E`, ERR trap,
`require_cmd`, GNU and BSD adapters, NUL-safe lists, guarded destructive operations, secrets and
privileged runs, output streams, actionable errors, idempotence, no caller-directory coupling,
deterministic tests); every `set -euo pipefail` in SKILL.md becomes `set -Eeuo pipefail`; the
Common Mistakes row no longer offers `|| true` for an expected failure.

- Decisions: d-20261211-636f041e, d-20261211-9d0155a9, d-20261211-506884a3, d-20261211-ec694e80, d-20261211-74750e19, d-20261211-4054ffde, d-20261211-1f842bed, d-20261211-4a3ab9dd, d-20261211-02875fc3, d-20261211-26c8208b, d-20261211-2809a124, d-20261211-1f195ff0, d-20261211-c763b4a0, d-20261211-8c1789d1
- [x] Step 0b: the skill had no ledger.
- [x] Scope: SKILL.md held four `set -euo pipefail`, not three; all four changed.
      `review-checklists.md`, `script-mode.md` and `canonical-example.md` still carry the old
      form and are left for a follow-up (listed in OPEN-WORK).
- [x] RED test: `test_bash_script_house_rules_text.py` fails on 12.7.1 (15 failed).
- [x] RED probe (12.7.1 text, opus and haiku): for `rm -rf "$TARGET"/*` after `cd "$1"`, both
      named only strict mode and quoted the `|| true` fix cell.
- [x] GREEN probe (edited text, opus and haiku): both quoted "Destructive operations are
      guarded:"; opus also quoted the caller-directory rule.
- [x] Gaps declined: the confirmation flag's name, whether the script's own `cd "$1"` is allowed
      (the guard rule covers the delete), dotfile globbing.
- [x] On-invoke size ~7.4k before, ~8.3k after.
