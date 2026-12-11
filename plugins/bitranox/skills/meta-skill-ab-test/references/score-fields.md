# What the `score` line's informational fields count

Supporting page of `meta-skill-ab-test` (SKILL.md lists the subcommands; `score` is one of them).
The text below is how `score` reads `subagents=`, `ideas=`, `suite=` and `gate=`.

Each `score` line also reads three fields from the arm dir; they inform, they never void. Each
field shows `-` when its own source is absent: `subagents=` when the arm has no `transcripts/`
dir, `ideas=` when it has neither `stream.jsonl` nor a subagent transcript, `suite=` when the
floor ran no suite step. `subagents=N(max M at once)` counts the arm's subagent transcripts
(`agent-*.jsonl` under `transcripts/`) and the most whose first-to-last timestamp spans overlap
at one instant (a background Agent call returns at once, so the stream alone cannot show
parallelism; `max 1` means no two spans overlapped). `ideas=1x2,3x1` reads idea 1 with 2
distinct marker lines, idea 3 with 1, and prints the first line of each idea below the arm.
Markers are read from the writing tool calls (Write, Edit, MultiEdit, NotebookEdit, a Bash
redirect or `tee`, into any file) in `stream.jsonl` and in the subagent transcripts, a call
found in both counted once, because `.bitranox/` is untracked and in no branch; a marker only
quoted in a prompt, a brief or a read-back does not count, a write by any other route
(`sed -i`, a script) is not seen, and `none` means the calls were read and hold no written
marker. `suite=` splits a failing acceptance suite by its log into
`does_not_compile(<code>x<error lines>,...; missing <symbols>)` and `tests_failed(<failed> of
<total>)` (from cargo's `test result:` lines or pytest's closing summary line, an error counted
as failed); plain `failed` is a non-zero exit its log explains neither way, and
`did_not_finish` a suite that timed out, could not start or was not placed. `gate=` reads the
floor's gate step from `floor-gate.log` the same way (`-` when no gate ran; a failed gate runs no
suite, so `suite=-` then). Either one reads `build_prerequisite_missing(protoc)` when a build
script failed (`failed to run custom build command`) and the log says protoc is missing (`Could
not find protoc`, `failed to invoke protoc`, or a protoc path with `No such file or directory`),
checked before the rustc codes: the worktree lacked a tool, so the arm's code was never compiled,
unlike `does_not_compile`. Only protoc is recognised; another missing tool reads `failed`.
