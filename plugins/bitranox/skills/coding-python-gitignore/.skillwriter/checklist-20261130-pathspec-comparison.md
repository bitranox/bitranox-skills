# skill-writer checklist - coding-python-gitignore (2026-11-30, pathspec comparison)

The "Filter a huge `find` stream" row told readers to avoid `pathspec` as "no include mode,
heavier for this". Measured against igittigitt 2.6.0, pathspec 1.1.1 with its `re2` or
`hyperscan` backend is 12-14x faster on one `.gitignore`, so the claim was false in the case a
reader acts on. The Avoid cell keeps only "loading all paths into memory", and a note under the
table states speed, backends, git differences and the features pathspec lacks. The twin in
`libs/igittigitt/skills/python-gitignore/` carries the same text.

## PLAN
- [x] Receipt issued (`skill_receipt.py start meta-skill-writer`).
- [x] Ledger read: no entry on pathspec; rejected d-20261126-f395b15b (no release-history notes)
      respected, the note states current behaviour.
- [x] Skill type: reference. Test: retrieval questions with a direct quote or NONE plus
      `Skill gaps`: is pathspec faster or slower and does configuration matter, does it read
      nested files, can it whitelist, which backend after installing google-re2, which library
      for a copytree whitelist with nested files, which package on Python 3.15, git-exactness.
- [x] Scope: the table row and the note under it. Frontmatter unchanged.

## Ground truth
- [x] 105k and 422k files from `find -type f`, 810-line root `.gitignore`, Python 3.13, core 4,
      3 interleaved runs: igittigitt 1.35/5.17 s, pathspec pure-Python 6.15/25.34 s, re2
      0.10/0.37 s, hyperscan 0.11/0.44 s; identical ignored sets (Python set diff, a planted
      one-line change shows 1 difference).
- [x] With `google-re2` installed and `backend=None`, pathspec picks `Re2GiBackend` (run);
      `match_files(..., negate=True)` drops the matches (run).
- [x] pathspec source opens no file (grep), so it reads no `.gitignore` by itself.
- [x] git oracle on 7 chosen cases (fresh repo, `git check-ignore --no-index`): pathspec wrong on
      `x/***/y`, `build/` + `!build/keep.txt`, `/a/` + `!/a/b/`; igittigitt right on all 7.
- [x] PyPI wheel tags: google-re2 1.1.20251105 cp310-cp314, hyperscan 0.9.1 cp310-cp315, both on
      Linux, macOS and Windows; hyperscan installed and was picked on Python 3.15.0 (run).

## RED
- [x] opus `baseline-probe` on the old row: NONE on speed, nested files and whitelisting; "heavier"
      read as undefined.

## GREEN
- [x] Round 1 (haiku, opus): speed and nested files answered with quotes; gaps: "5x slower" had no
      baseline (CLOSED: "slower than igittigitt"), backend selection (CLOSED: `backend="re2"`),
      whitelisting (CLOSED: `match_files` / `negate=True`).
- [x] Writer error found while checking: the first text called the pure-Python backend the
      default; with `google-re2` installed the default is re2 (CLOSED: "picks that backend by
      default", fallback only with neither installed).
- [x] Round 2 (haiku, opus): all four questions correct, both tiers. Gaps: fallback correctness
      (CLOSED), table row vs note reading as opposite advice (CLOSED: "So for one `.gitignore`
      ... use igittigitt when ..."), IncludeParser copytree wiring (DECLINED: covered in the
      Library usage section of the same skill).
- [x] The git oracle showed "the same answers" overstated pathspec (CLOSED: names the two git
      differences and routes git-exact needs to igittigitt). Round 3 (haiku) checks it.
- [x] Round 3 (haiku: Python 3.15 package, `build/` + `!build/keep.txt`, 20 nested files): all
      correct; gap: direction of the git difference not stated (CLOSED: git keeps it ignored,
      pathspec re-includes it; `x/***/y` matches only `x/a/y` in pathspec).
- [x] RED against GREEN, both directions: no correct RED answer is lost.

## REFACTOR
- [x] Tiers: opus for RED, haiku and opus for GREEN rounds 1-2, haiku for round 3.
- Decisions: d-20261130-c9c24d00

## Quality
- [x] Present tense; no session narrative, no scratch paths.
- [x] No address, hostname or machine path added.
- [x] Frontmatter untouched.
- [x] Mirrored skill: the twin carries the same section byte for byte.
