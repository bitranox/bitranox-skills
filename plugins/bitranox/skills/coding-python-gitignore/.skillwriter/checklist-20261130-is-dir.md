# skill-writer checklist - coding-python-gitignore (2026-11-30, is_dir)

igittigitt 2.7.0 adds an `is_dir` keyword to `IgnoreParser.match`, `match_with_rule` and
`IncludeParser.match`, and decides a path's type as git does when it is left out. The skill now
states the keyword, the rule, that a given `is_dir` wins and skips the system call, the
`pathlib.Path` trailing-slash trap, the `os.scandir` pattern with `follow_symlinks=False`, the
IncludeParser difference (it follows a symlink to a directory) and the CLI's trailing-slash
handling. The twin in `libs/igittigitt/skills/python-gitignore/` carries the same text.

## PLAN
- [x] Receipt issued (`skill_receipt.py start meta-skill-writer`).
- [x] Ledger read: rejected d-20261126-f395b15b (no release-history notes) applies; the bold lead
      carries no version number.
- [x] Skill type: reference. Test: retrieval questions answered with a direct quote or NONE plus
      `Skill gaps`: skipping the stat for a `find -type f` stream, a `Path` with a trailing slash
      to a missing directory, a symlink to a directory and the `os.scandir` call, the CLI with
      `build/` and no directory, IncludeParser on a missing directory.
- [x] Scope: the Ignore mode method list and a new paragraph after it, the IncludeParser
      paragraph, one bullet under the shared CLI options. Frontmatter unchanged.

## Ground truth
- [x] Every new example executed against igittigitt 2.7.0 with asserted results: rule `build/`,
      no directory on disk: `"build/"` True, `"build", is_dir=True` True, `"build"` False,
      `Path("build/")` False; `os.scandir` with `follow_symlinks=False` gives build True, real
      False, link (symlink to a directory) False; IncludeParser rule `src/**/*.py`, missing
      `src/pkg`: False, with `is_dir=True` True, with a trailing `/` True.
- [x] `is_dir=False` beats both a trailing `/` and a real directory (run: False, False; with no
      `is_dir` the real directory gives True); the code guards the slash and disk check with
      `if is_dir is None:` in `match_with_rule` and `IncludeParser.match`.
- [x] `git check-ignore --no-index` on the same layout: `build` and `build/` ignored, an existing
      file `logs` not and `logs/` ignored, a missing `gone` not and `gone/` ignored, a symlink to
      a directory not ignored.

## RED
- [x] opus `baseline-probe` on the old sections: NONE on skipping the stat, on a `Path` to a
      missing directory, on symlinks and `os.scandir`, and on the CLI's trailing slash; a partial
      answer only on IncludeParser.

## GREEN
- [x] opus and haiku on the new sections: all five questions answered with a quote, both tiers.
- [x] Gap: which wins when a string ends in `/` and `is_dir=False` is passed (CLOSED: "A given
      `is_dir` wins over a trailing `/` and over what is on disk."). Re-probe (haiku, three
      calls on a real directory): all correct, each quoting the new sentence.
- [x] Gap: the return values for a missing path are inferred, not stated (DECLINED: the method
      list says `match(...) -> bool - True if the path is ignored` and the rule says a missing
      path is a file; both probes inferred False correctly).
- [x] Gap: how `-r` rules and relative CLI arguments resolve against `-C`, the CLI output format
      and the `--scan` default (DECLINED: covered elsewhere, the CLI usage section shows
      `check -C ... # exit 0 if any ignored, 1 if none` and the Bash usage section the filter
      behaviour; outside the excerpt given to the probes).
- [x] Gap: relative paths to `match` and Windows separators (DECLINED: out of scope; path
      resolution is the same for every `match` call and not part of this section).
- [x] Gap: whether IncludeParser has `match_with_rule` (DECLINED: out of scope; the method list
      names it for IgnoreParser only, which matches the code).
- [x] RED against GREEN, both directions: no correct RED answer is lost.

## REFACTOR
- [x] Tiers: opus for RED, opus and haiku for GREEN (2 x 5 cells), haiku for the quote-back
      re-probe (3 cells).
- [x] Width and fence check on the added lines: none over 100 columns, every fence closed.
- Decisions: d-20261130-7bb7058a

## Quality
- [x] Present tense; no version-history wording (finder run, no hits).
- [x] Example paths are `/path/to/project`; no address, hostname or machine path added.
- [x] Frontmatter untouched.
- [x] Mirrored skill: the twin carries the same text; the diff between the copies is only the
      three conventional divergences.
