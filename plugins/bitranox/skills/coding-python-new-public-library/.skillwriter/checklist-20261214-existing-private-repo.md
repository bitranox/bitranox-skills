# skill-writer checklist - coding-python-new-public-library (existing private repo made public)

- [x] Change: new page `references/existing-private-repo.md` (sdist contents, scanning tree and
      history, dropping private history, pending Trusted Publisher, hosts with a uv cooldown); a
      When-to-use bullet in SKILL.md routes to it; the description gains the trigger "making an
      existing private package public for its first PyPI release" plus three keywords (532
      characters, measured with len()).
- [x] Decisions: d-20261214-8c33853b, d-20261214-66be0c4c, d-20261214-b852f034, d-20261214-eddd460d, d-20261214-3a2f32fc, d-20261214-3dd7f7aa, d-20261214-e4890ca9, d-20261214-61fd6f1a
- [x] Step 0b: `skill_decisions.py show` read before the first edit; one live entry (rejected,
      rename-title-case-variants), not touched.
- [x] Coverage elsewhere checked: compuse-git covers a push-range review (pointer added, not
      copied); coding-python-uv covers cooldown flag placement and devops-bmk covers
      `own_packages` (pointers); no skill covered the sdist of a non-template repo, a history
      rewrite to a root commit, or a pending Trusted Publisher.
- [x] Mechanism claims executed in scratch repos, not read:
      - hatchling with no sdist table packed a tracked backlog, a plan under `docs/`, an untracked
        file, a file named in `.git/info/exclude` and one ignored only by a nested `.gitignore`;
        a root-ignored file stayed out. A scratch clone build held only tracked files. The wheel
        held only the package.
      - with the template's sdist include list, top-level private files stayed out, a tracked plan
        under `/docs` shipped, and a root-ignored file under `/docs` stayed out.
      - archive push plus the ref `diff` printed nothing; after `commit-tree` and `reset --soft`
        the root had no parent and the old tree; a public bare repo got one commit, no old object
        and no tag; old local tags deleted; `origin` renamed to `archive` and re-added for the
        public repo; `git branch -m master main` ran.
      - tree scan printed the planted address and the control line; history scan with `-p`
        printed the old commit message, the old content of an untracked backlog and the control
        line last.
      - uv: a cutoff before every release of a package fails with "No solution found" and a hint
        naming `exclude-newer`; `--exclude-newer-package <name>=false` resolved a release younger
        than the cutoff.
      - template `default_release_public.yml`: tag trigger, environment `pypi`, OIDC only, error
        when a `PYPI_API_TOKEN` secret exists. bmk source: push and release default to `origin`.
      - the TOML snippet parses with tomllib; `gh run rerun` and `gh run list --workflow` exist.
- [x] False premise found: "the hatchling sdist ships EVERY tracked, non-ignored file" holds only
      without an sdist table and understates it (untracked files from a work-tree build ship too,
      nested `.gitignore` and `.git/info/exclude` do not exclude); the template's own allowlist is
      the fix, untracking is still needed for the public repo.
- [x] RED (SKILL.md only), opus and haiku, 2 cells: both improvised; both listed the existing-repo
      path, history, private-detail scan, pending publisher and cooldown as not in the skill;
      haiku proposed a hatch sdist denylist; neither used a scan control, an archive with a
      completeness check, or a cooldown exemption.
- [x] GREEN rounds on opus and haiku, 3 rounds x 2 tiers = 6 cells: both tiers ran the allowlist,
      untrack, scratch-clone listing, control-proven scan, archive diff, commit-tree root, push
      of main only, pending publisher before the first tag, and the host exemption.
- [x] Gaps from GREEN closed in the page: tracked plans reach the public repo; build both
      artifacts in the scratch clone; bmk and `.github/` for a repo that lacks them; which remote
      `make release` pushes to; old tags; master to main; root-commit identity; name check; rerun
      command and run id; history control line; shallow clone; reserved values in hits; step
      order in the intro; the template's include list inline.
- [x] Gaps declined: the `PYPI_API_TOKEN` alternative in SKILL.md section 4 (open PR #7 rewrites
      that sentence; edit kept out of its hunks); `make build` exists (devops-bmk SKILL.md
      command table); the wheel `include` line is called redundant, not wrong (SKILL.md "What the
      wheel ships"); GitHub creates a referenced environment on first use (GitHub docs,
      "Deployments and environments"); a burned version is covered in devops-bmk
      `references/release-and-push.md`; layout, backend, first version, licence choice and
      template conformance are out of scope (ledger d-20261214-b852f034); local reflog and
      stashes are never pushed (public bare repo held no old object).
- [x] Quote-back, opus and haiku, 16 questions over three rounds: every answer a verbatim quote,
      none NONE.
- [x] After the last fix: width and fence check over the added lines printed nothing (the
      one-line description is front matter); ASCII only; latest-release finder has no hit in the
      page; reserved values only (`192.0.2.0/24`, `example.com`, placeholders).
- [x] Front matter parses with a YAML loader: `['description', 'name']`.
- [x] Size: `plugin details` reports about 2.9k on-invoke tokens for the skill.
- [x] Edits kept out of open PR #7's hunks (SKILL.md section 1 paragraph and section 4 sentence).
