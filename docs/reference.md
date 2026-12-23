# Reference

This chapter answers: every knob, file, environment variable, and command the plugin reacts to,
plus the quirks worth knowing. Everything here is current shipped behavior; the chapters before
it explain when and why to use these.

Paths below use `<plugin>` for the installed plugin root
(`~/.claude/plugins/cache/bitranox-skills/bitranox/<version>`). In a session you normally ask
Claude ("view my memory settings", "dream nap") rather than run these by hand - Claude resolves
the paths itself.

## Config knobs

All knobs live in one machine-local file, `~/.claude/.bitranox-memory.json`, managed via
`/bitranox:meta-memory-settings` (`settings.py view | set <key> <value> | reset`). Never
hand-edit it; the CLI validates keys and values. Every knob is a USER decision: the defaults are
the recommended state, a choice is recorded once and never re-asked, and `reset` restores all
defaults.

| Key | Values | Default | What it controls | Change it when |
|---|---|---|---|---|
| `dream_mode` | `propose`, `auto`, `off` | `propose` | propose: applies private-memory consolidation and CLAUDE.md consolidation (backed up, reported per file, only where an ancestor covers the rule) and routes skill changes to a self-PR; a misplacement re-home to the tree top is proposed with its cost (the bytes it adds to the top block), not applied. auto: also ships skill changes without asking, and applies that re-home, printing its cost. off: no dream nudges; a manual run of any dream skill, the cross-tree ones included, consolidates private memory only (no CLAUDE.md edit, no skill change) and proposes that re-home with its cost, as propose does. | `auto` once you have watched a few dreams and trust how they reshape your store; `off` if you want no consolidation prompts and consolidate only when you run a dream yourself. |
| `privacy` | `open`, `walled` | `open` | open: secret/PII scrub only (memory is machine-local). walled: promotion/gathering also stays within one privacy domain. | `walled` when separate domains on this machine must not inform each other even in scrubbed form. |
| `promotion` | `corroborated`, `eager` | `corroborated` | corroborated: a model-inferred rule needs corroboration across dreams before reaching the tree top (which loads for every project under it); user-stated rules promote eagerly either way. eager: promote on first sight. | `eager` only if you want fast propagation and accept more noise at the always-loaded tree top (higher blast radius). |
| `skill_placement` | `lowest` | `lowest` | New skills live at the lowest scope that fits (a repo's own `.claude/skills/` extension before user scope); proposing to the public marketplace is always ask-first. | Leave it - the knob exists so the placement decision is recorded once instead of re-asked. |
| `nudges` | `true`, `false` | `true` | Session-start nudges (consolidation due, new-project bootstrap). | `false` when the session-start reminders are noise for your workflow; consolidation then runs only when you ask. |
| `track_private` | `false`, `true` | `false` | Git-track the memory (pointer blocks + `.claude-memory/`) on a PRIVATE repo. Public repos always gitignore both, regardless of this knob. | `true` only on a private repo where you want the memory versioned and portable with the code. |
| `context_window` | `0` = detect, or tokens | `0` | The window the context limit and the repeat-request spacing are measured against. Taken from the model family: opus, fable, sonnet, mythos and haiku 5 are treated as 1M, haiku 4.5 as 200K, unknown as 200K. That table was measured on one account tier and ASSUMES those families run 1M everywhere. | Set a real token count if your models run a smaller window than the table assumes - the symptom is the checkpoint request never appearing at all, because the threshold sits above what your session can reach. |
| `context_handover_pct` | 1-99 | `70` | Percentage leg of the context limit, which is `min(this percent of the window, context_handover_cap)`. On a small window it keeps a cushion; on a 1M window the cap usually bites first. | Lower it to reach the limit earlier; raise it only if the request interrupts work you routinely finish past 70%. |
| `context_handover_cap` | tokens (integer) | `400000` | Absolute leg of the context limit. Measured context-rot onset is around 300-400k tokens regardless of window size, which the percentage leg alone misses on a large window (70% of 1M is 700k). `CLAUDE_CODE_AUTO_COMPACT_WINDOW` (the `env` block of `~/.claude/settings.json`) holds the context limit (this cap when the cap is the smaller leg); the harness compacts about 33k below it and the checkpoint is requested about 10% before that. | Raise it if you routinely work well past 400k and judge the quality acceptable; lower it if long sessions degrade sooner than that for your work. Keep `CLAUDE_CODE_AUTO_COMPACT_WINDOW` equal to the resulting context limit. |
| `mcp_search` | `auto`, `off` | `auto` | auto: if a read-only memory MCP (e.g. `basic-memory`) covers the store, use it to sharpen cross-project recall; the keyword scan stays the base. off: keyword scan only. | `off` when an installed memory MCP misbehaves or you want the deterministic keyword scan alone. |
| `cross_tree_search` | `true`, `false` | `true` | May per-prompt recall scan OTHER knowledge trees? `false` walls recall into the current tree; cross-tree knowledge then moves only via explicit paths (`/bitranox:meta-collect-knowledge`, the crosstree dream). | `false` when independent trees (say, two clients) must not see each other's notes. |
| `discovery_roots` | JSON list or comma-joined | `[]` (`$HOME`) | Filesystem roots walked to discover knowledge trees and other projects' stores. Empty derives your home directory at runtime. | Your projects live outside your home directory or span several filesystems. |
| `classifier_backend` | `off`, `jev` | `off` | Master switch for the opt-in text classifier (TypeSafe's Jev). `off`: no site calls it. `jev`: sites whose own knob is `shadow` send redacted text to `api.typesafe.ai` in a detached process and log Jev's verdict beside the regex's in `~/.claude/self-improve-audit/classifier-shadow-<UTC date>.jsonl` (one file a day, the last 30 days kept, 200 MB at most); no hook decision changes. A site set to `decide` sends the same text while the prompt or stop waits, and Jev's answer takes part in that hook's decision. Needs an API key (see `TYPESAFE_API_KEY`). | You want to measure whether Jev classifies a site better than its regex, and accept that the named fields (prompt, last assistant message, memory note) leave the machine with secrets replaced by `[REDACTED]`. |
| `classifier_model` | model id | `jev-latest` | The TypeSafe model id sent with every classifier request. | Pin a specific version when comparing runs across a model release. |
| `classifier_stop_signal` | `off`, `shadow`, `decide` | `off` | `shadow`: compare the Stop gate's learning-signal regexes - one yes/no question per signal family over the last user message, the reply it answered and the last assistant reply. `decide`: the keywords still block on their own; a turn they leave quiet is asked while the stop waits (1.5 s at most) and blocks when a correction, lasting rule, self-admitted miss or realization scores 0.8 or more (an approval alone never blocks, and a correction only after a typed prompt of 40 characters or more); when Jev does not answer, the keyword verdict stands. Each decide turn logs one comparison row naming the path that decided. | Together with `classifier_backend = jev`: `shadow` to collect a comparison for the Stop gate, `decide` to let Jev catch the learning signals the keywords miss, at up to 1.5 s on a quiet stop. |
| `classifier_skill_router` | `off`, `shadow`, `decide` | `off` | `shadow`: compare the skill router - a new-task question plus one choice over the session's installed skills, beside the keyword match. `decide`: for a typed prompt, ask that question while the prompt waits (1.5 s at most) and nudge Jev's one pick, or nothing when it picks nothing; the keyword match nudges only when Jev does not answer (timeout, HTTP error, no key, malformed answer) or picks a skill the session may no longer have (from the project's cached skill list, and not this plugin's own). The notification of a background command that failed is decided the same way (a silent Jev nudges nothing there, since the keyword match scores no machine turn); every other background-task notification is nudged as with `off`, but still sent to Jev in the background as with `shadow` and its answer logged, so a later decision on those has data. Each decide prompt logs one comparison row naming the path that nudged. | Together with `classifier_backend = jev`: `shadow` to collect a comparison for the router, `decide` once you prefer Jev's picks to the keyword match and accept a wait of up to 1.5 s on each prompt. |
| `classifier_recall_rerank` | `off`, `shadow`, `decide` | `off` | `shadow`: compare recall's keyword ranking - one request per (prompt, memory note) pair over the keyword shortlist of up to 30 notes. `decide`: those requests are asked all at once while the prompt waits (1.5 s at most), and recall injects only the notes Jev scores at 0.9 or more, best first, up to 4, whether or not the keyword ranking picked them. When Jev scores every note lower or does not answer, nothing is injected: the keyword ranking is not a fallback. Each decide prompt logs one comparison row naming the path. | Together with `classifier_backend = jev`: `shadow` to collect a comparison for recall, `decide` to inject only what Jev judges relevant, at up to 1.5 s on each prompt that matches any note. |
| `classifier_subagent_signal` | `off`, `shadow`, `decide` | `off` | `shadow`: compare the subagent learning capture - two yes/no questions (a self-admitted mistake, a newly understood root cause or lesson) per assistant message of a finished subagent, the last 12 at most, beside the verdict its patterns reached (strict, broad-only or none). Nothing acts on the answer. `decide`: Jev decides what is buffered, asked in parallel while the subagent's stop waits (1.5 s at most), at 0.8 or more; a message Jev does not answer, or beyond the 12, falls back to the strict patterns only. Each decide stop logs one row naming the path. | Together with `classifier_backend = jev`: `shadow` to measure how often the capture's broad-only matches are learnings at all, `decide` to buffer what Jev finds instead of the broad matches. |
| `classifier_skills` | `off`, `shadow` | `off` | With `classifier_backend = jev` and this set to `shadow`, the skill steps wired for Jev shadow send their items to Jev beside the agent's own judgment and log both to `~/.claude/self-improve-audit/jev-skill-shadow-<UTC month>.jsonl`; nothing acts on Jev's answer. SENT, each redacted and capped: the hook and body of every fact in the swept tree(s), other projects' note texts, guard commands with their error output, code lines, CLAUDE.md section bodies. | Together with `classifier_backend = jev`, to consent to sending those skill-step items to TypeSafe for a shadow comparison. |
| `tmp_prune` | `on`, `dry-run`, `off` | `on` | On SessionStart and on every Stop, at most once an hour across all sessions on the machine, start a detached prune of the temp dir. It deletes a session's scratch dir (`<temp>/claude-<uid>/<project>/<session-id>/`) once no live session in `~/.claude/sessions` carries that id and neither the dir nor its transcript changed for a day, and any other dir the user owns directly in the temp dir once nothing inside changed for seven days. Either is kept while a process holds a file in it, while it holds a socket or FIFO, or when another filesystem is mounted inside it; `pytest-of-*` is left to pytest. `dry-run` decides the same but deletes nothing. Each run appends a line to `~/.claude/self-improve-audit/tmp-prune.log.jsonl`. | `dry-run` to see what it would delete before trusting it (run `python3 <plugin>/hooks/tmp_prune.py --json` for the list), `off` if you park files in the temp dir that must survive a week untouched. |

## Sentinel files (all under `~/.claude/`)

All three are absent by default; absent is the normal state.

| File | Default | Effect when present | Who creates it, and when |
|---|---|---|---|
| `.bitranox-memory.json` | absent | The config above; once it exists it is authoritative | The settings CLI, on your first knob change (never created by hand - the CLI validates keys and values) |
| `.bitranox-ci-watch-gate` | absent | The post-push CI **gate** blocks a turn ending with an unchecked push (up to 3 reminders per push, shared by pushes left unchecked together, then it releases and says so). The push NUDGE is always on and needs no sentinel | You, by hand (`touch ~/.claude/.bitranox-ci-watch-gate`), when you want forgetting a CI check to actually stop you rather than just remind you |
| `.bitranox-no-autoupdate-nudge` | absent | Dismisses the session-start auto-update reminder without enabling auto-update | You, by hand (`touch ~/.claude/.bitranox-no-autoupdate-nudge`), when you want the reminder gone but do not want auto-update |

## Environment variables

Every variable below defaults to UNSET, which is the correct state for normal use - the plugin never
sets them for you, and a regular user never needs any of them. The hook switches
(`BITRANOX_HOOKS_OFF`, `BITRANOX_MEMORY_WRITES`, `BITRANOX_SKILL_WRITER`, `BITRANOX_MEMORY_ENGINE`,
`BITRANOX_CI_WATCH`) must be in the environment of the shell that LAUNCHES Claude Code (hook
processes inherit the session's environment; exporting inside a session's Bash command does not
reach the hooks, while a `/reload-plugins` keeps the launch environment).

| Variable | Default | Effect when set | Who sets it, and when |
|---|---|---|---|
| `BITRANOX_HOOKS_OFF=1` | unset | Kill-switch: EVERY plugin hook (a `run-python.sh --hook` launch) exits immediately (one-line skip notice to stderr). No recall, no router, no capture gate, no nudges - and no guards, so the safety net is off too | Plugin developers only, at session launch, while debugging the hook stack itself. Never for normal use. A deliberate `bash run-python.sh <script>` call (no `--hook`) is not a hook and runs regardless |
| `BITRANOX_MEMORY_WRITES=off` | unset | Every memory write path refuses with one line and exit 2: the engine's write verbs and its library write functions, `factedit apply`, the `memory_add` and `contrib_add` tools, `contrib_queue add`, `reconcile_memory_index.py` archive, `migrate_memory.py --apply`/`--restore`, `migrate_to_slug_store.py --apply` and `statusrot.py clear`. The self-heal, the self-improve, dream, audit and new-project nudges stay quiet. Recall, the router and every guard keep running. Only the exact value `off` counts | A harness that runs headless sessions it must not let write the shared store (meta-skill-ab-test sets it per arm). Never for a normal session: a lesson learned under it is lost unless the harness records it |
| `BITRANOX_SKILL_WRITER=1` | unset | The skill-edit guard admits `SKILL.md` writes for the whole session | Skill authors, at session launch, for an extended authoring session. Usually unnecessary: running `bitranox:meta-skill-writer` issues a receipt (8-hour TTL) that admits the edits without the env var |
| `BITRANOX_MEMORY_ENGINE=1` | unset | The store-edit guard admits DIRECT writes to pointer blocks and `.claude-memory/` via file tools | Store maintainers, at session launch, only for deliberate store surgery (migration, manual repair). Normal memory writes go through `memory_engine.py`, which is never blocked - so routine use never needs this |
| `BITRANOX_CI_WATCH=1` | unset | Both halves of the post-push CI watch are off: no nudge naming the sha after a push lands, and the Stop gate stays silent even when opted in via `.bitranox-ci-watch-gate` | You, at session launch, when you are pushing somewhere whose CI you deliberately are not watching (a docs-only branch, a repo whose runners are down). Leave it unset otherwise: the nudge only injects context and is what supplies the sha |
| `BITRANOX_RUN_PYTHON_STRICT=1` | unset | A hook launch (`run-python.sh --hook`) also fails loud: exit 3 plus a stderr line when the shim cannot run the script (missing script, no Python 3.14 or newer, unexpected shell) instead of exit 0. A call without `--hook` is loud by default, with exit 2 | Hook authors, while debugging a registration. Never needed on a CLI call, which is already loud. Hooks stay fail-open by default - a hook must never wedge a turn |
| `TYPESAFE_API_KEY` | unset | The classifier's API key; takes precedence over the keyfile `~/.credentials/typesafe.key` (owner-only, mode 600; a keyfile others can read is refused). | You, only if you prefer an env var to the keyfile. The keyfile is recommended: hooks inherit whatever environment Claude Code was launched with, and the file works for every launch path. Get a key at https://console.typesafe.ai/keys |
| `BITRANOX_CLASSIFIER_BASE_URL` | unset | Points the classifier at another API base URL - honoured ONLY for a loopback host (`127.0.0.1`, `localhost`, `::1`), so it cannot send the key elsewhere | The test suite, to reach its local fake API. Never needed for normal use |
| `CLAUDE_CONFIG_DIR=<dir>` | unset | The plugin's state dir - nudge flags, audit logs, dream watermarks, the contribution queue, the classifier's shadow log - becomes `<dir>/self-improve-audit`, with no fallback to `~/.claude/self-improve-audit`, which every other mention of that path in these docs means. An empty or blank value counts as unset | Claude Code's own variable, set when you launch it against another config dir. meta-skill-ab-test sets it per arm, so an arm never reads or writes your real state |

## Per-checkout git config

| Key | Default | Effect when set | Who sets it, and when |
|---|---|---|---|
| `bitranox.reformatMdTables` | unset (formatter on) | `false` (or `no`/`off`/`0`): the reformat-md-tables hook never realigns a markdown file of this checkout, on Write/Edit or after a shell command | You, once, inside an UPSTREAM checkout whose docs follow someone else's style: `git config bitranox.reformatMdTables false`. Per checkout, never committed |

## Command-line surface

**The memory engine** - `python3 <plugin>/hooks/memory_engine.py <subcommand>` - is the single
write path to the store. Fail-loud: success prints an explicit line; a refusal prints
`! refused: ...` and an input or usage error prints `! error: ...` on stderr, both exit 2. Only
the three check verbs exit 1, when their answer is no: `lint --tree` when it reports anything,
`topics-show` when the tree has no topic list, `topics-stale` when the level is stale.

| Subcommand                                                                                                                               | Success line                                                                 |
|------------------------------------------------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------|
| `add --proj <cwd> --title T --hook H [--type feedback\|project\|reference\|user] [--body\|--body-file] [--source ..] [--pin] [--slug s]` | the fact's slug                                                              |
| `amend-pinned --proj <cwd> --slug s [--title T] [--hook H] [--body-file f] [--source ..]`                                                | the fact's slug                                                              |
| `move --slug s --from-level <dir> --to-level <dir> [--force]`                                                                            | `moved <slug>: <from> -> <to> (<direction>)`                                 |
| `relocate --slug s --from-level <dir> --to-level <dir> [--force]`                                                                        | `relocated <slug>: <from> -> <to> (...)`                                     |
| `rename --level <dir> --slug s --to-slug s2`                                                                                             | `renamed <slug> -> <slug2> at <dir>`                                         |
| `retitle --level <dir> --slug s --to-title T`                                                                                            | `retitled <slug> -> '<title>' at <dir>`                                      |
| `heal --proj <cwd>`                                                                                                                      | `healed N file(s) across M level(s)`                                         |
| `set-scope --proj <level> --scope "..."`                                                                                                 | `scope updated: <file>`                                                      |
| `topics-show --proj <dir> [--json]`                                                                                                      | `tagger: ...` and one `<topic> - <meaning>` line each; exit 1 without a list |
| `topics-set-list --proj <dir> --from-file <json>`                                                                                        | `topic list updated: N topic(s), tagger T`                                   |
| `set-topics --proj <dir> --slug s --topics a,b\|--universal\|--clear` or `--batch <jsonl>` `[--dry-run]`                                 | `set topics on N fact(s); M unchanged`                                       |
| `set-level-topics --proj <level> --topics a,b`                                                                                           | `topics updated: <level>`                                                    |
| `set-top-topics --proj <tree top> --topics a,b` (the user's decision only)                                                               | `topics updated: <tree top>`                                                 |
| `topics-stale --proj <level>`                                                                                                            | `fresh` (exit 0) or `stale: <why>` (exit 1)                                  |
| `render-topics --proj <dir> --scope tree\|chain [--dry-run] [--json]`                                                                    | `render-topics (<scope>): N managed fact(s); changed N level(s)`             |
| `ensure-memory-structure --proj <cwd>`                                                                                                   | `created N file(s) up the chain`                                             |
| `lint --tree <dir>`                                                                                                                      | `TOTAL over-cap hooks: N \| ...`                                             |
| `tree-top --proj <dir> [--json]`                                                                                                         | `top: ...` / `store: ...`                                                    |
| `ensure-all-trees [--apply]`                                                                                                             | per-tree report (dry-run without `--apply`)                                  |

`add` upserts: the same `--slug` updates the fact in place (provenance merged, pin kept). It also
lints the hook - a warning appears when the hook exceeds the soft length cap or has no trigger
phrase ("lead with WHEN it applies"). `add` REQUIRES a hook, so it is not the way to correct a
title: `retitle` changes the pointer's link text alone, and `amend-pinned --title` is the one route
to a pinned fact's title, which `retitle` refuses by design.

Topics change only through the topic verbs. Every write of a level's descriptor (`set-scope`,
`add --scope`, and a level setup that moves a legacy `CLAUDE.md` scope block) passes one gate: it
keeps the stored `TOPICS:` line when the new text has none, and refuses a text that brings or
changes the line, an empty one included, before anything is written. A legacy block whose
`TOPICS:` line does not parse refuses `set-scope`, `add` and the level setup until that line is
fixed by hand; `ensure-memory-structure`, `heal` and `ensure-all-trees --apply` leave such a level
as it is and name it on a `! refused level, left untouched: ...` line (exit code unchanged).
`add` refuses to create a fact whose body carries a `topics:` line, and a cross-tree `relocate`
drops the line from its copy with a `~ note:`. `set-topics --batch` refuses, as an input error, a
line over 4096 bytes, more than 5000 rows, a slug named twice, a line that is not UTF-8 and a line
that is not a row object.
`set-topics --clear` works on a pinned fact; tagging one is refused. `set-topics --dry-run` also
runs under `BITRANOX_MEMORY_WRITES=off`. A `--topics` value that is no topic list is a usage
error. A level reached through a symlink is named by its own path below the tree top. `add`,
`set-scope`, `move` and `relocate` refuse a level whose path crosses a directory every walk over
the tree's levels prunes (`.git`, `node_modules`, `target`, a virtualenv such as `.venv-3.12`,
the store, ...): one name rule, `uuid_store.is_non_level_dirname`, shared by every such walk.

A fact bound to a topic, with `title:` and `description:` in its body and no line pinned or
legacy (`uuid:`) at any level, is placed by topic: `render-topics` gives it one line at each
level that has one of its topics while no level above it does, and one at the tree top when none does. `--scope tree` renders
every level; `--scope chain` only the levels from `--proj` up to the tree top, adding no line
below a level that holds it and dropping such a lower copy. `--dry-run` writes nothing and takes
no lock. One level's block may hold at most 1 MiB of lines; a render, `add`, `amend-pinned`,
`retitle`, `rename`, `move` or `relocate` that would leave a block past it AND larger than it is
now is refused before writing and names the route that frees the bytes, so a write that does
not grow an over-full block still goes through. Such a
fact is refused by `move`, `relocate` and `add --pin`, and by `add` from a level holding no line
of it; `rename` and `retitle` change every line of it. `set-topics` refuses to bind a fact whose
line cannot be rendered yet (no `title:` or `description:`, a line that differs from its body, a
legacy `uuid:` pointer), naming the repair; un-binding collapses its lines to one at the tree
top. The full contract is in `meta-self-improve`'s `references/memory-backend.md`.

**Consistency audit**:
`python3 <plugin>/skills/meta-self-improve/reconcile_memory_index.py --check <dirs...>` (a level
dir or an altitude chain) - must end `TOTAL problems: 0`; consolidations verify with it. It also
reports a `repeated line` (a fact placed by topic held at a level and again above it), which
`render-topics --scope chain` drops. `--check-tree <anchor>` runs the same audit tree-wide and
must end `TOTAL tree problems: 0`; for facts placed by topic it reports `render drift` (lines
missing, differing from the body, or placed elsewhere, repaired by `render-topics --scope tree`)
and `the placement by topic could not be checked` when the render would refuse. `--archive <slug>
<level>` forgets a fact; for one placed by topic it drops the other levels' lines, then moves
the body and drops the line at `<level>` (a failed write there moves the body back).

**Dream scheduling**: `python3 <plugin>/skills/meta-dream-tree/dream_state.py due|mode [cwd]` -
query whether a consolidation is due, or print the effective dream mode; `dream_state.py done
[cwd] --kind nap|tree [--dream ID] [--jev-skip SITE=REASON]` marks one done (a tree dream only
once each of its Jev shadow sites has rows for that id or a skip reason). `dream_state.py
nap-decline [cwd] --by user` records that the user declined an owed post-compaction nap: the Stop
gate stops blocking on it until the next compaction owes a new one, while the obligation itself
stays until `done`.

**Generated artifacts** (contributors): `python3 <plugin>/hooks/build_skill_triggers.py` rebuilds
the router map, `python3 <plugin>/hooks/build_skill_docs.py` rebuilds the
[skill catalog](skills.md); both support `--check` and are enforced by pytest sync tests.

## Model-callable tools

A hooks module (`hooks/mods/register.ts`, listed under `"modules"` in `hooks.json`) gives the model
five tools, each relayed to `hooks/mod_bridge.py`, which answers with one JSON envelope. A refusal
comes back as an ordinary result with `ok: false`, the kind and the reason, and nothing written. A
call that could not run at all (the bridge failed, timed out or answered with exit code 2) reaches
the model as a tool error instead.

| Tool | Effect | Refuses |
|---|---|---|
| `mcp__bitranox__backlog_list` | Lists the items of the repo's `OPEN-WORK.md` (open by default) as data; a `due` line above them names each open item whose `due:` time has passed | A `state` other than open, closed or all, and a directory outside a repository; a missing file returns an empty list with a note |
| `mcp__bitranox__backlog_add` | Adds one item (rank, origin, text, size, open, next, and an optional `due` date or UTC instant for a time-gated check), creating the file if absent | A directory outside a repository, a rank that is not 1 to 999999 or that any line already uses (closed included), a bad origin, raised or due date, an empty field, a field with a line break, a tab or another control character, text a UTF-8 file cannot hold, or a field that contains a ` \| size: ` style label separator |
| `mcp__bitranox__backlog_close` | Closes one solved item by rank by DELETING its line; returns the line and reason | A directory outside a repository, an unknown rank, an already closed item, a rank that labels several open lines, and an empty or multi-line reason |
| `mcp__bitranox__memory_add` | Writes or updates one curated memory fact at a level (default: the session cwd) | A level that is not a directory, a bad type, an over-long hook, an empty body, a new fact whose body brings a `topics:` line, a level whose legacy `CLAUDE.md` scope block has a `TOPICS:` line that does not parse, a bad or colliding slug, a pinned entry, an excluded level |
| `mcp__bitranox__contrib_add` | Queues a contribution (what, target, why) for the next dream | An empty or multi-line `what`, `target` or `why`; a duplicate or already-shipped entry is not a refusal but returns `queued: false` with the reason |

`memory_add` writes like the CLI's `--proj`: a `level` with no memory store yet creates a new tree
top there, and a level without a pointer block is scaffolded.

| Requirement          | Detail                                                                                                                                                |
|----------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------|
| Claude Code 2.1.259+ | 2.1.242 to 2.1.258 log a load error for the module and skip the tools; older builds ignore the `modules` key. Every classic hook works on all of them |
| Windows with WSL     | Point `CLAUDE_CODE_GIT_BASH_PATH` at Git Bash so a bare `bash` does not resolve to the WSL one                                                        |

## Demo commands

```text
/bitranox:meta-memory-settings        view or change the knobs
/bitranox:meta-dream-nap              quick consolidation of the current chain
/bitranox:meta-dream-tree             full consolidation of this knowledge tree
/bitranox:meta-dream-crosstree        the occasional cross-tree pass
/bitranox:meta-collect-knowledge      gather relevant knowledge from other projects
"remember: always X"                  capture a rule on the spot (Stop gate + meta-self-improve)
"pin that rule"                       make a captured rule a binding iron rule
```

## Quirks

- **Update vs reload**: `/plugin marketplace update` serves NEW sessions; a running session keeps
  its version until `/reload-plugins`. Details in [installation.md](installation.md).
- **Windows without Git Bash**: the command hooks are skipped silently (never an error); skills
  still work when invoked. The PreToolUse guards are off as well, and that is not silent:
  `hooks/hook-server.cmd` finds no Git Bash, writes one stderr line and exits 1, so the hook
  server never connects and Claude Code records a non-blocking hook error for every matched tool
  call, which still runs. What Claude Code shows the user for that error has not been measured.
  The heartbeat check is a command hook itself, so it cannot run there to explain the error.
  Details in [installation.md](installation.md).
- **The PreToolUse guards run in an MCP server**: `/mcp` shows it as `plugin:bitranox:hooks`.
  When it is not connected, tool calls run unchecked (fail-open) and the heartbeat check says
  "bitranox guards inactive: ..." once at the end of the turn. `--strict-mcp-config` or a managed
  `allowedMcpServers` / `deniedMcpServers` policy that does not allow the server keeps it from
  starting; a running session keeps the server it started with until the session restarts. An
  answer over 8 MiB comes back as an error (the call runs, the check reports it); an answer that
  arrives after Claude Code's hook timeout makes Claude Code drop the connection, and the next
  call starts the server again. Its per-session heartbeat files live under
  `<config>/bitranox/hook-server/` (`<config>` is `CLAUDE_CONFIG_DIR`, else `~/.claude`) and are
  deleted after 7 days without a write.
- **Guards judge the command they see**: a PreToolUse guard evaluates repo state when a command
  is submitted. A compound command that prepares state AND commits in one line is judged on the
  pre-command state - run the preparation as its own command first.
- **Skill authoring is gated twice**: `SKILL.md` writes need a fresh skill-writer receipt (issued
  by `bitranox:meta-skill-writer`, 8-hour TTL) AND that skill loaded by the editing agent itself, so
  a subagent cannot edit on its parent's receipt; `BITRANOX_SKILL_WRITER=1` set at launch bypasses
  both. In this repo the repo gate additionally requires the committed checklist artifacts. See
  [CONTRIBUTING.md](../CONTRIBUTING.md).
- **Description changes regenerate two artifacts**: the router map and the skill catalog are
  derived from skill descriptions; sync tests fail the suite until both are rebuilt.
- **Recall noise filtering is learned per project**: a word judged conversational filler in one
  project never suppresses recall in another.
