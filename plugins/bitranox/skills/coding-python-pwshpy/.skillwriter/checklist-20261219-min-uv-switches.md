# Review checklist - pack runner: uv minimum and update, switch names, `--`, uv cache buckets (2026-12-19)

Change: the pack section says what the runner does with the uv it finds (`uv self update` at every
start, a current uv installed when the found one is below the packed minimum, exit 127 when that
install fails or `-PwshPyNoInstallUv` was given, no check and no update under `--min-uv none`),
adds the `--min-uv` example, spells out every runner switch on both runners, states that the first
`--` ends the runner's switches (`-- --` for a literal one, quote every `--` from PowerShell), and
names uv's cache buckets in the elevated cache check. Frontmatter unchanged. Twin:
pwshpy `skills/using-pwsh/SKILL.md`, same text (`repo-gate.py --mirror-of .`: in sync).

- [x] Decisions: none - the text documents the runner's shipped behaviour; no rule of the skill's own
- [x] Ledger read (`skill_decisions.py show coding-python-pwshpy`, both forms): no entries.
- [x] Every claim checked in the pwshpy source: switch list `pack_runner.ps1` 2606-2611 and
      `pack_runner.sh` 7-27; `--` handling `pack_runner.ps1` 2599-2603 (the first `--` ends the
      switches and is kept only after a script argument); too-old uv, install and 127, and
      `-PwshPyNoInstallUv` meaning no update and no install, `pack_runner.ps1` 1136-1170; cache refusal
      and exit 127 `pack_runner.ps1` 2806, `pack_runner.sh` 1542, buckets judged one level deep
      (`-ChildrenOnly`, `find -mindepth 1 -maxdepth 1`); `--min-uv` help `adapters/cli/commands/pack.py`
      57-65 (`none`: no version check, no update).
- [x] Executed: pwsh 7 on Linux, a script printing `$args`: `& ./t.ps1 -- --` gives one `--`,
      `./t.ps1 -- -- x` (no `&`) gives `--` and `x`, `& ./t.ps1 "--" "--"` gives both, a `--` inside
      a splatted array passes unchanged. The bucket tests of both runners go RED with the bucket check
      removed (mutation_arm KILLED on `.sh` and `.ps1`).
- [x] RED, old text, haiku and opus, headless (`--setting-sources project`, no tools): Q1 uv update,
      Q2 `--min-uv`, Q3 forwarding words past the runner, Q4 cache check all NOT STATED on both tiers;
      Q5 switch spelling guessed from "...".
- [x] GREEN, new text, haiku and opus, six questions: all answered with a verbatim quote. Gaps from
      GREEN closed: when 127 replaces the install, whether `--min-uv none` updates, whether a second
      `--` needs quoting and whether the drop is only after `&` (measured above, text widened to "with
      or without `&`"). Re-probe of those four questions on both tiers: all correct with quotes. A
      further haiku re-check of `-PwshPyNoInstallUv` with an old uv: "No. The run ends with exit
      code 127", quoting the new sentence.
- [x] Gaps declined: the exact stderr text of the 127 stop (the runner's message is in its code and
      `--help`, a skill need not repeat it); a pinned `-PwshPyUv` below the minimum and the Windows
      installer's download tool (outside this change, unchanged text); the order of update and
      install ("still older" in the new sentence states it).
- [x] Width and fence check over the added lines: no added line over 100 columns, ASCII only, no
      fence opened.
- [x] Present tense only, no version history; no host addresses or private paths added.
