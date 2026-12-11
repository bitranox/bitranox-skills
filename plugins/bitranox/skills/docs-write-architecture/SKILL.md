---
name: docs-write-architecture
description: Use when writing or reviewing a project's architecture documentation or its code comments - docs/systemdesign/module_reference.md, a design doc, an ADR, the architecture part of a README, a Quickstart notebook (notebooks/*.ipynb) - or when a doc restates the code (per-function input/output tables, file paths with line numbers, config-key dumps, test steps in prose), tells the history of the code, or a comment says WHAT a line does instead of WHY.
---

# Lean Architecture Docs and Comments

## Overview

Code shows how. Docs and comments say why, plus the architecture the code cannot show. Document
at the level that changes slowest - intent, boundaries, the shape of the system - and leave
implementation detail to the code, its single source of truth: a doc that repeats the code goes
stale on the next commit and then misleads more than silence would.

## Who owns which question

| Question                                | Owned by                               |
|-----------------------------------------|----------------------------------------|
| How does it work, line by line?         | the code: clear names, small functions |
| What goes in and what comes out?        | signatures and types                   |
| What are the parts and how do they fit? | the architecture doc                   |
| Why does it exist, why this way?        | the doc, plus a comment at the spot    |

## Comments: why, not what

- Comment only what the code cannot say: a business rule, a workaround and what forces it, a
  trade-off, a "do not change this because".
- A block that needs a comment to say WHAT it does becomes a function whose name says it; a name
  cannot go stale the way a comment does.
- Never restate the line. Test: would a competent reader still ask "why this way?" Then comment
  the why; otherwise delete the comment.

```python
timeout = 30  # set timeout to 30                      (what: noise)
timeout = 30  # upstream API answers 504 past ~25 s     (why: earns its place)
```

## The architecture doc: four sections

`docs/systemdesign/module_reference.md`, and any design doc, holds exactly these:

1. **Context** - what the system is for and what it talks to (users, services, files).
2. **Components** - the main parts, one line of responsibility each.
3. **One diagram** - the data flow from input to output, as one Mermaid diagram. Add a sequence
   or state diagram only where timing or state is the point.
4. **Key decisions** - each non-obvious choice as decision / why / trade-off.

Stop there. Not in the doc: per-function inputs and outputs, file paths with line numbers,
config-key lists, version history, test steps, dependency pins - the signatures,
`pyproject.toml`, the tests, the CHANGELOG and git own those. Start from
`references/architecture-doc-template.md`.

## Keep it true

- Describe the current design, never its history ("moved from", "used to", "legacy"): git holds
  the history.
- Generic examples only: no live counts, production URLs, host names or measured numbers in a
  committed doc.
- Generate what can be generated (CLI help, schemas, signatures); hand-write only what the code
  cannot express.
- Update the doc in the change that alters a component or a decision.

## README and setup files

The README carries a quickstart that runs as written: install, one command, what it prints. A
project that reads environment variables ships `.env.example` with every key and placeholder
values, never a real secret.

## Quickstart notebooks

A `notebooks/*.ipynb` that CI executes is documentation that must run. Save it as nbformat 4.5
(`"nbformat": 4, "nbformat_minor": 5`). Run a console script with `!<command> <args>` and a
module with `!{sys.executable} -m <package.module> <args>`, so the kernel's own interpreter runs
it. IPython's `!` never raises, so a failing command leaves the cell green, and `_exit_code` holds
only the LAST `!` of a cell: put `assert _exit_code == 0` after EVERY `!` line (the expected code
instead, in a cell that demonstrates a failure), and add `F821` and `S101` to the notebooks entry
of ruff's `per-file-ignores`. Test the notebook by executing it the way CI does (the command is in
**bitranox:devops-bmk**, `references/gate-enforcement.md`); never strip the `!` lines to make it
importable.

## Common mistakes

| Mistake                                    | Fix                                                         |
|--------------------------------------------|-------------------------------------------------------------|
| Per-component Input/Output/Location tables | Delete them; the signatures own inputs and outputs          |
| Version history inside the doc             | Delete it; the CHANGELOG and git own history                |
| A comment above every line                 | Keep the why comments; extract or delete the rest           |
| One huge document nobody updates           | The four sections; split per subsystem only when it sprawls |
| The doc written once, at the end           | Update it in the change that alters a component             |

## Checklist

- [ ] Every comment says why; none restates the code.
- [ ] A block that needed a WHAT comment is now a named function.
- [ ] The doc has context, components (one line each), one diagram, key decisions - and stops.
- [ ] No per-function input/output, line numbers, config dumps, history or test steps in it.
- [ ] Examples are generic; the README quickstart runs as written.
