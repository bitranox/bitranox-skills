# skill-writer checklist - devops-bmk (2026-12-22, host uv window)

- [x] Change: references/release-and-push.md gains the bullet "A host that enforces a longer uv
      window than the project's cannot install a release whose floors bmk raised", after the
      git-URL bullet: why bmk's floors and pins do not reach a host install, the rc 1 message, the
      reinstall case, the policy (host window no longer than the project's) and the
      `uv pip compile` check with the host's window and exemptions.
- [x] Decisions: d-20261222-01782442
- [x] RED (headless claude -p, text only, haiku and opus, SKILL.md plus release-and-push.md):
      both tiers answered NOT STATED to all three questions (cause of the host install failure,
      check before deploying, reinstall of the running version).
- [x] Every command executed before GREEN (uv 0.14.0, a scratch pyproject.toml): an absolute
      `--exclude-newer` cutoff older than a floor exits 1 with the `filtered by exclude-newer`
      hint, a later one exits 0; a relative `"14 days"` resolves; `--exclude-newer-package
      <pkg>=false` admits the blocked package and repeats for several; with two floors blocked,
      one compile's hint names only the first (filelock) while per-requirement compiles report
      both (filelock, platformdirs), with or without `--no-deps`.
- [x] GREEN, round 1 (haiku and opus, four questions): every answer a direct quote of the new
      bullet. Gaps closed: several exemptions (one flag per table entry), listing every blocked
      floor (per-requirement compile with the same flags), exit 0 scoped to the release's
      requirements.
- [x] GREEN, round 2 (both tiers, the three touched questions): all quoted. Gaps closed: a table
      entry holding a timestamp (`<pkg>=<value>`), `"14 days"` named as the host's window, which
      requirements to compile one by one (`[project]` dependencies).
- [x] GREEN, round 3 (both tiers, a host with "30 days", one `false` and one timestamp entry):
      both wrote `uv pip compile --no-config --exclude-newer "30 days" --exclude-newer-package
      lib-a=false --exclude-newer-package lib-b=2026-12-01T00:00:00Z pyproject.toml`, quoting the
      bullet. No new undecided gap.
- [x] Declined gaps: optional extras and dependency groups (a host installs the runtime
      dependencies; an extra is checked the same way when the host installs it); the Python
      version and platform of the host (the check is about the cooldown window, not wheel
      availability); what to do when the host window cannot change (the policy is stated: keep it
      no longer than the project's); which of /etc/uv/uv.toml and ~/.config/uv/uv.toml wins
      (uv's own configuration docs own that); several blocked floors behind ONE requirement
      (each compile still names its first; the per-requirement pass is a list of requirements to
      fix, not of every transitive floor).
- [x] Fix-round checks: no added line over 100 columns, no non-ASCII, fences untouched.
- [x] `skill_decisions.py check devops-bmk`: 0 findings.
