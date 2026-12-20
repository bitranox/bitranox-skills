# skill-writer checklist - coding-python-gitignore (2026-12-20, review fixes)

An independent review of the whole skill ran every example against igittigitt and found no unsafe
instruction, and seven statements that mislead a reader who acts on them. This change fixes them
in the sections "Upper and lower case", "CLI usage", "Bash usage (piping)" and "Configuration".
The twin in `libs/igittigitt/skills/python-gitignore/` carries the same text (bodies identical from
the first section on).

## PLAN
- [x] Receipt issued (`skill_receipt.py start meta-skill-writer`).
- [x] Ledger read (`show --kind rejected,removed --full` and `show`). Rejected d-20261126-f395b15b
      respected: no version floors or release notes added. No live rule's anchor is reworded
      (`skill_decisions.py check`: 0 findings).
- [x] Skill type: reference. Test: retrieval questions answered with a quote or NOT STATED, plus
      `Skill gaps`, on opus and haiku (headless, tools off, project settings only).

## Ground truth (every added command executed)
- [x] Old archive pipeline (`find . -print0 | igittigitt filter -z | xargs -0 tar czf out.tgz`):
      archived an ignored `a.log` and every file more than once.
- [x] New block, copied out of the skill and run as written, on a repo with `*.log` / `!keep.log`,
      a nested `.gitignore` and a nested repository: the archive holds exactly the files
      `git ls-files -co --exclude-standard` lists; without the prune it holds `.git/` files.
      `git check-ignore --no-index .git/config` exits 1, so git does not call `.git/` ignored either.
- [x] `check -C repo -f .gitignore a.log` exits 2 naming the current directory's `.gitignore`;
      `-C repo -f repo/.gitignore` exits 0.
- [x] `filter --help`: `--scan` "Default: only when no -f/-r given"; `filter -f` skips nested
      `.gitignore` files.
- [x] After `config-deploy --target user` (prints each file, among them `50-performance.toml`), a
      `50-myperf.toml` with `dir_cache_max = 32768` leaves 8192 in effect; as `60-myperf.toml` it
      gives 32768.
- [x] `.git/info/exclude` with `*.secret`: `git check-ignore` exits 0, `igittigitt check
      --default-patterns` exits 1.
- [x] `fold_case=False` with `base_path` spelled in another case matches no rule (Linux library
      call; on Windows measured by the git comparison test on vm-pydev-win).

## RED
- [x] Both tiers, seven questions on the old text. haiku copied the old archive pipeline, put the
      drop-in at `50-myperf.toml`, read `-f` relative to `-C`, answered NOT STATED for
      `.git/info/exclude`, the base-directory case, the library and the env var, and FreeBSD. opus
      rejected the old pipeline from its own knowledge and answered NOT STATED for the other six.

## GREEN
- [x] Both tiers, the seven questions plus two on `.git/` and `--scan` with `-f`: all answered right,
      each with a quote of the new text.
- [x] Gaps closed after the first GREEN: every `.git` pruned (a nested repository), the archive
      written outside the tree, `--default-patterns` no longer said to make `check` agree with
      git, `--scan` default stated, `config-deploy` prints the files it writes. Re-probe of the
      touched questions on both tiers: answered right with quotes, no new undecided gap.
- [x] Gaps declined: a BSD tar form (not run here; the block names GNU tar), symlinks and empty
      directories in the archive (outside the question; `-type f` is stated), `XDG_CONFIG_HOME`
      (owned by lib_layered_config), the exit code for a missing `-f` file and the CLI's case option
      (the skill already says the CLI has none).
- [x] GREEN against RED: no answer the old text gave right is lost (the layer order and the
      `config --section performance` check are unchanged).

## Quality
- [x] No added line over 100 columns; fences balanced; no release-history wording; no addresses.
- Decisions: d-20261220-9aa69142, d-20261220-0d642be1, d-20261220-8025a517, d-20261220-bd73b79b, d-20261220-1b974aa3
