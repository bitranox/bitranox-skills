# Review checklist - executables list, nuitka-args refusals, cache rule (2026-12-10)

Change: `references/windows-and-executables.md` follows bmk's multi-executable change. The
`### Executables` section gains the `executables` list (a console and a window program from one
project, an item's own `nuitka-args`), the full `nuitka-args` refusal rule (the flags bmk sets,
also abbreviated, `-o`, a bare word or `--`, with the `--name=value` form), the executable-name
and version rules, that the cache keeps the 4 trees used last with every entry and never prunes
the tree a run just built, that `entries` lists every executable a run set out to build, and the
exit codes 22 and 78 for these refusals. The table example's `nuitka-args` comment no longer
says only `--mode` and `--output-*` are refused. SKILL.md and frontmatter unchanged. The page is
byte-identical to bmk's own copy (`skills/devops-bmk/references/windows-and-executables.md`).

## PLAN
- [x] Skill type: reference. Test: retrieval probes (`bitranox:baseline-probe`, text only) on the
      Executables section, RED on the pre-edit text, GREEN on the new one, a re-probe after the
      fix round.
- [x] Ledger read (`skill_decisions.py show devops-bmk --kind rejected,removed --full` and the
      live list): the rejected entries (co-resolved env, lowered-floor churn, half-uploaded
      release, young-floor pins, companion-skills split) are not touched; the live rules
      d-20261203-7ff273b8 and d-20261204-4b1f68a5 keep their anchors on the page.

## RED
- [x] opus, seven questions (a console plus a window program with a flag for one only; the split
      `["--include-package-data", "foo"]`; `-o`; a version with an epoch; what the cache keeps
      and whether a fresh build can be pruned; whether `entries` lists a failed executable; two
      entries differing only in case): none settled. Q1 and Q5-Q7 NOT STATED; Q2-Q4 only in
      part, and on Q2 the probe called the split form accepted, which bmk refuses.

## GREEN
- [x] Commands executed before probing: `load_nuitka_project` on every `nuitka-args` form the page
      names (each refused, `--include-package-data=mytool` accepted, the `executables` example
      loads); `bmk build-exe` on a scratch project with entries `mytool` and `Mytool` (exit 78,
      "listed twice ... names that differ only in case") and with `nuitka-args = ["-o", "x"]`
      (exit 78, "-o is --output-filename, which is set by bmk"); `prune_cache` read: `keep`
      trees stay, the current one included and always kept.
- [x] Round 1, opus and haiku, same seven questions: 7 of 7 correct on both, each with a quote.
      Gaps named: the exit code of a refused `nuitka-args` flag and of a duplicate entry was
      inferred, not stated; "keeps the 4 working trees used last ... and never the tree a run
      just built" read literally as never KEEPING it, and left open whether it counts among the 4.
- [x] Fix: the exit-code bullet names "any other value of the table refused above (a refused
      `nuitka-args` flag, a duplicate entry), before anything builds"; the cache sentence says
      the tree a run just built "is one of the 4 and is never pruned".
- [x] Round 2, haiku, four questions on the fixed sentences (a fifth tree, `-o`, a duplicate
      entry, the same through make): 4 of 4 correct with quotes (5 trees become 4 with the fresh
      one kept, 78 before anything builds, 78, 2).

## REFACTOR
- [x] Declined: which tree is evicted for a fifth ("used last" already says least recently used,
      and the probe derived it); short-option spellings like `-oX` (bmk refuses them, the page
      gives the rule's examples, not Nuitka's whole option grammar); the shape of `release.json`
      (covered in the release section, outside this change); the `[project.scripts]` block in the
      `executables` example (the name rule bullet says an entry is a `[project.scripts]` key).
- [x] Width check over the page: no line over 100 columns; fences balanced; ASCII only; examples
      use mytool / mytoolw, no private host, path or product name.
- [x] Decisions: d-20261210-e5f63e85
