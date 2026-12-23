# Checklist 2026-12-23 - the judge dir is built by abjudge.py

Change: "Judging the arms" names `scripts/abjudge.py`, its exit codes and what stays manual
(settling its lists, the key file, uncommitted work, the exposure scan), in place of blinding by
hand; the statements paragraph names `statements.md`. "Every command below" in the opening became
"Every subcommand below", since `abjudge.py` is not an `abtest.py` subcommand.

- [x] Decisions: d-20261223-b9c8be5e, d-20261223-58c1c2e7
- [x] Step 0b: `skill_decisions.py show meta-skill-ab-test`, and with
      `--kind rejected,removed --full`, read before the first edit: one rejected entry (a hand-added
      sandbox bind), which this edit does not touch. The replaced entry d-20261202-2035e1f2 is
      answered in the `why` of the new one; its anchor stays in the text verbatim.
- [x] Skill type: technique; test approach: application scenarios, text-only probes on `opus` and
      `haiku` given an excerpt. `redcheck --corpus-cascade` over the scenario: clean.

## RED (old text, 2 cells)

- [x] Both tiers blind by hand and name no command (haiku: "Every other step has no command in the
      excerpt."). A listed "V1" in code: haiku replaces it unread; opus: "False-positive handling:
      NOT STATED." The file that maps solutions to arms: not stated in both.
- [x] Both hand the judges the uncommitted patch, which the script leaves out, so the new text has
      to say who adds it.

## Commands executed before GREEN

- [x] Against fixture runs (three arms, several run dirs): exit 1 with `to_read` for a variant id
      and a `--name-term` in code; exit 2 for a second build into the same `--out` and for a key
      inside `--out`; the key file lists the `dropped` lines; the uncommitted-work `note:`.
- [x] A run name inside a binary: exit 1 with a leak, then exit 0 with `--exclude <repo path>`.
- [x] `--name-term "cheap mode"` leaves "cheap-mode" in place; a second term removes it.
- [x] Three real arms: a dir made by hand and the script's dir held the same diffs, and every arm's
      last message named its branch.

## GREEN

- [x] Round 1 (2 cells): right command, no judge before the entry is settled, no rerun, key refused,
      exposure scan still done by hand, dropped reason restored. Nothing from RED was lost.
- [x] Round 2, 8 questions with quotes (2 cells): all answered from the text, except that haiku
      wrote `--exclude tree/img/logo.bin`, a path that matches nothing. Fixed in the text.
- [x] Round 3, the touched questions on the final wording (2 cells): both wrote
      `--exclude docs/media/logo.png` for a leak listed as `tree/docs/media/logo.png`, and both
      start the judges after the hand edit without waiting for exit 0.

## Skill gaps and their disposition

- [x] Closed: who writes `REDACTED`; which names need `--name-term`, and spelling variants; where
      the uncommitted-work note appears; `untracked.tar` beside `uncommitted.patch`; whether a
      judge may open `tree/`; the form of the `--exclude` path.
- [x] Declined, step 1 says "nothing else" beside `tree/`: both tiers followed the specific
      sentence, and a text test pins the step's wording.
- [x] Declined, left to the reader's judgement: what to tell a judge who asks for the key, whether
      to keep the first build, how a confirmed exposure hit is weighed, a log of entries left as
      code.
- [x] Declined, answered by `abjudge.py --help`: which names the script finds itself, and that
      `--exclude` covers diff and tree.
- [x] Declined, outside the excerpt: "verifier", "hunter" and the SOUND-DEPARTURE list are defined
      in the same section.

## Quality

- [x] `skill_decisions.py check meta-skill-ab-test`: 0 findings.
- [x] Added lines: at most 100 columns, no split code span, ASCII only; history finder over the
      skill dir shows no hit in the added lines. Frontmatter unchanged.
- [x] `references/*.md` hold no manual blinding instruction.
- [x] Size: `plugin details` prints about 10k on-invoke tokens (about 9.5k before; 26,789 to 27,900
      bytes), at the split mark: the next addition to this skill moves text to a reference page.
- [x] After round 3 one sentence without an instruction ("Relabelling is not blinding") was cut; no
      question depended on it.
