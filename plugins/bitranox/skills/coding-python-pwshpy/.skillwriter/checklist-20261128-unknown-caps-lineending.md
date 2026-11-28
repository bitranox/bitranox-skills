# skill-writer checklist - coding-python-pwshpy (2026-11-28, Unknown reads, byte caps, LineEnding)

Regenerated from the tool repo's `skills/using-pwsh/SKILL.md` for pwshpy 1.14.0, with the `name:`
line set back to `coding-python-pwshpy`; the tool repo's own checklist of the same name holds the
probes, copied below.

Change: the JSON-values paragraph says service status, start type, event level and registry value
type read as `"Unknown"` for a native value pwshpy does not name. The translation table gains a
bounded `Invoke-WebRequest` row (`max_bytes=`, `--max-bytes`, `ResponseTooLargeError`) and a
bounded-output `exec` row (`max_output_bytes=`, `--max-output-bytes`, `.truncated`, shown only with
`--json`). The errors section names `ResponseTooLargeError` among the `NativeCallError` subclasses
and in the catch-first sentence, which now also names `ElevationDeclinedError` (a subclass the
sentence had left out). `ConfigurationError` lists the enum, `UNKNOWN`-on-write, `newline` and
byte-cap refusals, with the CLI's exit 2 for a cap of 0. The public-names paragraph adds
`LineEnding`. Frontmatter unchanged; no other section touched. The bitranox marketplace mirror
(`coding-python-pwshpy`) still carries the old text and needs the same change.

- [x] Receipt held (`skill_receipt.py start meta-skill-writer`).
- [x] Skill type: reference. Test: RED as retrieval probes on the pre-edit text (an EDIT; the
      installed copy is the old text), GREEN as quote-back retrieval probes on the new text, the
      same five questions on the same excerpt boundaries.
- [x] RED (pre-edit excerpts, `haiku`): NONE for what `status` holds for a state pwshpy does not
      name, NONE for a body-size cap and its exception, NONE for an output cap and how a cut shows,
      NONE for the type of `write_text`'s `newline`; for the catch-first list it answered from the
      subclass list and flagged that the sentence omits `ElevationDeclinedError`.
- [x] Mechanism claims checked against the code and by running it: the UNKNOWN fallbacks in
      `marshal.py`, `systemd_services.py` and `journald.py`; the facade refuse sets for
      `set_service` and `set_item_property`; `ResponseTooLargeError(NativeCallError)` with `.limit`
      in `domain/errors.py` and `pwshpy.__all__`; `pwshpy invoke_web_request --max-bytes 100` on a
      larger local body exits 1 naming `ResponseTooLargeError`; `pwshpy exec --max-output-bytes 5
      --json` prints `"truncated":true`; `--max-bytes 0` and `--max-output-bytes 0` exit 2
      (`click.IntRange(min=1)`, pinned by tests); `LineEnding` is in `pwshpy.__all__`.
- [x] GREEN quote-back (`haiku`, 5 questions): quoted the `"Unknown"` sentence, the bounded web
      row with `ResponseTooLargeError`, the bounded exec row with `.truncated` and its `--json` CLI
      form, `LineEnding` (the `newline` of `write_text` / `write_text_stream`), and the catch-first
      sentence; its one gap (the sentence omitting `ElevationDeclinedError`, also seen by RED) is
      fixed in this change.
- [x] Gaps DECLINED:
      - whether the JSON key is literally `status`: the excerpt ended above the jq example that
        uses `.status`; the full skill shows it;
      - that the probe could not tie "Service status" to a systemd ActiveState: the sentence is
        OS-neutral on purpose, and the Linux mapping detail lives in docs/portability-roadmap.md.
- [x] Width check: every added or reflowed prose line is at most 100 columns; the two table rows
      follow the table's existing unwrapped style; no fence opened or closed.
- [x] Version-history finder over the added lines: no "now", "new in" or version narrative.
- [x] Address sweep over the added lines: no address, MAC, home or temp path.
- [x] No session narrative or private provenance in the skill or this artifact.

Decisions: none - the text states the 1.14.0 API and adds no rule; naming `ElevationDeclinedError`
in the catch-first sentence corrects an omission both probes reported (it is a `NativeCallError`
subclass listed in the same bullet), it does not decide a new rule.
