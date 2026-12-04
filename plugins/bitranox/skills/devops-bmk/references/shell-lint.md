# devops-bmk: the `.sh` shell-lint gate

Part of the `devops-bmk` skill; start at its `SKILL.md`, which routes here.

**The `.sh` shell-lint gate's settings (know these before "fixing" a diff).** bmk runs
`shfmt -d -i 4 -bn -ci` and `bashate --max-line-length=<N> --ignore=<codes>`, taking `N` and the
codes from `[tool.bashate]` in `pyproject.toml` (`max-line-length`, `ignores`); with no such section
it warns and uses 120 and `E003`. Every flag matters: shfmt with the right indent but without
`-bn` (binary operators like `&&` and `|` may start a line) or `-ci` (indent switch cases) still
yields a rejected diff. And `bashate` itself reads NO config file, so run by hand without those
flags it falls back to its 79-char default and flags lines the gate accepts. Reformatting to your
local defaults instead of these values is the usual cause of "passes locally, fails the gate".
To reproduce the stage, run `shfmt -i 4 -bn -ci -w <file>`, confirm `shfmt -d -i 4 -bn -ci <file>`
prints nothing, then run `shellcheck -S warning -x <file>` (the gate's severity and its
`source` following) and
`bashate --max-line-length=<N> --ignore=<codes> <file>` with those values.

**Which `.sh` files it lints.** Inside a git work tree: every `.sh` git tracks (even one under an
ignore pattern) plus every untracked one no `.gitignore` excludes. Outside a work tree, or where
the enclosing repository ignores the project directory, it walks every `.sh` below the project.
Either way it skips virtualenvs (`.venv*`), `node_modules`, `.git` and nested checkouts (a
directory holding a `.git` directory or a `gitdir:` file: a nested clone, a submodule, a linked
worktree). The PSScriptAnalyzer stage picks its `.ps1` files the same way. So keep scratch and
debug scripts outside the project (a session scratch directory), and say so in every subagent
brief that may run the gate. When the stage is red on a `.sh` you never edited, ask git what it
is before touching it: `git ls-files --error-unmatch <path>` exits 0 for a tracked file (the
project's own script: fix it, or raise it with its owner), while `git status --porcelain <path>`
showing `??` marks an untracked stray (a leftover of yours or a peer's: move it out or delete it
if it is yours, never reformat it to pass).
