# compuse-ssh: batch of remote-host traps

Rows added: jump host and refusal checks, retry on exit 255, listing remote processes, CRLF in a
Windows answer, streaming into a remote file, a deployed `ssh_config.d` block. Paragraphs extended
or added: access list of `administrators_authorized_keys`, key install on a Proxmox VE node, a
detached helper on Windows. Corrected: which filters pass lines on at once, and which backslash
escapes GNU `grep` knows.

Executed before GREEN, against a throwaway unprivileged sshd on loopback:
- `-o BatchMode=yes` on the command line with `-J`: the askpass program was called 3 times, also
  with a working `-i` key. `BatchMode yes` in the `-F` file, or `SSH_ASKPASS_REQUIRE=never`: 0
  calls.
- `ssh -v` with a jump host that accepts and a target that refuses printed the jump host's
  `Authenticated to` line and then `Permission denied`.
- A remote command that printed `Connection refused` and exited 255 left the `-E` log empty; a
  refused connect, an unknown name and a banner timeout each left their own line in it. A session
  killed mid-command left it empty. An ssh started on the remote host printed `ssh: connect to host`
  on stderr, not in the log.
- `ssh -G` over two blocks of one name showed the first `Port` and both `IdentityFile` values.

Executed locally: the streaming row's old form published a truncated file and its new form did not
(ssh replaced by a local stand-in); `$(...)` kept the carriage return and the strip removed it; a
rename onto a symlink replaced the link and left its target unchanged; GNU `grep` without `-P` did
not match a tab with `\t` or a digit with `\d`, GNU `sed` did match `\t`.

Checked against a source: the access list rule and the SID form (Microsoft's OpenSSH key management
page), what `/inheritance:r` removes (Microsoft's `icacls` page), the order of configuration files
and what `-J` passes on (`man ssh_config`, `man ssh`).

Not run: `icacls` and the helper paragraph (no Windows host used), and the pmxcfs write. The helper
paragraph is worded as an observation and names no mechanism.

Gaps closed: telling a refusal by the target from a failure at the jump host, how the key file is
written whole, an explicit third entry in the access list, how to hold the session open, a pointer
that named no row.

Gaps declined:
- The command that re-queries the state, the retry delay, the wait command and the helper's
  duration: they depend on the task and on the host's default shell.
- A missing or regular `/root/.ssh/authorized_keys`, and two writers at once: outside the rule,
  which covers the link a node ships with.
- Whether an access list fix needs a restart: the restart sentence belongs to the two settings.
- A helper may die at the close and a process tree may survive it: both are observations, and the
  paragraph says to rely on neither.

- [x] `skill_decisions.py show` run before the first edit; no rejected or removed decision is
      reversed and every live rule's anchor is unchanged.
- [x] RED: coverage check of the pre-edit text (`git show HEAD:<path>`): every added rule's key term
  has zero hits. A behavioural RED cannot fail honestly on this machine, because its memory store
  teaches these lessons.
- [x] GREEN: one application probe on `opus` (effort medium), the edited text pasted inline, with a
      `Skill gaps` section; all five answers followed the text and quoted it.
- [x] The passages changed for a gap were probed again on the same tier; no undecided gap is left.
      Two sentences (the jump row's password and refusal wording, the access list's effect) were
      corrected after that and not probed again.
- [x] `skill_decisions.py check` reports 0 findings; the fence, backtick and non-ASCII checks over
  the added lines printed nothing; every table row has two cells. The width check reports one line,
  the BSD tools paragraph, which was a single long line before.
- [x] The skill was over 10,000 on-invoke tokens before this change and still is; it was not split
      here.
- [x] No session narrative, private name, host or path was added.
- [x] Decisions: none - the text states measured or cited behaviour, and no alternative was weighed
- [x] Weak tier: the same text on `haiku`, text only, 8 questions over the changed text of this
      group, 8 answered as the text says, each with a quote found in the text. Gaps it named are
      limits the text states or choices left to the reader; none asked for a change.
