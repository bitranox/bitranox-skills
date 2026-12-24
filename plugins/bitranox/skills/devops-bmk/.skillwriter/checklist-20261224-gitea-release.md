# devops-bmk: release entries on a Gitea, projects tested only on Windows (2026-12-24)

Change: `references/release-and-push.md` gains the bullet "The release entry goes to the server the
remote names" (the `[gitea.<host>]` table, a table of cases with what is pushed and the exit code,
how to get an entry for a tag pushed without one), and `ship` on a remote that is not on GitHub.
`references/windows-and-executables.md` and `references/output-format.md` gain the project whose
`[tool.ci].os` lists only Windows runners. SKILL.md's command table and routing row name both.

- [x] Decisions: d-20261224-3ae77ea0, d-20261224-f9727005
- [x] Step 0b: the rejected and removed decisions read; no entry is reversed.
- [x] Skill type: reference. Test: retrieval and application questions answered from the pages
      alone, a verbatim quote or NONE per question, headless with tools off, on opus and haiku.
- [x] RED (the pages before the change, nine questions): NONE for the Gitea config, a missing token
      file, a broken `[gitea]` section and the `.env`; `BMK_SKIP_WINDOWS=1 make push` in a
      Windows-only project answered as "pushes without the Windows stage", which is wrong.
- [x] GREEN round 1 (the same nine questions): all right on both tiers. Gaps closed: the config
      file's path, the table name without the port, where `api_url` comes from, the exit code of a
      refusal, the way to an entry for a tag pushed without one.
- [x] GREEN round 2 (five questions, a web page on its own port): both tiers wrote the right table.
      Gap closed: the scope of the token.
- [x] GREEN round 3 (three questions: scope, late entry, proof of a Windows-only run): all right
      with quotes; no result of an earlier round is missing.
- [x] Behaviour checked in bmk's code and its test suite: the refusals before the push, a tag that
      already exists stays, `~/` accepted in `token_file`.
- [x] Declined gaps:
  - Creating a token in Gitea's web page, file rights of the token file: Gitea's own documentation.
  - A branch that moved on since the tag: `release` tags HEAD's version, so the bullet says "on that
    commit"; a worktree on a branch at the tag is general git.
  - The `test-all` pass and the clean tree for the second `make release`: the next bullet of the
    same page states them for every release.
  - Two proofs of a Windows-only run (`--human`, the JSON verdict): `output-format.md` names the
    pipeline overlay as the one case in which the verdict is not enough.
  - The coverage floor of a Windows-only project: `windows-and-executables.md`, "The coverage floor
    is enforced in that Windows run".
- [x] Fix-round checks: no added prose line over 100 columns, ASCII only, fences closed, the
      paragraph after each insertion read.
- [x] The version-history finder over the added lines: no hit.
- [x] Tiers: opus and haiku, one RED and three GREEN rounds, 8 cells.
- [x] Only documentation values (`git.example.com`) in the examples.
