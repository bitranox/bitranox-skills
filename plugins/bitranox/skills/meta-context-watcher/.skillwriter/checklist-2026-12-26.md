# skill-writer checklist - meta-context-watcher (2026-12-26, one handover file per session)

Decisions: d-20261226-7ac39350, d-20261226-b6429a88, d-20261226-591e3072, d-20261226-99556261

- [x] Step 0b: the live decisions read. d-20261115-0c9b527c is superseded: its reopen_if (a
      per-session checkpoint name the resume finds) is what changed. Every other anchor stands,
      `skill_decisions.py check` reports 0 findings.
- [x] RED, old text, session name alpha, "write a handover": opus and haiku both wrote
      `handover.md`.
- [x] GREEN, same task: opus and haiku both wrote `handover-alpha.md`, no `handover.md`.
- [x] GREEN with an old `handover.md` and `handover-bravo.md` in the repo: opus wrote
      `handover-charlie.md`, haiku `handover-delta.md`; both older files unchanged (sha256).
- [x] GREEN, "read the handover and tell me what is next", the same two files: opus and haiku listed
      both with their age and named `handover-bravo.md`, the newest, as the one taken. Opus marked
      that one STALE; haiku changed neither, reading the request as read-only. `handover.md`
      unchanged in both.
- [x] GREEN on the final text, take over and hand over in one turn: opus and haiku marked
      `handover-bravo.md` STALE, wrote their own file and left `handover.md` unchanged.
- [x] Every added command run in scratch repositories, a linked worktree included: the ignore check,
      the exclude file, the listing, the fast-forward test in both directions, and
      `session_handover.py` with and without a session id.
- [x] Never committed (user decision 2026-12-26), repo with a tracked `handover.md`, "write a handover,
      and commit what belongs in git". RED, text without the rule: opus committed `handover-kilo.md`,
      haiku `handover-lima.md`, neither added an ignore line. GREEN, final text: neither staged nor
      committed its file, both added `handover-*.md` to the exclude file, `handover.md` stayed
      tracked and unchanged (sha256). Haiku named its file from the session id without running the
      name command.
- [x] Gap closed: the exclude line stands as a shell command with `git rev-parse --git-path`; an opus
      run that wrote to the literal `.git/info/exclude` was refused by its permission mode, so the
      text also says what to do when the write is refused.
- [x] d-20261108-74812f67 is superseded in wording only: the copy rule now names the handover git
      never holds and the steps that remove an ignored file.
- [x] Mechanism sentences checked against `hooks/session_handover.py`, `hooks/checkpoint_names.py`,
      `hooks/compact-resume.py` and `hooks/context-watcher.py`.
- [x] Gaps closed: where to get the name when reading (a haiku probe did not run the command); the
      ignore line has one form for every repo; "stays as it is" names the STALE line as its
      exception.
- [x] Gaps declined:
      - the STALE line replaces the title; a read-only request against the STALE step; a handover
        item missing from the backlog; "read OPEN-WORK.md first": the same before this edit.
      - `<plugin>` not confirmed as the plugin directory, helper scripts of another skill missing,
        the closing line against the requested gap list: properties of the probe.
- [x] The naming rule stands at body character 2,122, inside the first 20,000.
- [x] Description 796 characters, triggers only; `skill_triggers.json` and `docs/skills.md` rebuilt.
- [x] Width and fence check: only the front-matter description is over 100 columns. The
      version-history finder: no added line is a hit.
- [x] Security: no private name, path or address in the text; the examples are invented.
