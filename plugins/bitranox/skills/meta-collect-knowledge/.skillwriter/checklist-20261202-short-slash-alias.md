# skill-writer checklist - meta-collect-knowledge (2026-12-02, short slash alias)

The skill text advertised `/collect-knowledge`, a short form without the category prefix. The plugin has no
`commands/` dir, so that form is not a command; the skill is served as `/bitranox:meta-collect-knowledge` (and,
unqualified, as `/meta-collect-knowledge`). The description drops it; the Manual line names `/bitranox:meta-collect-knowledge`.

## PLAN
- [x] Receipt issued (`skill_receipt.py start meta-skill-writer`).
- [x] Ledger read (`skill_decisions.py show meta-collect-knowledge`): no entry is about slash forms or the
      description's trigger list; nothing to supersede.
- [x] Scope: the alias only. No other wording, no behaviour change.

## RED
- [x] Headless probe (`claude -p --max-turns 1 --tools '' -- "/dream-nap"`, throwaway cwd): the
      session transcript records an `unknown_command_fallback` attachment for `dream-nap`; the
      unknown-name control `/no-such-skill-xyz` gets the same record. The init record's command
      list holds `bitranox:meta-dream-nap` and no short form.
- [x] Census: 0 typed uses of any short alias in 4,655 transcripts over about 32 days.

## GREEN
- [x] Same probe with `/bitranox:meta-dream-nap` and with `/meta-dream-nap`: both transcripts
      carry the `<command-name>` record and the expanded skill body ("Base directory for this
      skill").
- [x] `hooks/tests/test_no_short_slash_aliases.py` (generic over every skill dir): 39 hits on
      the unfixed base, 0 after the change.
- [x] Description length still under the cap; `build_skill_triggers.py` and
      `build_skill_docs.py` regenerated.

- [x] Decisions: none - a mechanical correction of a name that does not resolve; the test
      enforces it, so no judgement is left to record.
