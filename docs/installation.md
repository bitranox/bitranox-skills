# Installation

This chapter answers: how to install the plugin, how to keep it updated, what Windows needs, and
how to check that everything is running.

## Install

```text
/plugin marketplace add bitranox/bitranox-skills
/plugin install bitranox@bitranox-skills
```

**Install at user scope** (the default for `/plugin install`). This matters for the memory: the
self-learning routes each lesson to the layer where it belongs - a project rule into that project,
a cross-project rule higher up. That only works if the skills and their hooks run in every
project. A project-scoped install would confine the capture gate and the layered memory to a
single repo, and cross-project learning would be lost.

### Alternative: install the skills as a Python package

For a machine where a marketplace is unwanted, or where a pinned version matters, the same skills
ship on PyPI:

```bash
uv tool install bitranox-skills
bitranox-skills install
```

`install` copies all 100 skills into `~/.claude/skills/`, where Claude Code loads them as personal
skills. Existing directories are left alone unless you pass `--force`; `--dry-run` prints the plan
and writes nothing; `--dest` points somewhere other than the default. `bitranox-skills list` names
what is bundled and `bitranox-skills path` prints where it lives.

Two things this route does NOT give you, both of which the marketplace install does:

- **The hooks stay dormant.** They need entries in `settings.json`, and this command does not
  write your settings. `bitranox-skills path` prints the bundled `hooks/` directory so you can
  wire them deliberately. Launch each one the way the plugin's own `hooks/hooks.json` does,
  through `run-python.sh` with `--hook` before the script:

  ```json
  {
    "hooks": {
      "SessionStart": [
        {
          "hooks": [
            {
              "type": "command",
              "command": "bash \"<hooks dir>/run-python.sh\" --hook \"<hooks dir>/session-start.py\""
            }
          ]
        }
      ]
    }
  }
  ```

  `--hook` is what makes a hook fail open: without it, a script the shim cannot run (moved,
  no Python 3.14 or newer found) exits 2, which Claude Code reads as a BLOCK on a PreToolUse or Stop event, and
  the `BITRANOX_HOOKS_OFF` kill-switch does not silence it. Always keep `--hook` in a hook
  registration - it is the difference between a silent skip and a blocked turn. `hooks/hooks.json`
  lists every event, matcher and script to copy.
- **No auto-update.** A new version arrives when you run `uv tool upgrade bitranox-skills` and
  then `bitranox-skills install --force`, not on its own.

The package version equals the plugin version, so `bitranox-skills==5.293.0` and the
marketplace's 5.293.0 are the same skills.

## Enable auto-update (recommended)

By default the marketplace updates only when you run `/plugin marketplace update bitranox-skills`.
To get fixes and new skills automatically, turn on auto-update - a one-time opt-in (a plugin
cannot set this for you; it is a user/admin choice):

- **UI:** `/plugin` -> **Marketplaces** -> `bitranox-skills` -> **Enable auto-update**, or
- **settings.json** (`~/.claude/settings.json` for you, or `.claude/settings.json` for a team):

  ```json
  {
    "extraKnownMarketplaces": {
      "bitranox-skills": {
        "source": { "source": "github", "repo": "bitranox/bitranox-skills" },
        "autoUpdate": true
      }
    }
  }
  ```

Auto-update runs **at startup**: it refreshes the marketplace and updates installed plugins, then
asks you to run `/reload-plugins`. Until you enable it, the session start shows a one-line
reminder; that reminder silences itself once auto-update is on. To dismiss it without enabling,
create an empty `~/.claude/.bitranox-no-autoupdate-nudge` file.

## How an update reaches your sessions

The marketplace clone and the plugin cache are machine-global, so one
`/plugin marketplace update bitranox-skills` updates them for the whole machine:

- **New sessions** pick up the new version automatically.
- **A session that is already running** keeps the version it started with until you run
  `/reload-plugins` in it (or restart it). Updating alone does not change a live session.
- **The hook server** (the MCP server `plugin:bitranox:hooks` that answers the PreToolUse
  guards) is started once per session. A running session keeps the server it started with until
  the session restarts; whether `/reload-plugins` restarts it has not been measured, so restart
  the session after an update that changes the guards.

## Python 3.14 or newer

The hooks run on the machine's own Python, not one the plugin installs, and they need **Python
3.14 or newer**. The hook launcher (`hooks/run-python.sh`) takes `python3` when it is new enough,
and otherwise looks for `python3.15`, `python3.14`, `py -3.15` and `py -3.14` by name, so a 3.14
installed beside an older system Python is found. If none qualifies, every hook is skipped with
one stderr line naming what it found, for example `needs Python 3.14 or newer, found only python3
3.12.3`; nothing errors a turn, but no guard fires and nothing is captured until a 3.14 is
installed. Skill scripts run through `uv run` fetch a 3.14 themselves.

## Windows: install Git for Windows

On macOS and Linux everything works out of the box. On **Windows**, install
[Git for Windows](https://gitforwindows.org/) so Claude Code has **Git Bash**. The skills and
their Python helpers run fine either way, but every hook is launched through a small bash shim
(the same pattern Claude Code's own official plugins use). Without Git for Windows, Claude Code
falls back to PowerShell and the command hooks are simply skipped - they never error a turn, but
the capture gate will not nudge you and the guards will not fire. The PreToolUse guards, which run
in the hook server, are off too, and that one is not silent: the launcher `hooks/hook-server.cmd`
finds no Git Bash, writes one stderr line and exits 1, the server never connects, and Claude Code
records a non-blocking hook error for each matched tool call (the call still runs). What Claude
Code shows you for that error has not been measured. With Git for Windows installed, everything
runs normally; you can also run any skill manually at any time.

There is a second, independent Windows path worth knowing about, because it bites even when Git
Bash is present: Claude Code routes the model's shell commands through the `PowerShell` **tool**
where that tool is enabled, and registers no `Bash` tool at all on a Windows box without Git Bash.
A hook whose matcher named only `Bash` would therefore never run there. Every shell-inspecting hook
in this plugin matches `Bash|PowerShell`, and `hooks/tests/test_hooks_json_matchers.py` fails the
build if one is ever added that does not.

The shim is designed for **Git Bash** specifically. WSL and Cygwin bash are neither required nor
supported: they mount Windows drives differently and resolve a Linux `python`, which breaks the
native-path design. Claude Code invokes its own Git Bash, so this is normally a non-issue; if a
hook silently does nothing on Windows, check that `uname -s` under the hook shell reports
`MINGW`/`MSYS` (Git Bash) and not `*Microsoft*` (WSL), and that `CLAUDE_CODE_GIT_BASH_PATH` (if
set) points at Git Bash. The shim refuses to run under an unexpected shell rather than misbehave.

## Verify the install

- `/plugin` -> **Plugins** lists `bitranox` from `bitranox-skills`.
- Ask Claude to "view my memory settings": the knob table it prints (see
  [reference.md](reference.md)) proves the skills and their Python helpers run on your machine.
- Skills answer as `/bitranox:<skill>` - try `/bitranox:meta-memory-settings`.
- `/mcp` lists `plugin:bitranox:hooks` as connected. That server runs the PreToolUse guards; when
  it is missing or failed, tool calls run unchecked and the plugin says so at the end of the
  turn ("bitranox guards inactive: ..."). Starting Claude Code with `--strict-mcp-config`, or a
  managed `allowedMcpServers` / `deniedMcpServers` policy that does not allow the server, keeps it
  from starting.

Next: [setup.md](setup.md) for the first-session decisions.
