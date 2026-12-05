---
name: meta-skill-audit
description: Use when auditing or reviewing a whole catalogue of already-shipped skills for defects - stale claims, references that no longer resolve, instructions a reader cannot follow - rather than authoring or editing one skill. Also use before a release that touches many skills, when a skill's tool has moved on and the skill may not have, or on "audit the skills", "review the skill catalogue", "check the shipped skills".
---

# meta-skill-audit

Reviewing a catalogue of shipped skills is not the same job as writing one. There is no RED to
watch fail: the skill already exists, readers already have it, and what you are looking for is the
claim that has quietly stopped being true. For authoring and editing, use
`bitranox:meta-skill-writer` - this skill starts where that one ends.

**REQUIRED BACKGROUND:** `bitranox:meta-skill-writer`, whose "Watch for baseline contamination"
section explains the isolation this skill depends on.

## The two things that make an audit wrong

**Isolate from MEMORY, not from the plugin.** A reviewer running anywhere on a machine that holds a
curated memory store gets matching entries injected by the recall hook, which fires in every
directory and scans `discovery_roots` (the configured list UNION `$HOME`) regardless of cwd. It
then reports the skill as complete because IT knew the answer. Wall recall for the run and put the
room outside the knowledge tree, so the tree's `CLAUDE.md` cascade does not load either.

**The install unit is the PLUGIN, not the skill directory.** A skill legitimately points at sibling
skills and at the plugin's own hooks, and all of that ships together. Hand a reviewer one skill
directory and it reports every sibling reference as dangling. Measured: 5 of the first 6 findings
in a run framed that way were this one false positive.

## Run the deterministic checks first

Anything a script can decide, decide with a script: it covers the whole catalogue in seconds, it
cannot hallucinate a quote, and it costs nothing to re-run after every fix. Spend the reviewers on
what is left - claims that need judgement or a live tool to check.

```bash
# every shipped example must at least parse
python3 - <<'EOF'
import ast, pathlib
for p in pathlib.Path("skills").rglob("*.py"):
    if "__pycache__" in str(p): continue
    try: ast.parse(p.read_text(encoding="utf-8"))
    except SyntaxError as e: print("%s:%s %s" % (p, e.lineno, e.msg))
EOF
```

That snippet reads `.py` files only. Python fenced in the skills' Markdown (a `python` or `py`
block in a SKILL.md or a reference page) is parsed by the `fenced_python_syntax` check of
`script_prepass.py` (see "The pre-pass runs first" below), which accepts a dedented fragment, a
class-body method fragment and a doctest `>>>` block.

Worth the same treatment: JSON/YAML files that must parse, `CSS_PATH`-style asset references that
must resolve, relative links that must land on a shipped file, and the plugin's own mirror gate.
A real sweep found a shipped example with unescaped nested quotes that had never been executed -
one second of `ast.parse` over the catalogue, against several minutes of reviewer time per skill.

## Procedure

Launch every script below through the plugin's shim: `bash hooks/run-python.sh <script> [args]`.
The shim finds a working Python on every platform, and a mistyped script path prints one stderr
line naming the shim and exits 2 rather than reading as a clean run - this is already the default
for a CLI call with no `--hook` flag; `BITRANOX_RUN_PYTHON_STRICT=1` is only needed to force the
same loud behaviour on a `--hook` launch, which these scripts never use.

1. **Wall recall and record the old value.** Use the shipped front door - `settings.py` (home:
   `skills/meta-memory-settings/`), which validates the value and
   refuses an unknown one. `self_improve_signals.save_config` is a library function with no CLI, so
   it is not something you can run.

   ```bash
   settings.py view > <room>/cross_tree_search.before   # a sweep is long; the restore is easy to lose
   settings.py set cross_tree_search false
   ```
2. **Run the sweep.** `scripts/audit_skills.py --plugin <plugin dir> --room <dir outside the tree>`
   (home: `skills/meta-skill-audit/`). It copies the plugin into
   the room, runs one reviewer per skill at `--jobs` at a time, and writes
   `<room>/reports/<skill>.audit.txt`. Reviewers are slow because they verify - budget minutes per
   skill, not seconds. `--skills-dir <dir>` audits a loose skills dir instead of a plugin.
   - **Reviewers run on `opus` at effort `medium` with every hook disabled**
     (`claude -p --model opus --effort medium --settings '{"disableAllHooks":true}'`; review
     dispatch, see bitranox:process-agents-subagent-driven-development "Review dispatches").
     Otherwise each inherits your hooks and every installed plugin's: Stop hooks replace the final
     message, which is the report; SessionStart hooks write `CLAUDE.md` into the shared room; the
     recall hook is the contamination step 1 walls off. Keep step 1 anyway - it also covers a
     reviewer you start by hand to re-check a finding.
   - **A target with no report is an error, never a clean zero.** Its report file starts
     `REPORT MISSING:` and says why: the CLI failed, timed out or was not found, or the reply
     carried no report block. Nothing judged that target, so re-run it (`--skip-existing`).
   - **Exit codes:** 0 every target has a report; 2 at least one has none, or the run was refused
     or crashed before a verdict. Findings live in the reports, never in the exit code, so 1 is
     never returned. Refusals: a source inside the room, a room inside the source, an unknown `--kind`, a
     flag the mode would ignore, or a selection that matches nothing. `--kind`, `--skip-existing`
     and `--include-vendored` belong to the `--scripts` sweep, so each is refused without
     `--scripts`; `--hooks-dir` is refused without `--skills-dir`.
3. **Restore the setting and VERIFY the restored value**, before you start editing anything. Do not
   leave it until the end of the triage.
4. **Verify every finding against the real files before acting on one.** A reviewer's quote is a
   claim, not evidence: `grep -F` the quote in the file it names. An unfindable quote means the
   finding is fabricated, whatever else is right about it.
4b. **Do NOT reuse that quote match to ask which findings are still OPEN.** A triage outlives
   several fix-and-ship rounds, so you will come back to the list against a changed tree - and
   step 4's rule inverts into a plausible wrong one: "quote gone, so it was fixed". Measured
   over one round, that is wrong in BOTH directions. Quote GONE and still open: an unrelated
   edit requoted the line, and the recorded quote had been normalized so it never matched the
   file verbatim anyway. Quote PRESENT and fixed: the repair made the documented command WORK,
   so the example text correctly survives. Re-read the CLAIM against the file instead, and keep
   an explicit list of what you fixed - the work you did is the record, not a state query over
   the tree.
5. **Fix, then mirror.** A skill that also ships from its own tool repo has a twin, and a fix
   applied to one copy leaves the other wrong. Regenerate the stale side, re-apply the by-convention
   divergences, and bump BOTH plugin versions.

## Auditing the shipped SCRIPTS, not the skills

The same harness reviews a plugin's shipped Python and JavaScript - hooks, skill scripts, the shim -
with `--scripts`. It is a different job from the skill sweep and its defaults say so: one reviewer
per FILE rather than per skill, and a longer timeout, because judging a script needs a
concrete failing input and a decision about whether a fail-open path is house style or a defect.

```bash
scripts/audit_skills.py --plugin <plugin dir> --room <dir outside the tree> --scripts \
    --kind hook --skip-existing
```

Run `--help` for the full flag list; these are the three choices it cannot make for you. The
script sweep needs `--plugin`; `--skills-dir` is refused there.

- **`--kind` is how a 134-target run becomes survivable.** Slice by `hook`, `hook-lib`, `shim`,
  `skill-script` or `js` and triage each slice before spending the next. `--list` prints what a
  run with the same arguments would review and exits without spending a reviewer, which is what to
  run first. It previews the source a fresh run copies; the old room copy only with `--reuse-room`.
- **`--skip-existing` is the resume switch**: a target that already has a complete report (a
  `FINDING:` line or `NO FINDINGS`) is skipped, and one marked `REPORT MISSING:` is reviewed again.
  It works alone, because the reports survive a re-copied room; add `--reuse-room` when the
  remaining reviewers must read the same copy the earlier ones did.
- **`--include-vendored` is off, and should usually stay off.** Upstream sample code (`demos/`,
  `examples/`) ships as a copy of someone else's repository, so fixing a defect there diverges our
  copy from its source and the next sync silently reverts it. Those files still get `ast.parse` from
  the pre-pass - the one property we own whatever upstream says.

### The pre-pass runs first, and its two kinds of hit are not the same

`script_prepass.py` (home: `skills/meta-skill-audit/scripts/`)
scans the whole corpus deterministically before any reviewer starts, and `--scripts` runs it for you
- it is not a separate step. Run it alone with `--room <plugin dir>` to see the corpus summary, or
`--json` for the per-file map, printed as `{ok, command, data, skipped}` with the map under `data`
and every file a check could not judge in `skipped`. Hits never change the exit code: a scan that
ran exits 0 (`ok` true), hits or not. A room that is missing or has neither `hooks/` nor `skills/`
exits 2 (`ok` false, with an `error`) rather than printing a clean zero. A check that could not judge a file says so on its summary line:
with no `node` on PATH, or a `node --check` that timed out, the `js_parse` line reads `UNMEASURED
for N file(s)` instead of a bare `0 hit(s)`.

What it finds splits in two, and a reviewer is told the OPPOSITE thing about each:

| Kind             | Example                                                  | The reviewer is told                      |
|------------------|----------------------------------------------------------|-------------------------------------------|
| **Settled fact** | `text=True` with no `encoding=`; a hook carrying PEP 723 | already known, do not re-report           |
| **Lead**         | `shlex` on a path; no test module names this stem        | not settled, judge it and say which it is |

Keep that split. A settled fact is wrong wherever it appears and one line names the fix, so 133
reviewers re-deriving it is pure noise. A lead is only a defect depending on what the code does with
the result - which is the judgement the reviewer exists to make, and suppressing it silences the one
reader who can answer, in the files most likely to hold a real defect.

## Triage: what a finding is worth

| Class            | Act on it when                                                                        | Usual false positive                                                        |
|------------------|---------------------------------------------------------------------------------------|-----------------------------------------------------------------------------|
| **WRONG**        | The quote verifies AND you can reproduce the wrongness (run the command, check help). | The reviewer's own environment differs from the skill's stated target.      |
| **DANGLING**     | The path really is absent from the plugin. Check it yourself with `ls`.               | A sibling skill or plugin hook, reachable from the install, called missing. |
| **UNEXECUTABLE** | A required value, path, order or precondition is genuinely absent.                    | A placeholder the skill tells the reader to fill in, read as an omission.   |
| **STALE**        | The claim is version-bound and carries no version, date, or way to check it.          | A deliberately generic example.                                             |

**A project-local skill's DANGLING list is candidates, not findings.** Auditing a repo's own
`.claude/skills` (`--skills-dir`), the room carries `REPO_FILES.txt` so repo-relative paths
resolve, but a reference to an INSTALLED marketplace skill (`<plugin>:<skill>`) still reads
DANGLING. Batch-check every DANGLING target before reading any closely - `test -e` per repo path
against the real tree, `test -d` per marketplace skill against the installed plugin
(`~/.claude/plugins/cache/<marketplace>/<plugin>/<version>/skills/<skill>`) - discard the false
class in one pass, and record how many you discarded: a raw finding total is not the audit's
result (measured: 26 of 43 raw findings were this class, and every path-qualified target existed).
What survives is real even when the file exists: a script named bare, with no home path, cannot
be resolved by its reader.

**For a skill that teaches its own repo's tool, the sweep is the weak half.** Reviewers get the
skill text and `REPO_FILES.txt`, never the source or an installed tool, so every command, flag, exit
code and API claim comes back unverified and only text-against-text findings surface. Pair the
sweep with an introspection pass over every API name, signature, default and exception the skill
cites (import the package and compare), and run every recipe against real data. Never pass a repo
root as `--plugin`: the room copy takes `.env`, `.venv` and private dirs with it. Measured: a
tool-repo sweep returned 6 findings, all from reading; the API and recipe defects came from the
introspection script and the recipe runs.

**A doc claim about an external service integration is not WRONG because the tree is silent.** A
claim that a repo is watched by a hosted service or GitHub App (a dependency scanner, a coverage
app, a dependency-update bot) leaves no footprint in the workflows or the project config, so a
grep that finds nothing has not reproduced the wrongness. Before classing it WRONG, check the
forge side: pull requests the integration opened
(`gh pr list --repo <owner>/<repo> --search <service name> --state all`), and the check runs and
commit statuses on a recent commit
(`gh api repos/<owner>/<repo>/commits/<sha>/check-runs --jq '.check_runs[].app.slug'` and
`gh api repos/<owner>/<repo>/commits/<sha>/statuses --jq '.[].context'`). Only when all three are
empty is the claim a WRONG candidate, and then say which you checked.

Rank by what a reader DOES with the defect. A wrong command outranks every missing cross-reference,
because the reader runs the one and merely fails to follow the other.

## Audit completeness, not only correctness

A reviewer asks whether each statement is right. Nobody asks whether every public name is there,
so a skill that documents a library or a CLI can pass the whole sweep while a reader asks about a
name it never mentions and gets a confident wrong answer. Make that a deterministic pass of its own:

1. List the public surface of the INSTALLED package: the names in its `__all__` whose objects are
   callable (functions, classes, enums and exceptions all are), plus every CLI subcommand from
   `<tool> --help` and the `--help` of each command group.
2. Require each name to appear in the skill or its references, or to carry a stated exemption
   (internal, deprecated, covered by a parent name) recorded where the next audit will read it.
3. Report each missing name as a finding, ranked by what a reader will ask about it: an exception
   a caller must catch outranks a helper nobody calls directly.

```bash
python3 - <package> <skill dir> <<'EOF'
import importlib, pathlib, re, sys
pkg, skill = importlib.import_module(sys.argv[1]), pathlib.Path(sys.argv[2])
text = "\n".join(p.read_text(encoding="utf-8", errors="ignore") for p in skill.rglob("*") if p.is_file())
names = [n for n in getattr(pkg, "__all__", []) if callable(getattr(pkg, n, None))]
missing = [n for n in names if not re.search(r"\b%s\b" % re.escape(n), text)]
print("%d public names, %d missing" % (len(names), len(missing)))
for n in missing: print("MISSING", n)
EOF
```

A count of 0 public names means the package defines no `__all__`, never that the skill is
complete: list its surface another way before you call the pass clean. Measured: a full
correctness audit passed a library skill whose package exported nine exception classes the skill
never named, and a probe then answered two questions about them with the wrong class.

## Audit attribution debt too

A skill derived from someone else's skill must carry a `> Adapted from` credit line, and the
repository's notices file must list it. A reviewer reading one skill cannot see this, and a gate
that only checks credit lines and notices are in SYNC passes a skill that has neither. So a
catalogue audit makes its own pass, deterministically:

1. List each upstream's skills, for example
   `gh api repos/<owner>/<repo>/contents/<skills-dir> --jq '.[].name'`.
2. Strip the category prefix from each local skill name and match the rest against those names.
3. A skill renamed on adoption matches no upstream name, so check the remaining local skills by a
   distinctive sentence of each upstream skill's text (`grep -rlF '<sentence>' skills/`).
4. Every match with no `> Adapted from` line is missing attribution. Fix all of them in one change,
   per `bitranox:meta-adopting-external-skills` Step 4 (the credit line plus the notices entry).

## Common mistakes

- **Trusting a passing sweep.** A clean report from a contaminated room says nothing. If you could
  not isolate, record that instead of counting it as a pass.
- **Acting on the count.** One reviewer per skill, one run each, is a sample. A skill that reports
  clean once is not verified clean - it is unmeasured, and the next run may differ.
- **Fixing the marketplace copy and stopping.** The twin ships to real installs too.
- **Editing a skill during its own sweep.** The room holds a copy; edits to the live tree mid-run
  are not what was reviewed, and the report's line references drift.
- **Assuming the clean room isolates the MACHINE.** It isolates context, not the filesystem. A
  reviewer told to verify a claim will install what it needs to verify it: one sweep pip-installed
  a package into the ambient environment, which flipped a skill's tests from skipping to running
  and turned a green gate red mid-session. Expect the host to change under you, and never point a
  sweep at a machine where an install would matter.
- **Trusting any gate run that OVERLAPS the sweep.** It is unreliable in both directions: the same
  run reported two failures that neither the isolated nor the ambient interpreter could reproduce
  once the sweep's concurrent installs had settled. Gate before the sweep or after it, never
  during, and re-run rather than debugging a result from the overlap.
