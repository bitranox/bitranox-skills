# process-agents-dispatching-parallel: polled wait, git identity under a redirected HOME

Executed:
- The wait text and command, given word for word to a `haiku` subagent with a stand-in gate of 215
  s that exits 3: it started the command with `run_in_background: true` and no `&`, read the log
  in short calls within one turn, reported `RC=3` and would not commit.
- A commit with `HOME` and `XDG_CONFIG_HOME` redirected (git 2.53.0): rc 0 with a made-up
  `login@host` address; with `GIT_CONFIG_GLOBAL` the real one. `git log --format='%ae%n%ce'` shows
  it.

Taken from recorded observations, not repeated: the move to the background after about three
minutes, and that the finished task often does not wake the agent.

Gaps closed: how the command is started, why it carries no `&`, a command that died, the value
that allows the commit.

Gaps declined:
- What the agent does after a red gate, and how often it retries: depends on the task in the
  brief.
- How to find the gate process: `bitranox:compuse-bash` and `bitranox:compuse-toolbox` own that.
- What "backstop" means: the sentence is older than this change, and both tiers acted on it.
- A gate in each brief against one gate by the dispatcher: the shared-resource section scopes
  itself to agents that contend for a resource.

- [x] Step 0b: `skill_decisions.py show` ran in a worktree at the origin default branch before the
      first edit; no rejected or removed decision concerns this change, and `check` reports no
      finding.
- [x] RED: 5 questions on `opus` and `haiku` against the text at HEAD (2 cells). The old text asks
      for a foreground wait, and both tiers wrote that into the brief for a 12-minute gate; `opus`
      added a polling fallback and marked it as its own. Neither found anything on `HOME` or on a
      check of the committer address.
- [x] GREEN: the same questions on both tiers with the new text (2 cells): both tiers write the
      polled wait, refuse the foreground-only brief, and check author and committer.
- [x] Every dispatch asked for a `Skill gaps` section; each gap is closed or declined above.
- [x] Width, split code span, non-ASCII and version-history checks over the added lines: no
      finding.
- [x] The rules are the approved ones (user decision 2026-12-30); a closed gap only makes one of
      them executable.
- [x] After the closed gaps, 4 and then 2 more questions on both tiers: how to start the command,
      both misuses of `&`, the dead command and `RC=2` are answered from the text.
- [x] Decisions: d-20261230-ae4701a1, d-20261230-5b219776
