# compuse-bash: batch of shell traps

Rows added: exec bit lost by redirect plus rename, `\t` in GNU grep, `wait -n`, block-buffered live
watches and Python logs, `ls` on a dangling symlink, `sort` and `find` on Windows. Rows extended:
`$!` after a backgrounded list, keep-list deletes.

Executed before GREEN:
- Mode: a 755 script rebuilt with `sed > new && mv` read 664; `sed -i` and `chmod --reference` kept
  755.
- `grep -E 'a\tb'` (GNU grep 3.12) counted 0 on a line with a tab and 1 on `atb`; `-P` and `$'a\tb'`
  counted 1 on the tab line.
- `true && sleep 3 &`: `ps -p $!` showed `bash`; without the list, `sleep`. `a && { b & echo $!; }`
  gave the pid of `b`, and started nothing after `false`.
- `wait -n` left the second job running with parent 1; the row's form ended it, with rc 3 from the
  first job under `set -e`. A child of a `( ...; ... ) &` subshell survived the `kill`; the `exec`
  form did not.
- Bytes seen live 1.5 s after a line was appended: 0 with `cut` (GNU and uutils) after or before
  `grep --line-buffered`, 0 with mawk and `fflush()`, 0 with `stdbuf -oL` on uutils `cut`; all of
  them with `sed -u`, `grep -o --line-buffered`, gawk with `fflush()` and `mawk -W interactive`.
- Python to a file: 0 bytes after 1 s by default, the line present with `-u` and with
  `PYTHONUNBUFFERED=1`.
- A `case` test on a newline-separated keep list marked its names for deletion; the `grep -vxF`
  lists partitioned correctly, and an empty keep file selected every name.
- `ls` and `readlink -f` on a dangling link exited 0, `test -e` exited 1, `find -xtype l` listed it.

Not reproduced here: the Windows `sort` row, so it is worded as an observation on CI runners.

Gaps closed: the `cd` form for a job, the condition kept in the `$!` remedy and its trigger in the
situation cell, duplicate names in a keep list, where the list files live, exit 1 as the good
result.

Gaps declined:
- An empty or malformed file that feeds the keep list, and the `rm` command itself: they depend on
  the task, not on the partition the row teaches.
- What to do after the `kill`, and pollers with children of their own: judgement left to the script;
  the row says that `kill` reaches only the jobs.
- Why the `exec` form works: the row gives the form to copy.

- [x] `skill_decisions.py show` run before the first edit; no rejected or removed decision is
      reversed. The `\t` row is about GNU grep on the local shell; d-20261106-b5e25601 is about BSD
      grep.
- [x] RED: coverage check of the pre-edit text (`git show HEAD:<path>`): every added rule's key term
  has zero hits. A behavioural RED cannot fail honestly on this machine, because its memory store
  teaches these lessons.
- [x] GREEN: one application probe on `opus` (effort medium), the edited rows pasted inline, with a
      `Skill gaps` section; all four answers followed the rows and quoted them.
- [x] The changed rows were probed again on the same tier; no undecided gap is left.
- [x] `skill_decisions.py check` reports 0 findings; the width, fence and backtick check and the
      non-ASCII check over the added lines printed nothing; every table row has two cells.
- [x] The skill was over 10,000 on-invoke tokens before this change and still is; it was not split
      here.
- [x] No session narrative, private name, host or path was added.
- [x] Decisions: none - the rows state measured shell behaviour, and no alternative was weighed
- [x] Weak tier: the same text on `haiku`, text only, 8 questions over the changed text of this
      group, 8 answered as the text says, each with a quote found in the text. Gaps it named are
      limits the text states or choices left to the reader; none asked for a change.
