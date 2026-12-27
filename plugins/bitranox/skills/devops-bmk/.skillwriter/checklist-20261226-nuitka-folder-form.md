# devops-bmk: executables as a folder (2026-12-26)

Change: `references/windows-and-executables.md`, Executables section: the `form` key in the example,
a bullet on `form = "folder"` (what comes out, when to take it, the `.bin` name on Linux, what is
refused), and the bullet on a build by hand, which said bmk has no folder build. SKILL.md: one row
says "standalone executables" in place of "onefile executables".

- [x] Declined proposals of the skill read (`--kind rejected,removed`): none touches executables.
- [x] Skill type: reference. Test: retrieval, six questions (slow start and what users download,
      which file to start, `--mode=standalone` in `nuitka-args`, one executable of each form, exit
      78 on the key, the data file conflict in a build by hand), quote or NOT IN TEXT.
- [x] Behaviour checked before GREEN: real folder builds of a sample project on Linux (docker) and
      on Windows, each archive unpacked and the program run with `--version` from there.
- [x] RED (text before the change, no tools), opus: question 3 answered, the other five have no
      usable answer; the text says bmk has no folder build.
- [x] GREEN round 1, opus and haiku: all six right on both. Both named one gap: the bullet on a
      build by hand did not carry the `.bin` remedy, so question 6 rested on an inference.
- [x] That gap closed afterwards without another probe: the bullet names `--output-filename`.
- [x] Declined gaps:
  - The bmk version that has the key: the CHANGELOG states it, and the release is not cut yet.
  - The syntax of `executables` and the Linux file names per target: on the full page, outside the
    excerpt the readers had.
- [x] Tiers: opus and haiku, 3 cells.
- [x] No session narrative, no host names or addresses added.
- [x] Decisions: none - the text describes what bmk does with the key; no rule was added, removed or declined.
