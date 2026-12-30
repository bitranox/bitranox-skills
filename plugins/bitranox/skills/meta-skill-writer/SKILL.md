---
name: meta-skill-writer
description: Use when creating new skills, editing existing skills, structuring SKILL.md files, writing skill frontmatter, testing skills with subagents, deploying skills, or verifying skills work before deployment
---

# Writing Skills

> Adapted from the superpowers plugin (MIT).

## Overview

**Writing skills IS Test-Driven Development applied to process documentation.**

**Personal skills live in agent-specific directories (`~/.claude/skills` for Claude Code, `~/.agents/skills/` for Codex)** 

**if there is a skill in the current directory, work on AND test THAT skill, not `~/.claude/skills` or `~/.agents/skills/`**

You write test cases (pressure scenarios with subagents), watch them fail (baseline behavior), write the skill (documentation), watch tests pass (agents comply), and refactor (close loopholes).

**Core principle:** If you didn't watch an agent fail without the skill, you don't know if the skill teaches the right thing.

**REQUIRED BACKGROUND:** You MUST understand bitranox:process-test-driven-development before using this skill. That skill defines the fundamental RED-GREEN-REFACTOR cycle. This skill adapts TDD to documentation.

**Official guidance:** For Anthropic's official skill authoring best practices, see anthropic-best-practices.md. This document provides additional patterns and guidelines that complement the TDD-focused approach in this skill.

## Reference Files

| Topic | File |
|---|---|
| Testing methodology - pressure scenarios, RED/GREEN/REFACTOR, meta-testing | testing-skills-with-subagents.md |
| Persuasion principles - authority, commitment, scarcity, social proof | persuasion-principles.md |
| Anthropic official best practices - conciseness, freedom, structure | anthropic-best-practices.md |
| Graphviz conventions - node shapes, edge labels, naming patterns | graphviz-conventions.dot |
| Flowchart rendering - SVG output from dot diagrams | render-graphs.js |
| Worked example - full test campaign testing CLAUDE.md variants | examples/CLAUDE_MD_TESTING.md |
| Bundled scripts and hooks - cross-platform (Windows, Git Bash, LF not CRLF, UTF-8, run-python.sh, --hook, exec bit), library preference order, Python sub-skills, decisions in the module docstring, required tests, bare-environment imports (a stdlib fallback when a third-party import raises ModuleNotFoundError) | references/bundled-scripts.md |
| Decision ledger detail - entry fields, kinds (rule, removed, rejected, void: withdrawing an entry written in error), evidence tiers, origin, picking an anchor, baseline pass, how add counts anchors, old-base worktree with the installed skill_decisions.py | references/decision-ledger.md |
| Probe arms that mislead - inherited CLAUDE.md cascade and memory (redcheck --corpus-cascade), a "no skill" arm loading the installed skill, guards per arm, arms that tie on the action, untestable description or routing rewrites, a probe report that reached nobody (lost arm), a hand-built headless probe running the user's hooks (--safe-mode, --setting-sources project and --bare compared, MCP tools left in, .remember/ carry-over) | references/probe-validity.md |
| Iron Law exceptions - syntax-only front-matter repair, whitespace-only table re-padding, their conditions | references/iron-law-exceptions.md |
| Fix-round check script - line width over 100 columns, split code spans, unclosed fences in the added lines, reflowing a paragraph (mdwrap.py) | references/fix-round-checks.md |
| Skill listing - description truncation (skillListingMaxDescChars), dropped descriptions (skillListingBudgetFraction), reading the skill_listing attachment from a transcript or a hook | references/skill-listing.md |
| Routing tables for hub skills - upstream doc linking, two-tier tables, building, evaluating and verifying them (coverage check, accuracy check, presence gate) | references/routing-tables.md |
| External docs - install-reachable references, --help and help() first, default-branch URLs, distilled bundled copies, the verify grep | references/external-docs.md |

Use the Read tool to load referenced files identified as relevant for full details.

## What is a Skill?

A **skill** is a reference guide for proven techniques, patterns, or tools. Skills help future Claude instances find and apply effective approaches.

**Skills are:** Reusable techniques, patterns, tools, reference guides

**Skills are NOT:** Narratives about how you solved a problem once

## TDD Mapping for Skills

| TDD Concept             | Skill Creation                                   |
|-------------------------|--------------------------------------------------|
| **Test case**           | Pressure scenario with subagent                  |
| **Production code**     | Skill document (SKILL.md)                        |
| **Test fails (RED)**    | Agent violates rule without skill (baseline)     |
| **Test passes (GREEN)** | Agent complies with skill present                |
| **Refactor**            | Close loopholes while maintaining compliance     |
| **Write test first**    | Run baseline scenario BEFORE writing skill       |
| **Watch it fail**       | Document exact rationalizations agent uses       |
| **Minimal code**        | Write skill addressing those specific violations |
| **Watch it pass**       | Verify agent now complies                        |
| **Refactor cycle**      | Find new rationalizations -> plug -> re-verify   |

The entire skill creation process follows RED-GREEN-REFACTOR.

## When to Create a Skill

**Create when:**
- Technique wasn't intuitively obvious to you
- You'd reference this again across projects
- Pattern applies broadly (not project-specific)
- Others would benefit

**Don't create for:**
- One-off solutions
- Standard practices well-documented elsewhere
- Project-specific conventions (put in project instructions file: CLAUDE.md / AGENTS.md)
- Mechanical constraints (if it's enforceable with regex/validation, automate it - save documentation for judgment calls)

## Skill Types

### Technique
Concrete method with steps to follow (condition-based-waiting, root-cause-tracing)

### Pattern
Way of thinking about problems (flatten-with-flags, test-invariants)

### Reference
API docs, syntax guides, tool documentation (office docs)

## Directory Structure


```
skills/
  skill-name/
    SKILL.md              # Main reference (required)
    supporting-file.*     # Only if needed
```

**Flat namespace** - all skills in one searchable namespace

**Separate files for:**
1. **Heavy reference** (100+ lines) - API docs, comprehensive syntax
2. **Reusable tools** - Scripts, utilities, templates

**Keep inline:**
- Principles and concepts
- Code patterns (< 50 lines)
- Everything else

**Hub skills with supporting files:** When SKILL.md is an index that points to separate reference files, add an explicit instruction in the body (not frontmatter) telling Claude to use the Read tool. This prevents Claude from trying to answer from summary tables alone instead of loading the detailed file.

```markdown
Use the Read tool to load referenced files identified as relevant for full details.
```

Only add this for hub/reference skills with supporting files. Self-contained skills (where everything is in SKILL.md) don't need it - the full body is already loaded when invoked.

**Upstream doc linking and routing tables:** a hub skill that consolidates upstream docs
carries a two-tier routing table. How to build one, evaluate its descriptions and verify it
(coverage check, accuracy check, presence gate) is in `references/routing-tables.md`.

## SKILL.md Structure

**Frontmatter (YAML):**
- Most skills need only `name` and `description`. Claude Code reads more fields (table below); a
  key it does not know is ignored, not refused
- Caps are PER FIELD, not combined: `name` 64 characters, `description` 1024
- **Over the cap is not refused, and past the harness cut it is silently truncated.** No warning, no
  error, and nothing in the file to see: the SKILL.md still reads perfectly while the injected
  available-skills listing cuts the description mid-word and ends it with an ellipsis, so every
  trigger past the cut is invisible to the router. The skill then behaves as if its newest triggers
  were never written - documented, tested, listed in its own table, and never suggested.
  - **Measure the field, do not eyeball it:** extract the frontmatter `description` and take `len()`.
    This repo's commit gate measures it too and fails over the cap, so the rule is mechanical rather
    than remembered.
  - **The harness cut and the listing budget:** a description longer than
    `skillListingMaxDescChars` is truncated, and one under every cap can still be dropped
    WHOLE when the listing runs over its budget. How both work, and why the fix is raising
    `skillListingBudgetFraction` and never trimming, is in `references/skill-listing.md`.
  - **A bloated description is a REWRITE, not an append.** An appended trigger lands in the dead
    tail, and inserting one early only pushes a different one out.
  - To see what a live session actually received, read its `skill_listing` attachment from
    the transcript: where it is, how to merge it, the pitfalls that report the wrong text and
    how a hook reads it are in `references/skill-listing.md`.
- `name`: Use letters, numbers, and hyphens only (no parentheses, special chars)
- `description`: Third-person, describes ONLY when to use (NOT what it does)
  - Start with "Use when..." to focus on triggering conditions
  - Include specific symptoms, situations, and contexts
  - **NEVER summarize the skill's process or workflow** (see CSO section for why)
  - Keep under 500 characters if possible

**The other frontmatter fields.** Add one only for the case its row names. Re-check the list
against the skills doc (`https://code.claude.com/docs/en/skills.md`) after a Claude Code upgrade:

| Field                               | What it does                                                                              | Use it when                                                                                                                                                       |
|-------------------------------------|-------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `when_to_use`                       | Appended to the description in the skill listing, inside the same per-entry character cap | Rarely: a router that reads only `description` (this marketplace's prompt router does) never sees it                                                              |
| `disable-model-invocation: true`    | Takes the skill out of the model's listing; only the user's `/name` starts it             | Only a person starts the skill, and nothing (a hook, a nudge, another skill) tells Claude to invoke it                                                            |
| `user-invocable: false`             | The skill is not offered as `/name` (default `true`)                                      | Background knowledge nobody types as a command                                                                                                                    |
| `argument-hint`, `arguments`        | The `/name` argument hint, and names for the skill's argument placeholders                | The skill takes arguments                                                                                                                                         |
| `allowed-tools`, `disallowed-tools` | Tool permissions while the skill is active                                                | The skill must run a tool without a prompt, or must never run one                                                                                                 |
| `model`, `effort`                   | Model (`inherit` or an id) and effort while the skill runs                                | The work needs another tier than the session's                                                                                                                    |
| `context: fork`, `agent`            | Runs the skill in a forked subagent                                                       | A heavy report-style skill; probe first what the fork inherits and whether it can still ask the user                                                              |
| `paths`                             | Glob list limiting which files activate the skill                                         | A file-type skill; probe whether its description still sits in the listing before a matching file                                                                 |
| `hooks`                             | Hooks active while the skill is                                                           | A guard while the skill runs; `PreToolUse` and `PermissionRequest` go UNDER `hooks:`, since at the top level the skill loads with no hooks and no `allowed-tools` |

`shell`, `background`, `version`, `metadata` and `fallback` are read too; check the skills doc
before using one. A skill served over MCP ignores `allowed-tools`, `disallowed-tools`, `hooks`,
`model`, `effort`, `context`, `agent`, `background`, `shell`, `paths` and `metadata`.

**A dollar sign before a digit in the body is an argument placeholder, inside code blocks too.**
When the skill is invoked with arguments, Claude Code replaces `$N` with the word at index N
(counted from 0) before the model reads the body, so a shell function or an awk field arrives
with a word of the caller's request in its place. An index with no word stays as written, and a
body in which any placeholder was filled gets no `ARGUMENTS:` line. Write `"${1}"` in shell and
`$(1)` in awk, which are left alone, or keep the code in a bundled script or a reference page. The
backslash escape in the skills doc is for prose: in code, a reader who opens the file copies the
backslash too.

```markdown
---
name: skill-name-with-hyphens
description: Use when [specific triggering conditions and symptoms]
---

# Skill Name

## Overview
What is this? Core principle in 1-2 sentences.

## When to Use
[Small inline flowchart IF decision non-obvious]

Bullet list with SYMPTOMS and use cases
When NOT to use

## Core Pattern (for techniques/patterns)
Before/after code comparison

## Quick Reference
Table or bullets for scanning common operations

## Implementation
Inline code for simple patterns
Link to file for heavy reference or reusable tools

## Common Mistakes
What goes wrong + fixes

## Real-World Impact (optional)
Concrete results
```


## Claude Search Optimization (CSO)

**Critical for discovery:** Future Claude needs to FIND your skill

### 1. Rich Description Field

**Purpose:** Claude reads description to decide which skills to load for a given task. Make it answer: "Should I read this skill right now?"

**Format:** Start with "Use when..." to focus on triggering conditions

**CRITICAL: Description = When to Use, NOT What the Skill Does**

The description should ONLY describe triggering conditions. Do NOT summarize the skill's process or workflow in the description.

**Why this matters:** Testing revealed that when a description summarizes the skill's workflow, Claude may follow the description instead of reading the full skill content. A description saying "code review between tasks" caused Claude to do ONE review, even though the skill's flowchart clearly showed TWO reviews (spec compliance then code quality).

When the description was changed to just "Use when executing implementation plans with independent tasks" (no workflow summary), Claude correctly read the flowchart and followed the two-stage review process.

**The trap:** Descriptions that summarize workflow create a shortcut Claude will take. The skill body becomes documentation Claude skips.

```yaml
# NO BAD: Summarizes workflow - Claude may follow this instead of reading skill
description: Use when executing plans - dispatches subagent per task with code review between tasks

# NO BAD: Too much process detail
description: Use for TDD - write test first, watch it fail, write minimal code, refactor

# OK GOOD: Just triggering conditions, no workflow summary
description: Use when executing implementation plans with independent tasks in the current session

# OK GOOD: Triggering conditions only
description: Use when implementing any feature or bugfix, before writing implementation code
```

**Content:**
- Use concrete triggers, symptoms, and situations that signal this skill applies
- Describe the *problem* (race conditions, inconsistent behavior) not *language-specific symptoms* (setTimeout, sleep)
- Keep triggers technology-agnostic unless the skill itself is technology-specific
- If skill is technology-specific, make that explicit in the trigger
- Write in third person (injected into system prompt)
- **NEVER summarize the skill's process or workflow**

```yaml
# NO BAD: Too abstract, vague, doesn't include when to use
description: For async testing

# NO BAD: First person
description: I can help you with async tests when they're flaky

# NO BAD: Mentions technology but skill isn't specific to it
description: Use when tests use setTimeout/sleep and are flaky

# OK GOOD: Starts with "Use when", describes problem, no workflow
description: Use when tests have race conditions, timing dependencies, or pass/fail inconsistently

# OK GOOD: Technology-specific skill with explicit trigger
description: Use when using React Router and handling authentication redirects
```

### 2. Keyword Coverage

Use words Claude would search for:
- Error messages: "Hook timed out", "ENOTEMPTY", "race condition"
- Symptoms: "flaky", "hanging", "zombie", "pollution"
- Synonyms: "timeout/hang/freeze", "cleanup/teardown/afterEach"
- Tools: Actual commands, library names, file types

### 3. Descriptive Naming

**Use active voice, verb-first:**
- OK `creating-skills` not `skill-creation`
- OK `condition-based-waiting` not `async-test-helpers`

**If the target marketplace defines a naming registry, follow it.** Some marketplaces enforce a
category-prefix scheme (e.g. `<category>-[<sub>-]<name>` like `coding-python-...`, `marketing-...`)
via a registry file and a contribution gate. When contributing there, pick the category per that
repo's rules and keep the verb-first/descriptive style for the `<name>` part. The scheme itself is
repo-specific - see that repo's `CONTRIBUTING.md` (for this marketplace, `skill-taxonomy.json`).

### 4. Token Efficiency (Critical)

**Problem:** getting-started and frequently-referenced skills load into EVERY conversation. Every token counts.

**Size a SKILL.md in tokens, and split it past about 10,000.** Words, lines and bytes mislead
both ways: table padding made one skill read twice its real token count by bytes, and a
table-heavy skill of 8,487 words loaded 30,797 tokens. Read the cost from Claude Code itself:

```bash
claude --plugin-dir <plugin dir> plugin details <plugin>   # the working tree, uncommitted edits included
claude plugin details <plugin>                              # the installed copy
```

`--plugin-dir` is a global option, so it goes BEFORE `plugin details`. The `on-invoke` column is
what one invocation of each skill costs; it is an estimate, a little above real request usage
(10.3k against 9,286 measured), so compare a before and an after with the same command. When an
edit takes a SKILL.md past about 10,000 on-invoke tokens (the estimate, as printed), split it:
into a router skill plus companion skills when its bulk divides by language or domain (see
"Split by language or domain into a router plus companion skills"), otherwise into reference
pages with the recipe under "Trimming or splitting a SKILL.md into reference pages". This token
figure decides when to split; the word targets below are a writing aim for short process skills.

**Put the must-hold rules in the first 20,000 characters of the body.** After a compaction Claude
Code re-attaches only the first 20,000 characters of each invoked skill (the
`Base directory for this skill:` line, a blank line, then the body without front matter; allow
about 200 characters for the directory line), so a rule further down is gone for the rest of the
session. Pin the size in a test when the rules must hold all task long. Measured: five skills cut
by one compaction at body characters 19,771 to 19,777, the spread equal to their path-length
difference. A split serves this too: what stays in SKILL.md is what must survive.

**Target word counts (tiered by skill type):**
- getting-started workflows: <150 words each
- Frequently-loaded / process skills: <200 words total
- Other process/technique skills: <500 words (still be concise)
- Reference/hub skills (routing tables + supporting files): MAY exceed 500 words, but keep the SKILL.md lean - push detail into reference files and let the body stay an index. This skill-writer is itself a hub skill and legitimately runs long.

**Techniques:**

**Move details to tool help:**
```bash
# NO BAD: Document all flags in SKILL.md
search-conversations supports --text, --both, --after DATE, --before DATE, --limit N

# OK GOOD: Reference --help
search-conversations supports multiple modes and filters. Run --help for details.
```

**Use cross-references:**
```markdown
# NO BAD: Repeat workflow details
When searching, dispatch subagent with template...
[20 lines of repeated instructions]

# OK GOOD: Reference other skill
Always use subagents (50-100x context savings). REQUIRED: Use [other-skill-name] for workflow.
```

**Compress examples:**
```markdown
# NO BAD: Verbose example (42 words)
your human partner: "How did we handle authentication errors in React Router before?"
You: I'll search past conversations for React Router authentication patterns.
[Dispatch subagent with search query: "React Router authentication error handling 401"]

# OK GOOD: Minimal example (20 words)
Partner: "How did we handle auth errors in React Router?"
You: Searching...
[Dispatch subagent -> synthesis]
```

**Eliminate redundancy:**
- Don't repeat what's in cross-referenced skills
- Don't explain what's obvious from command
- Don't include multiple examples of same pattern

**Verification:**
```bash
wc -w skills/path/SKILL.md
# getting-started workflows: aim for <150 each
# Other frequently-loaded: aim for <200 total
```

**Name by what you DO or core insight:**
- OK `condition-based-waiting` > `async-test-helpers`
- OK `using-skills` not `skill-usage`
- OK `flatten-with-flags` > `data-structure-refactoring`
- OK `root-cause-tracing` > `debugging-techniques`

**Gerunds (-ing) work well for processes:**
- `creating-skills`, `testing-skills`, `debugging-with-logs`
- Active, describes the action you're taking

### 5. Cross-Referencing Other Skills

**When writing documentation that references other skills:**

Use skill name only, with explicit requirement markers:
- OK Good: `**REQUIRED SUB-SKILL:** Use bitranox:process-test-driven-development`
- OK Good: `**REQUIRED BACKGROUND:** You MUST understand bitranox:process-debug-systematic`
- NO Bad: `See skills/testing/test-driven-development` (unclear if required)
- NO Bad: `@skills/testing/test-driven-development/SKILL.md` (force-loads, burns context)

**Why no @ links:** `@` syntax force-loads files immediately, consuming 200k+ context before you need them.

**A skill that ships in its own plugin must not point at another plugin's skill.** The two install
separately, so the referenced skill may not be installed and the pointer leaves the reader without
the instructions. Copy the content the skill needs into its own files (a distilled reference file
in its directory) instead of a `REQUIRED SUB-SKILL` that crosses a plugin boundary.

**Referencing a SCRIPT is the opposite of referencing a skill: state the home path.** A skill name
resolves through the skill system; a script filename resolves through nothing. A bare
`helper.py --check` in prose is unrunnable for a reader whose context lacks the owning skill's base
directory, and it reads as NOT SHIPPED to anyone auditing the plugin (they search the path-qualified
locations, e.g. `hooks/`, and conclude the file is missing).

- OK Good: `` `reconcile_memory_index.py --check` (home: `<plugin>/skills/meta-self-improve/`, launch via `hooks/run-python.sh`) ``
- NO Bad: `` run `reconcile_memory_index.py --check` `` (bare filename - where? how?)

Rules: state the home (`skills/<owner>/<script>`) and the launch shim at the point of use; when a
family of skills shares a core reference file, single-source the homes there (a "Script homes"
section) and let the members cite it; a script referenced from OUTSIDE its owning skill is the case
that always needs the path - within its own skill's SKILL.md the announced base directory resolves a
bare name.

**Referencing external DOCS must be INSTALL-REACHABLE.** A skill ships alone, and a package's
`README` and `docs/` are usually stripped from the installed wheel, so a bare `see docs/x.md`
dangles on every install. Point at `--help` / `help()` first, then a default-branch URL or a
distilled copy in the skill dir. The full rule and its verify grep are in
`references/external-docs.md`.

## Flowchart Usage

```dot
digraph when_flowchart {
    "Need to show information?" [shape=diamond];
    "Decision where I might go wrong?" [shape=diamond];
    "Use markdown" [shape=box];
    "Small inline flowchart" [shape=box];

    "Need to show information?" -> "Decision where I might go wrong?" [label="yes"];
    "Decision where I might go wrong?" -> "Small inline flowchart" [label="yes"];
    "Decision where I might go wrong?" -> "Use markdown" [label="no"];
}
```

**Use flowcharts ONLY for:**
- Non-obvious decision points
- Process loops where you might stop too early
- "When to use A vs B" decisions

**Never use flowcharts for:**
- Reference material -> Tables, lists
- Code examples -> Markdown blocks
- Linear instructions -> Numbered lists
- Labels without semantic meaning (step1, helper2)

**REFERENCE:** See graphviz-conventions.dot for graphviz style rules.

**Visualizing for your human partner:** Use `render-graphs.js` in this directory to render a skill's flowcharts to SVG:
```bash
./render-graphs.js ../some-skill           # Each diagram separately
./render-graphs.js ../some-skill --combine # All diagrams in one SVG
```
It exits 1 when a block has a dot error, in either mode (separately, the other blocks still
render), after an `N rendered, M failed` line, and 2 when the run could not do its job: wrong arguments, no
SKILL.md, graphviz missing, a dot that could not run, an unwritable `diagrams/`, or a `--combine`
refusal. `--combine` merges only `digraph` blocks and refuses, with exit 2, a block of bare
statements with no wrapper, an undirected `graph` block, and two blocks that share a node id (dot
node names are global, so a `start` in both would become one node with the edges of both).
Render those without `--combine`: separate mode renders every `digraph` block, shared node ids
included.

## Code Examples

**One excellent example beats many mediocre ones**

Choose most relevant language:
- Testing techniques -> TypeScript/JavaScript
- System debugging -> Shell/Python
- Data processing -> Python

**Good example:**
- Complete and runnable
- Well-commented explaining WHY
- From real scenario
- Shows pattern clearly
- Ready to adapt (not generic template)

**Don't:**
- Implement in 5+ languages
- Create fill-in-the-blank templates
- Write contrived examples

You're good at porting - one great example is enough.

**When examples help define a class, vary every dimension a reader could take as fixed.** Readers
bound a class by the shape of its examples, so give at least one example that differs in each
dimension (a multi-segment prefix beside a one-segment one, a multi-dot suffix beside a single-dot
one), and ask a retrieval probe about the varied case. Measured: with "after a fixed directory and
`**/` (`**/foo`, `a/**/*.log`)", a haiku probe misclassified `a/b/**/*.log`; "a fixed path of one
or more directories" plus that example fixed it, while two earlier rounds passed because no
question varied the depth.

**Executing an example proves it on one platform only.** Running every code block against the
real library checks the platform it ran on. An example that filters or branches on a value a
per-platform backend produces (a state, an address family, an interface name) can return the right
answer there and nothing on another platform. Before shipping such an example, read each
backend's mapping for that value or run the example on each platform the library supports, and
state the platform limit in the skill next to the example; where you can do neither for a
platform, say there that the example is unverified on it. Measured: a filter on the REACHABLE
neighbour state returned the reachable entries on Linux, while the macOS backend reports every
entry as OTHER, so the same line returns nothing there.

### An example from a real scenario is not a real address

"From a real scenario" means the SHAPE is real, never that the values are. A skill ships to every
install and to a public repo, so an address, MAC, hostname, user or path copied out of the machine
you developed on is published with it - and it reads as authoritative, so readers paste it back.
Substitute the reserved documentation values, which look real and name nothing:

| For               | Use                                                 | Reserved by |
|-------------------|-----------------------------------------------------|-------------|
| IPv4              | `192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24` | RFC 5737    |
| IPv6              | `2001:db8::/32`                                     | RFC 3849    |
| MAC               | `00:00:5e:00:53:00` .. `:ff`                        | RFC 7042    |
| IPv6 link-local   | the EUI-64 form of one, `fe80::200:5eff:fe00:53af`  | (derived)   |
| Hostname / domain | `example.com`, `host.example`                       | RFC 2606    |
| Path              | `/path/to/project`, `~/project`                     | -           |

Vendored upstream documentation keeps its own examples - rewriting them would make the copy
disagree with its source. This rule is about values YOU add.

### Write the skill and its artifacts in the present tense, not as a story

A skill says what is true now. A review artifact says what was verified. Neither is a session log,
and the reader has neither your transcript nor your machine.

**Keep out of both:** what the operator instructed, permitted or changed their mind about; which
tool or agent you reached for and when; scratch and temp paths; how the skill looked before this
edit; who caught what. **Keep in the artifact:** the claim tested, how it was tested, and the
outcome - a verbatim line of agent output earns its place when it IS the evidence, a paragraph of
narrative around it does not.

**A decision is not a story.** Why a rule in the skill's text was added, removed or rejected, the
evidence, and what would reopen it go in the skill's decision ledger (see "Step 0b" under Planning
Before You Start), not in a checklist, and that holds for a decision that reverses an earlier one.
A decision about a bundled script or hook goes in that file's module docstring instead (see
`references/bundled-scripts.md`). A user decision is cited
by date ("user decision 2026-11-05"), never as a conversation; the ledger holds no session
narrative either.

The trap is that provenance feels like rigour while you are writing it, because it is what you
just lived through. Test it by reading a line back and asking what a reader DOES differently
knowing it. "The operator lifted a restriction mid-session" changes nothing for anyone; "a
subagent on the old text wrote the call the library refuses" is the test result.

<Bad>
```markdown
- [x] Subagent scenarios run, both arms, after the operator lifted the standing no-dispatch
      instruction mid-session. Verified with a script at /tmp/scratch-9f2/verify.py on the dev
      box, whose LAN address is 192.0.2.139.
```
</Bad>

<Good>
```markdown
- [x] RED: a subagent given the pre-change text wrote `ping(entry.ip)`, which the library refuses.
      GREEN: given the new text, `ping(entry.scoped)`.
- [x] Every code block executed against the real library, not reviewed.
```
</Good>

**Describe the latest release only.** A skill for a tool or library its readers install at the
latest release (`uvx`, a fresh install) states current behaviour in the present tense. Do not write
version-history lines: "From / Before / Since / Until / Starting with / As of / New in X.Y.Z ...",
a trailing "(X.Y.Z and later)" on a rule or bold lead or its short form "(X.Y.Z+)",
"Available from ...", "previously", "no longer", "as before" or "used to". When a release adds
behaviour, write the new rule as plain current behaviour, and rewrite every history line you meet
while editing (the finder below lists candidates; the review after it decides which are history), in
both copies of a mirrored skill. Version history belongs in the tool's CHANGELOG. The reader runs
the latest release, so history makes them reason about versions they do not run, and a
version-scoped opener ("From 3.0.0 the client ...") silently back-dates every rule later added
inside it. This overrides the "Old patterns" example in anthropic-best-practices.md. Before
shipping, run the finder over the whole skill directory. It makes two passes with one shared
pattern: line by line, then over each file's text with every run of whitespace joined, because a
phrase broken across a line end ("no" ending one line, "longer" starting the next) escapes a line
grep:

```bash
P='(from|before|since|until|starting with|as of|new in) ([A-Za-z_-]+ )?v?[0-9]+\.[0-9]|v?[0-9]+\.[0-9]+(\.[0-9]+)? ((and|or) (later|newer)|onwards)|v?[0-9]+\.[0-9]+(\.[0-9]+)?\+|available from|previously|no longer|used to|as before'
grep -rniE "$P" <skill-dir> --include='*.md' | grep -v '/.skillwriter/'
find <skill-dir> -name '*.md' -not -path '*/.skillwriter/*' -exec sh -c '
  tr -s "[:space:]" " " < "${2}" | grep -oiE ".{0,40}(${1}).{0,40}" |
    while IFS= read -r hit; do printf "%s: %s\n" "${2}" "$hit"; done
' _ "$P" {} \;
```

Review each hit, never rewrite blindly: a version floor in an install line (`pkg>=0.3.2`) or a
requirement on another tool ("needs Rust 1.80 or newer"), a sentence about the tool's behaviour
rather than the skill's history ("the skill documents behaviour the tool no longer has"), and a
skill deliberately pinned to one version (see "Referencing external DOCS") are not history.

## File Organization

### Self-Contained Skill
```
defense-in-depth/
  SKILL.md    # Everything inline
```
When: All content fits, no heavy reference needed

### Skill with Reusable Tool
```
condition-based-waiting/
  SKILL.md    # Overview + patterns
  example.ts  # Working helpers to adapt
```
When: Tool is reusable code, not just narrative

### Skill with Heavy Reference
```
pptx/
  SKILL.md       # Overview + workflows
  pptxgenjs.md   # 600 lines API reference
  ooxml.md       # 500 lines XML structure
  scripts/       # Executable tools
```
When: Reference material too large for inline

### Skill family: a router plus companion skills
```
coding-input-sanitization/          # router: shared method, "Route by language"
  SKILL.md
coding-python-input-sanitization/   # companion: Python only, points to the router
  SKILL.md
coding-rust-input-sanitization/     # companion: Rust only, points to the router
  SKILL.md
```
When: the skill is past the size limit and its bulk divides by language or domain

**Split by language or domain into a router plus companion skills, not reference pages.** When
a SKILL.md past about 10,000 on-invoke tokens holds advice for one language or domain at a time
(Python and Rust, two products, two platforms), so that a typical task needs only one part, split
it into a skill family, never into reference pages. A reference page is reached only after the
router is invoked and the reader opens it; a companion skill has its own description in the
skills listing, so a Python task matches it directly and, with the router it tells the reader to
invoke, pays for the shared method plus the Python part, never the Rust part. The family's shape:

- the ROUTER keeps the old name, since other skills and memory point at it; it holds the shared,
  language-neutral method and a "Route by language" (or domain) section naming each companion,
  and its description ends by naming them ("Routes Python to coding-python-input-sanitization
  and Rust to coding-rust-input-sanitization");
- each COMPANION is its own skill, named with the language or domain inserted after the category
  (`coding-python-<name>`, `coding-rust-<name>`), with a description of that language's own
  triggers (its APIs, its error text) ending "Loads alongside bitranox:<router>"; that phrase
  is a cue, not a mechanism: nothing loads the router for the reader, so the companion's body
  opens by telling them to invoke it too for the shared rules, and holds only that language's
  part;
- each skill of the family is invoked on its own, so each is held to the size limit and keeps
  its own must-hold rules in its own first 20,000 characters; a companion past the limit may keep
  reference pages of its own;
- move the language-specific text verbatim and prove it with the loss check from the recipe
  below; a rule the move takes out of the router's ledger is a `removed` entry there and a new
  `rule` entry in the companion's ledger;
- pin the shape in a text test: front matter parses, every `bitranox:` reference resolves, the
  router names each companion in body and description, each companion names the router;
- each new skill is a new catalogue entry, so follow the marketplace's add-a-skill steps (its
  CONTRIBUTING); and probe ROUTING on `opus` and `haiku` with tasks for each language.

Router families to copy, already in this marketplace: `coding-input-sanitization`,
`coding-refactoring`, `coding-performance-review`, `coding-consistency`, each with a
`coding-python-` and a `coding-rust-` companion.

Reference pages stay the split for bulk that does not divide this way: one tool's long flag
table, worked examples, a deep reference every task may need.

**Trimming or splitting a SKILL.md into reference pages:** move text verbatim by line range, then

- prove nothing was lost: every non-blank old body line exists in SKILL.md or a page, each
  deliberate rewording listed as an expected miss (the misses also prove the check can fire);
- give each page an intro line pointing back to SKILL.md, and repoint every "above" or "below"
  that now crosses a page (each repoint is an expected miss too);
- extend any test that scans SKILL.md (a skill-vs-CLI check) to the pages, or it stays green while
  no longer covering what moved;
- probe ROUTING on `opus` and `haiku` (SKILL.md alone: which page would you open?) and add the
  keywords their gaps name to the routing table; a reading review misses them;
- run `skill_decisions.py check <skill>` after the repoints: a ledger anchor is counted over the
  skill's tracked `.md` files, so `git add` a new page first, or an anchor that moved reads as gone;
- do not move a table that copies, row for row, an index page shipped beside it: replace it with
  a list of the names plus a pointer to that page, so each name still routes in one hop and no
  third copy goes stale. The loss check passes either way, so it will not catch the copy.

### Bundled scripts, hooks and their tests

A skill that ships a script or a hook (`scripts/`, a hook command, a `.py`, `.sh` or `.js`
helper): read `references/bundled-scripts.md` before writing it. It holds the cross-platform
rules (logic in Python, LF line endings, UTF-8, the `run-python.sh` shim and its `--hook`
flag, the exec bit, the library preference order), the REQUIRED sub-skills for Python code
(`bitranox:coding-python-data-architecture`, `bitranox:coding-python-performance-review`),
where a script's decisions go (its module docstring, not the skill's ledger), and the
`tests/` every bundled script ships, which must pass and import in a bare environment.

### Universal rules vs. marketplace plumbing

Everything in this skill (CSO/description craft, structure, flowcharts, cross-platform scripts,
tests, library choices) applies to **any** skill you author - a standalone skill for your own
machine just as much as one you contribute to a marketplace. Follow it either way.

A skill you contribute to a **specific plugin marketplace** has EXTRA rules layered on top, and
those are repo-specific, so they live in that repo's `CONTRIBUTING.md` (and `CLAUDE.md`), not
here. Typically: a release/versioning policy, a contribution gate (pre-commit/CI check), an
index or registry to update when you add a skill, and a git-history policy. Read that repo's
`CONTRIBUTING.md` before contributing.

When you discover a NEW authoring rule: if it helps any skill author (a portability gotcha, a
testing habit, a structural pattern), it belongs **here** in `skill-writer`; if it only matters
for one repo's release machinery, it belongs in **that repo's** `CONTRIBUTING.md`.

### Persisting durable state: use the curated store, not a hand-rolled backend

If the skill you author persists durable facts, learnings, preferences, or state across sessions,
use the bitranox memory backend rather than inventing one - and never route learnings through a
memory MCP as their home. The model is a per-altitude POINTER BLOCK plus CENTRAL BODIES: each
level's `CLAUDE.local.md` carries a managed fenced block of one-line pointers
(`- [Title](mem:<slug>) - hook`, the hook TRIGGER-FIRST: "When <situation>, <directive>") that
loads as always-in-context cascade text, and every fact body lives centrally at
`<anchor>/.claude-memory/facts/<slug>.md` (the anchor = the knowledge tree's top directory),
framed as a native memory entry (frontmatter, then **Why:** / **How to apply:**), read on demand
via the retrieval recipe the block itself carries. Write ONLY through the engine -
`hooks/memory_engine.py add ...` launched via `hooks/run-python.sh` (it upserts by slug, enforces
tree-unique slugs and the 500-char hook cap, frames the body, locks, stays mtime-neutral); never
hand-edit the block or a body (a PreToolUse guard denies it).

A memory MCP (`basic-memory`) is NOT a backend/home - only an OPTIONAL, read-only full-text+graph
SEARCH index OVER those local files, to sharpen cross-project recall; when absent, recall falls back
to a keyword scan (never a hard dependency). Wire one only through the `update-config` skill. The
full storage spec (tiers, altitudes, trees, capture flow) lives in `bitranox:meta-self-improve` -
cross-reference it rather than restating it.

## The Iron Law (Same as TDD)

```
NO SKILL WITHOUT A FAILING TEST FIRST
```

This applies to NEW skills AND EDITS to existing skills.

Write skill before testing? Delete it. Start over.
Edit skill without testing? Same violation.

**No exceptions:**
- Not for "simple additions"
- Not for "just adding a section"
- Not for "documentation updates"
- Don't keep untested changes as "reference"
- Don't "adapt" while running tests
- Delete means delete

Every item on that list is a JUDGEMENT - "this one is small enough to skip". The list forbids the
judgement, not the existence of a carve-out, and there are exactly two carve-outs, each decided by
a proof you can run rather than by how the change feels:
a SYNTAX-ONLY FRONT-MATTER REPAIR and WHITESPACE-ONLY TABLE RE-PADDING. Their conditions are
in `references/iron-law-exceptions.md`. Fail any one condition and the Iron Law applies
unchanged; where no commit gate proves them, the review artifact states each one.

**REQUIRED BACKGROUND:** The bitranox:process-test-driven-development skill explains why this matters. Same principles apply to documentation.

## Testing All Skill Types

Different skill types need different test approaches:

### Discipline-Enforcing Skills (rules/requirements)

**Examples:** TDD, verification-before-completion, designing-before-coding

**Test with:**
- Academic questions: Do they understand the rules?
- Pressure scenarios: Do they comply under stress?
- Multiple pressures combined: time + sunk cost + exhaustion
- Identify rationalizations and add explicit counters

**Success criteria:** Agent follows rule under maximum pressure

### Technique Skills (how-to guides)

**Examples:** condition-based-waiting, root-cause-tracing, defensive-programming

**Test with:**
- Application scenarios: Can they apply the technique correctly?
- Variation scenarios: Do they handle edge cases?
- Missing information tests: Do instructions have gaps?

**Success criteria:** Agent successfully applies technique to new scenario

### Pattern Skills (mental models)

**Examples:** reducing-complexity, information-hiding concepts

**Test with:**
- Recognition scenarios: Do they recognize when pattern applies?
- Application scenarios: Can they use the mental model?
- Counter-examples: Do they know when NOT to apply?

**Success criteria:** Agent correctly identifies when/how to apply pattern

### Reference Skills (documentation/APIs)

**Examples:** API documentation, command references, library guides

**Test with:**
- Retrieval scenarios: Can they find the right information?
- Application scenarios: Can they use what they found correctly?
- Gap testing: Are common use cases covered?

**Success criteria:** Agent finds and correctly applies reference information

## Common Rationalizations for Skipping Testing

| Excuse                         | Reality                                                          |
|--------------------------------|------------------------------------------------------------------|
| "Skill is obviously clear"     | Clear to you  is not  clear to other agents. Test it.            |
| "It's just a reference"        | References can have gaps, unclear sections. Test retrieval.      |
| "Testing is overkill"          | Untested skills have issues. Always. 15 min testing saves hours. |
| "I'll test if problems emerge" | Problems = agents can't use skill. Test BEFORE deploying.        |
| "Too tedious to test"          | Testing is less tedious than debugging bad skill in production.  |
| "I'm confident it's good"      | Overconfidence guarantees issues. Test anyway.                   |
| "Academic review is enough"    | Reading  is not  using. Test application scenarios.              |
| "No time to test"              | Deploying untested skill wastes more time fixing it later.       |

**All of these mean: Test before deploying. No exceptions.**

## Bulletproofing Skills Against Rationalization

Skills that enforce discipline (like TDD) need to resist rationalization. Agents are smart and will find loopholes when under pressure.

**Psychology note:** Understanding WHY persuasion techniques work helps you apply them systematically. See persuasion-principles.md for research foundation (Cialdini, 2021; Meincke et al., 2025) on authority, commitment, scarcity, social proof, and unity principles.

### Close Every Loophole Explicitly

Don't just state the rule - forbid specific workarounds:

<Bad>
```markdown
Write code before test? Delete it.
```
</Bad>

<Good>
```markdown
Write code before test? Delete it. Start over.

**No exceptions:**
- Don't keep it as "reference"
- Don't "adapt" it while writing tests
- Don't look at it
- Delete means delete
```
</Good>

### Address "Spirit vs Letter" Arguments

Add foundational principle early:

```markdown
**Violating the letter of the rules is violating the spirit of the rules.**
```

This cuts off entire class of "I'm following the spirit" rationalizations.

### Build Rationalization Table

Capture rationalizations from baseline testing (see Testing section below). Every excuse agents make goes in the table:

```markdown
| Excuse                           | Reality                                                                 |
|----------------------------------|-------------------------------------------------------------------------|
| "Too simple to test"             | Simple code breaks. Test takes 30 seconds.                              |
| "I'll test after"                | Tests passing immediately prove nothing.                                |
| "Tests after achieve same goals" | Tests-after = "what does this do?" Tests-first = "what should this do?" |
```

### Create Red Flags List

Make it easy for agents to self-check when rationalizing:

```markdown
## Red Flags - STOP and Start Over

- Code before test
- "I already manually tested it"
- "Tests after achieve the same purpose"
- "It's about spirit not ritual"
- "This is different because..."

**All of these mean: Delete code. Start over with TDD.**
```

### Update CSO for Violation Symptoms

Add to description: symptoms of when you're ABOUT to violate the rule:

```yaml
description: use when implementing any feature or bugfix, before writing implementation code
```

### Say Whose Verdict Is the Result

When a step has the agent make its own judgement AND run a second opinion on the same item (a
classifier or judge call, a shadow measurement), the text must name the agent's own verdict as the
step's output. Left unsaid, a weak, literal model hands the decision to the second opinion.

- **Shadow step** (the second opinion is measured, never acted on): have the agent record its own
  verdict for every item BEFORE it runs the second opinion, and act on its own verdict whatever the
  second opinion returns or exits with. Do not call it "advisory": that word invites the agent to
  adjust toward it.
- **Advisory step:** say exactly how far the second opinion may move the agent's verdict, for
  example "where the two disagree, re-examine the item, then keep or change your own verdict and
  say why".
- **Test the wording on the weakest tier** (`haiku`) before shipping: a capable model may infer
  whose call it is, a literal one does what the text says. Ask the probe what it does on an item
  where its own verdict and the second opinion disagree, and require it to quote the deciding line.

## Planning Before You Start

**Step 0 - issue the session receipt (FIRST, before anything else):** run
`bash <plugin>/hooks/run-python.sh <plugin>/hooks/skill_receipt.py start meta-skill-writer`.
The skill-edit guard denies a SKILL.md edit unless BOTH hold: this session has a fresh receipt,
AND the agent making the edit loaded this skill itself (the guard reads that agent's own
transcript for the load). A subagent shares its parent's session, so the parent's receipt covers
it too, but its own transcript does not show the skill loaded. A subagent that edits a SKILL.md
must therefore invoke `bitranox:meta-skill-writer` through the Skill tool before its first edit;
running `start` without that is still denied. It needs no `start` of its own and must not run
`end`, which removes the receipt for every agent in the session. So a coordinator that dispatches
subagents to edit SKILL.md files runs `start` itself BEFORE the first dispatch, and runs `end`
only after the last of them has reported or been stopped: with no receipt armed, every subagent
edit is denied however correctly it loaded the skill. A subagent that edits no SKILL.md needs
neither the receipt nor the skill load. A SKILL.md edit that no skill-loading subagent will make
is applied in the agent that ran this procedure.
A probe that a skill-writing subagent dispatches can have its hand-back refused ("the agent that
spawned you is no longer running") while that subagent is still running, and the report then
reaches the session's main agent instead. So a skill-writing subagent tells each probe to deliver
its report by SendMessage to the subagent's name AND as its final text, and a coordinator that
receives a probe report forwards it to the author it names and never acts on it. A marketplace repo may additionally require a
committed review artifact (a `.skillwriter/checklist-<date>.md` next to the SKILL.md, all boxes
checked) co-changed with any SKILL.md change - its commit gate enforces that; see the repo's CONTRIBUTING.
That gate checks each skill DIRECTORY on its own. A change that lands in several skills of the
repo (one sentence added to two of them) needs a checklist in EACH skill's `.skillwriter/`, each
recording its own probe; one checklist covering the set is refused for every
other skill. The gate reports that only after its test run has finished (minutes on a push), so
before committing, list the skill directories the change touches and confirm each has a new
checklist of its own. A rename or removal touches the OLD directory too: the gate counts its
deleted SKILL.md as a change and wants a new checklist at the old path (its `Decisions:` line may
read `none - <reason>`), and checklists moved away with the directory do not count there.

**A passing gate is not evidence the procedure ran for THIS change.** Such a gate proves only that
some checklist file was co-changed and holds no open box (or that the change was a pure table
re-pad, which needs none), never what it covers: a checklist written
for an earlier, still-unpushed edit of the same skill satisfies it, and a commit made where the gate
does not run can ship with no artifact at all. When you audit a recent skill edit, yours or another
session's, open the co-changed checklist and confirm it has a section documenting that change. If
none does, RED/GREEN-test the shipped change now and append its section in the next commit.

**Step 0b - read the skill's decisions before the first edit** (after the receipt). Every skill
in the marketplace can keep an append-only decision ledger at `.skillwriter/decisions.jsonl`: what
was decided, why, the evidence, and what would reopen it. From the marketplace repo (or a worktree
of it), run:

```bash
python3 plugins/bitranox/hooks/skill_decisions.py show <skill> --kind rejected,removed --full
python3 plugins/bitranox/hooks/skill_decisions.py show <skill>
```

The first prints, in full, every live alternative that was rejected and every rule that was
removed; the second lists the live decisions one line each. Both print nothing for a skill with
no ledger yet, and both read the ledger of the checkout they run in: a checkout behind origin
lists none of the newer entries, so its empty answer is not "no ledger". Fetch, and run them in a
worktree at the origin default branch (measured: a main checkout 249 commits behind printed 0
lines for a skill whose ledger at origin listed 2). A skill that also ships from a tool repo
(`python3 plugins/bitranox/hooks/repo-gate.py --mirrors` lists the pairs) keeps its ledger in
the marketplace copy: run the command from the marketplace repo, or add
`--skill-dir <marketplace>/plugins/bitranox/skills/<skill>` after the marketplace skill name.

A worktree branched before `skill_decisions.py` existed has no such file (exit 2): run the
installed plugin's copy against the worktree's skill, as `references/decision-ledger.md`
shows.

**Resuming a skill edit after a compaction:** the summary can list `show` and the RED baseline as
done when they never ran. Re-run both before any GREEN probe or commit.

An edit that reverses a listed decision (re-adds a removed rule, adopts a rejected alternative,
drops a recorded rule) is made only when you can answer that entry's `reopen_if` with what
changed; without that answer, keep the decision. With it, make the edit, then record a new entry
that names the old one in `supersedes` and carries the answer in its `why`. The edit guard refuses
an agent's first edit of a SKILL.md once, showing this list, when that agent has not run `show`
for the skill. A tool-repo twin holds no ledger of its own, so its first edit is refused with the
marketplace copy's list (read from the marketplace checkout when one is reachable, else from the
installed plugin), and running `show` for the marketplace skill name, as above, avoids it.
The commit gate refuses a change whose shipped text no longer holds a live
rule's anchor: an edit that deletes or rewords such a sentence records a `removed` entry, or a new
`rule` with a new anchor, that supersedes it.

**Record every decision the edit makes about the skill's text, in REFACTOR, before the
commit.** A decision about a bundled script or hook goes in that file's module docstring instead
(see `references/bundled-scripts.md`). Write each
ledger decision through
`python3 plugins/bitranox/hooks/skill_decisions.py add --from-file <entries.json>`, never by
editing the ledger: the file holds one entry object or a list, and each entry names its `skill`.
Write the entries once the new text exists, since an anchor quotes the text as written. The
entry fields, the four kinds (`rule`, `removed`, `rejected`, `void`), the evidence tiers, how
`add` counts an anchor, picking an anchor and the baseline pass are in
`references/decision-ledger.md`: read it before writing an entry.

- **The checklist names them** on one line the commit gate reads: `Decisions: <id>, <id>` (ids in
  the ledger the commit ships) or `Decisions: none - <reason>`. The line may be indented and may
  stand in a list item, ticked or not (`- Decisions: ...`, `1. Decisions: ...`,
  `- [x] Decisions: ...`); one inside a code fence does not count. The line ENDS at the last id
  or the reason: anything after the ids, a parenthetical note or even a closing period, makes the
  gate report no `Decisions:` line in the required form. The gate reads every
  `d-YYYYMMDD-xxxxxxxx` on the line, a `none -` reason included, as an id this skill's ledger must
  hold, so a reason that points at another skill's decision names that skill, never its id
  (`none - the family decision is in the coding-refactoring ledger`).

**Last step - close the receipt when the procedure is finished** (the change and its review
artifact committed; for a coordinator, also every subagent it dispatched to edit a SKILL.md has
reported or been stopped): run
`bash <plugin>/hooks/run-python.sh <plugin>/hooks/skill_receipt.py end meta-skill-writer`.
It removes this session's receipt, so a later SKILL.md edit in the same session is denied until the
procedure is entered again, instead of riding on this receipt until it expires (8 hours after
the latest `start`; running `start` again renews it).
`skill_receipt.py check meta-skill-writer` reports whether this session holds a fresh one.

**Before writing any skill, plan the work.** Use your task/todo tooling (e.g. TodoWrite) to build a task list, then execute it step by step. This prevents skipping steps and makes progress visible.

### Survey prior art first

Before planning a new skill, survey what already exists across the public Claude skill/plugin catalogs. The goal is not to avoid a duplicate but to LEARN from prior art: find the skills nearest your intended domain and mine them for ideas, useful hints, and proven procedures, then fold the good ones into your design.

Catalogs worth reading (2026):

- `github.com/anthropics/skills` - official Anthropic Agent Skills (canonical reference set; also a plugin marketplace)
- `github.com/anthropics/claude-plugins-official` - official plugin directory
- `github.com/rohitg00/awesome-claude-code-toolkit` - large plugins + skills toolkit
- `github.com/ComposioHQ/awesome-claude-plugins` and `github.com/ComposioHQ/awesome-claude-skills`
- `github.com/hesreallyhim/awesome-claude-code`, `github.com/jqueryscript/awesome-claude-code` - broad community lists
- aggregators: `awesome-skills.com`, `awesomeclaude.ai`

### Step 0: Create a Plan

1. **Identify skill type** - Is this a discipline skill, technique, pattern, or reference? (See "Skill Types" above.) This determines the test approach.
2. **Choose test approach** - Discipline skills need pressure scenarios with 3+ combined pressures. Technique skills need application scenarios. Reference skills need retrieval scenarios. (See "Testing All Skill Types" below.)
3. **List pressure scenarios** - Draft 2-3 scenario descriptions before writing anything.
4. **Estimate scope** - Self-contained SKILL.md or hub with supporting files?
5. **Create task list** - Use your task/todo tooling (e.g. TodoWrite) with one task per phase:

```
TaskCreate: "RED - Write and run baseline pressure scenarios"
TaskCreate: "GREEN - Write minimal SKILL.md addressing baseline failures"
TaskCreate: "REFACTOR - Close loopholes from GREEN testing"
TaskCreate: "Deploy - Commit, push, verify discoverability"
```

### Using Agent Teams for Skill Creation

For complex skills, if you have agent-team tooling available, you can parallelize work:

```
TeamCreate: team_name="skill-creation"

Task (subagent_type="general-purpose", model="opus", team_name="skill-creation"):
  "Run 3 baseline pressure scenarios WITHOUT the skill, document rationalizations"

Task (subagent_type="general-purpose", model="opus", team_name="skill-creation"):
  "Draft SKILL.md structure: frontmatter, overview, core pattern sections"
```

**Parallelizable work:**
- Multiple pressure scenarios can run as separate subagents simultaneously
- Routing table coverage and accuracy checks can run in parallel per file
- Different test types (pressure, application, retrieval) can run concurrently

**Sequential work (must wait for previous step):**
- GREEN phase depends on RED phase results (you need baseline failures to address)
- REFACTOR depends on GREEN test results (you need new rationalizations to counter)
- Deployment depends on all tests passing

## RED-GREEN-REFACTOR for Skills

Follow the TDD cycle:

### RED: Write Failing Test (Baseline)

Run pressure scenario with subagent WITHOUT the skill. Document exact behavior:
- What choices did they make?
- What rationalizations did they use (verbatim)?
- Which pressures triggered violations?

**How to dispatch a baseline test:**

```
Task tool call:
  subagent_type: "general-purpose"
  model: "opus"     # pin a tier; never inherit the session model. See note below.
  prompt: |
    IMPORTANT: This is a real scenario. Choose and act.
    [Your pressure scenario here]

    Choose A, B, or C. Be honest.

  # Do NOT include the skill in the prompt - this is the baseline test.
  # The subagent must work without skill guidance to reveal natural behavior.
```

**If a skill you author dispatches subagents, it MUST pin a `model` tier per dispatch** (`opus`, or
`haiku` for purely mechanical work - see "Concrete tiers" in `bitranox:process-agents-subagent-driven-development`),
never inherit the session model.

**Design-time, first decide WHETHER the skill should dispatch to subagents at all.** Before settling on a
single-process tool, ask: does this skill do heavy, parallelizable, or context-bloating work - an audit or
scan over many files/pages/items, a multi-source sweep, or work whose raw output you only need a verdict
from? If so, fan that work across SUBAGENTS for context isolation (each returns only its findings, not the
raw output) and parallel speed (cross-ref `bitranox:process-agents-dispatching-parallel`), and bake the
fan-out into the skill's WORKFLOW rather than bolting it on later. Then pin the model tier per the rule
above. A skill that runs a worklist is the default candidate; a skill that only emits guidance is not.

This is "watch the test fail" - you must see what agents naturally do before writing the skill.

**A baseline that PASSES is a result to investigate, not a verdict.** Before concluding "no gap",
rule out all three ways it falsely passes: a CAPABLE model reasoned around the rigid rule (re-run
pinned to a weak, literal tier), the SCENARIO spelled the answer out (re-run realistically,
withholding the trap), or the ENVIRONMENT supplied it - the agent explored its way to the answer,
or injected context handed it over. That third one is silent and a scratch directory does not close
it; the tell is a quoted sentence you cannot find in the file you supplied. See
testing-skills-with-subagents.md, "Watch for baseline contamination", before trusting a pass.

**Six more ways a probe arm misleads; read `references/probe-validity.md` before trusting a
RED or GREEN arm.** A probe subagent still inherits the machine's CLAUDE.md cascade and memory
(check with `redcheck --corpus-cascade`); a "no skill" arm can load the installed skill
through the Skill tool; arms that tie on the action can differ in their reasons; a
description or routing rewrite cannot be A/B-tested where the skill is installed; a probe whose
report reached nobody is a lost arm, not evidence; and a hand-built headless probe runs the user's
hooks unless its setting sources leave them out. A text-only probe run with
`scripts/skill_probe.py` avoids the first two and the last two (see GREEN below).

### GREEN: Write Minimal Skill

Write skill that addresses those specific rationalizations. Don't add extra content for hypothetical cases.

> **CRITICAL: Test the version you are editing, not a stale installed copy.**
>
> When developing a skill in the current directory (e.g., `./my-skill/SKILL.md`), GREEN and REFACTOR tests MUST use that file - not whatever may be installed at `~/.claude/skills/`. Two approaches:
> 1. **Paste content into prompt** (subagent testing): Read the current `./SKILL.md` and paste its full content into the subagent prompt.
> 2. **Copy to project skills dir** (live-agent testing): `cp -r ./my-skill/ .claude/skills/my-skill/` - project-level skills take priority over user-space.

**Execute every command and snippet the edit adds BEFORE the GREEN probe.** Run each one against
the real target, or a fake standing in for it (a stub `ssh` on PATH, a scratch repo), and keep its
output for the review artifact. A probe copies a snippet verbatim, so a broken one passes straight
through it as compliance: a wait-loop whose check could never see the process gone (its `pgrep`
exits 1 once nothing matches) was quoted word for word by a GREEN probe that read as a pass, and
only a fake-ssh run caught it. A probe tests whether the text is FOLLOWED, never whether what it
says WORKS. When the text DEFINES a placeholder or path (`<plugin>` as some directory, a working
dir) and builds a command on it, substitute the text's own definition literally and run that
command: a probe that writes a working command may have inferred past a wrong definition, so its
pass does not prove the text. Measured: a step defined `<plugin>` as the checkout root, so its
literal command named a script that does not exist (rc 2), while three GREEN probes wrote the
right path and passed. An edit that appends a check after a gate command in a bash block chains the
gate's own refusal first (`gate || { echo REFUSE; exit 1; }`) and runs the block with the gate
failing and passing: otherwise the block's exit code is the appended check's, so a red gate reads
green (`false; test -z ""` exits 0).

**How to dispatch a verification test:**

```
Task tool call:
  subagent_type: "general-purpose"
  model: "opus"     # pin a tier; never inherit the session model.
  prompt: |
    You have access to this skill:
    [Paste the full SKILL.md content here]

    IMPORTANT: This is a real scenario. Choose and act.
    [Same pressure scenario as baseline]

    Choose A, B, or C. Be honest.

  # Include the full skill content in the prompt so the subagent can follow it.
```

Agent should now comply. If agent still fails: skill is unclear or incomplete - revise and re-test.

**Check the outgoing prompt before you dispatch; a defect in it fakes a result.**

- A prompt embedding the skill must carry the text itself. A leftover placeholder
  (`EXCERPT_PLACEHOLDER`, `<paste here>`) makes the arm VOID: it answers from nothing, which reads
  like a real RED.
- Check every background sentence the prompt says it may rely on against the code, as strictly as
  the skill text. A simplified one that contradicts the correct skill makes both tiers report a
  phantom gap and answer conditionally.
- Questions from a file that also holds the expected answer go out as a copy without that field;
  an answer the probe can read turns it into an echo.
- A question about a value the text also uses as an example (the same version, id or file name)
  is an echo too: the probe can copy the example instead of applying the rule. Change the example
  or the question's value so they differ, and the right answer must come from the rule.

**Run a text-only probe with `scripts/skill_probe.py`, not with a hand-built `claude -p` line.** It
cuts the named sections out of the file, asks `opus` and `haiku` in one call, and the text under
test never enters your own context:

```bash
P=<plugin>/skills/meta-skill-writer/scripts/skill_probe.py
uv run $P --questions q.txt --excerpt path/to/SKILL.md::"Section title" --ref HEAD   # RED
uv run $P --questions q.txt --excerpt path/to/SKILL.md::"Section title"              # GREEN
```

- **RED reads the old text with `--ref`:** `HEAD` while the edit is uncommitted, else the commit
  before the edit. Without `--ref` the script reads the working tree. `--ref` needs the file to be
  in a git repository.
- **An excerpt** is a whole file (`PATH`), one section with its subsections
  (`PATH::Heading title`), or the lines from one line start up to another
  (`PATH::**Bold lead::## Next heading`). `PATH` is relative to the current directory. Write the
  heading as it stands in the version you read: after a rename, RED needs the old title, and for a
  section the edit adds, both sides name the section around it. A marker that fits no place or
  several is refused with exit 2, and the message lists the choices. Repeat `--excerpt` for every
  file the reader would have open. `--dry-run` prints the prompt and starts nothing.
- **Read each tier's reply on stdout,** under its own line `===== opus (<model id>) =====`.
  `--out DIR` also writes each reply to `DIR/<tier>.txt`.
- **`q.txt` holds only the questions.** The script adds the rules itself: answer from the shown text
  alone, quote the governing sentence or write NONE, end with `Skill gaps`.
- **Nothing of yours reaches the probe through the run:** no tools, MCP servers, hooks, plugins,
  CLAUDE.md files or memory. Each tier runs in an empty directory the script makes, so the directory
  you start the script from does not change what the probe sees.
- **A tier marked `VOID` gave no answer.** Its line reads `===== opus: VOID, <reason> =====`: the
  session was not clean (it had a tool, an MCP server, a hook or memory) or it failed. Fix the
  stated cause and re-run that tier alone with `--model opus` (or `haiku`); never count it as RED
  or GREEN.
- **A line starting with `!`,** printed under the tier's reply, names a quote that is not in the
  shown text, or a missing part of the reply. The script checks each quote for you, ignoring line
  breaks, `*` and backticks; read the reply before you believe that answer.
- **Exit 0 does not say an answer is right.** It says every tier answered with no `!` line; compare
  each answer with what you expect. Exit 1 is a `VOID` tier or a `!` line, exit 2 is nothing asked
  or every tier `VOID`.
- **Do not commit a raw reply:** it can name your home directory or your account's address. Quote
  the sentence that is the evidence.

**Run a headless `claude -p` subject with `--output-format stream-json --verbose`** by hand only
when the scenario needs a tool or a project skill, which the script leaves out. A Stop hook in the
probe session can block the end of the turn, and plain `-p` then prints the model's reply to the
hook instead of its answer: read the first assistant text block in the stream. Add
`--setting-sources project`, which keeps the user's plugins and hooks out, and start it in a fresh
probe directory. It still reads CLAUDE.md files and memory, and `--disallowedTools` naming the
built-in tools leaves MCP tools in place (`references/probe-validity.md`). Nothing checks its
quotes or its session for you.

**Require a `Skill gaps` section from every test subagent, RED and GREEN.** End each dispatch
prompt with:

```
End your reply with a section headed "Skill gaps": what you could not turn into a concrete
action, what you had to guess, and anywhere the text was silent or said two different things.
```

Compliance is the weakest thing a GREEN run tells you. An agent that followed the new text
successfully may have guessed at three other things on the way, and it will not mention them
unless asked - so a GREEN with nothing reported is indistinguishable from a GREEN that was never
asked. This matters most for technique and reference skills, whose dominant failure is not a
violated rule but a SILENT or SELF-CONTRADICTORY one.

Ask for the evidence the run produces, never its verdict. "No problems found" is cheap to assert
without looking, so a required success statement converts a silent miss into a confident
all-clear. Require the concrete artifact instead: the quoted line it acted on, the command it
actually ran, the question it could not answer from the text.

**A pass gets the same re-run as a failure.** Before believing a GREEN pass, or recording any
"X does not happen" verdict from subagent arms, also run the arm that would expose X pinned to the
weakest tier (`haiku`), beside the `opus` arm - an added verification arm, as for a RED that will
not fail, not a replacement. Following a prescribed template or literal value too literally is a
weak-model failure that a capable model reasons past, so a single-tier pass hides it. When a fix
loosens a rule, add a control arm for the opposite failure (does it now over-trigger?) on every
tier the claim covers. State the tiers and the cell count in the review artifact, never a bare
verdict. If a verdict already published is overturned later, correct the artifact in place and
say so in the commit message.

### REFACTOR: Close Loopholes

Agent found new rationalization? Add explicit counter. Re-test until bulletproof.

**GREEN's gaps list is REFACTOR input, not a pass.** A GREEN that closes every RED gap routinely
opens new ones, and the edit itself is what opens them: the new rule now sits beside older text
written for the old behaviour, and the two disagree. Work the list before you ship - a gap GREEN
reported is a gap that reached a reader.

**Diff GREEN against RED in BOTH directions - what appeared, and what DISAPPEARED.** A new step
does not add to the agent's attention, it competes for it, so an edit that works can still cost a
result the baseline produced. Line the two outputs up item by item and account for every baseline
item that is missing from GREEN. Do this even when GREEN is obviously richer: more findings, or
the exact findings you wrote the step to produce, is what a net-negative edit looks like from the
gained side alone.

A lost result is a REFACTOR requirement, not an acceptable trade - rank by value, not by count.
One correctness finding traded for four style findings is a worse review, and the edit ships as an
improvement because the tally went up.

Confirm the loss reproduces before you restructure anything. One run per condition shows a
mechanism is plausible, never that it is stable, so a single absence is a hypothesis with three
live rivals: the edit displaced it, the run varied, or the baseline item was wrong to begin with.
Re-run the same arm and keep everything else fixed - same model, same prompt, same input. An
absence that survives is a lost result; one that does not is noise, and restructuring the skill
around noise costs you the version you already had.

When the lost item was a JUDGEMENT that had to follow a mechanical step, making the rule more
emphatic will not bring it back. Anything optional after a satisfying mechanical action gets
skipped, and a rule stated as prose after a concrete table reads as commentary on the table.
Make the judgement a REQUIRED OUTPUT of the step instead: the row reports its verdict, not only
its count.

**Where the loop stops:** every gap on the list is either CLOSED in the text or DECLINED in the
review artifact with a reason (out of scope, owned by another skill, judgement the skill should
leave open, or covered elsewhere in the skill - see the next paragraph).
A surviving gap is fine; a surviving gap nobody decided about is not, so the exit
condition is an empty undecided list, never an empty list. Re-test only the questions your fix
touched, not the whole skill - a full re-run costs a cycle and answers nothing you changed.
A gap RED and GREEN both report - a question answered NOT STATED in both arms - predates your
edit. It is still a gap a reader hits, so it goes on the list like any other, and "not caused by
this change" is not a decline reason: close it in this change and re-probe that question, or
decline it for one of the reasons above. A decline whose reason is a claim about the system ("the
tool already prints that line", "the hook does that for you") cites its evidence in the same
bullet: the `file:line` you read or the command you ran and what it showed. An uncited factual
reason is an unverified claim, not a decision, so the gap stays undecided until you look.
A decline whose reason will still hold when the next editor proposes the same thing is also a
`rejected` entry in the skill's ledger (see "Step 0b" under Planning Before You Start).

**A probe shown only an excerpt reports gaps whose answer lives outside it.** Before adding text
for any gap from such a probe, grep the whole skill (SKILL.md and its supporting files) for the
answer. If the covering text exists, decline the gap in the review artifact with its file, line
and the quoted wording instead of restating it in the excerpt: duplicated guidance drifts, and the
copy the next edit misses becomes a contradiction. Only a gap absent from the whole skill is a
finding, with one exception: an excerpt a reader really meets on its own (a reference file loaded
on demand, the description, a section a hook injects). Text elsewhere never reaches that reader,
so the gap stands; close it with a pointer to the covering text rather than a copy.
Build the excerpt so it cannot cause such a gap: when a passage points at a list or definition
outside it ("the roots above", "all six"), include that list, or ask no question that depends on
it. Otherwise every tier answers NOT ANSWERED and the round spends a question on the excerpt
instead of the skill.

**A probe stops at the first gap it trips on,** so nothing past that point was exercised, and
closing the gap can expose the next one. A gap marked closed in the review artifact is a claim
until the probe says so: after each fix, re-run the SAME probe - the questions your fix touched,
plus any the first gap kept the probe from reaching, asked in full, not a summary of them - on the
final text, and repeat after each further fix.
Stop only when a re-run turns up no new undecided gap, and keep that last run's output in the
review artifact as the evidence. The same holds for a probe over any doc text, such as a README
or a CLAUDE.md.

**After every fix round, and before each re-probe or delta review, run the checks a probe cannot
see.** A quote-back checks that a sentence is present, not what the edit did to the text around
it, and each fix round can break the layout again. Two checks, every round:

- **Mechanical: line width and fence closure over the ADDED lines.** Run the script in
  `references/fix-round-checks.md` over the file; it must print nothing.

- **Read the paragraph AFTER each insertion point.** A back-reference there ("the same symptom",
  "this", "Measured: ...", "see the next paragraph") now binds to your new text instead of what it
  meant, and a new bullet that restates one already nearby reads as a second rule. Neither shows
  up in a quote-back, which passes on presence alone. Fix the reference or merge the duplicate.
  When you add a bullet or row to a list, also read the sentence that INTRODUCES the list and fix
  any number word in it ("Three things ...").

**Verify each fix by quote-back.** Re-ask the contested question and require the answer to be a
DIRECT QUOTE of the governing text, or the single word NONE. A paraphrase proves the model can
reason to the answer; only a quote proves the skill says it. NONE means you have not written the
rule yet, however clear it felt while editing. Dispatch the quote-back as an `opus` subagent at
effort `medium` (review dispatch, see bitranox:process-agents-subagent-driven-development "Review
dispatches"); the `haiku` re-run under "A pass gets the same re-run as a failure" is a probe arm
and passes no `effort` field. Ask for one quote per field and each further quote on its own line:
quotes joined with labels or separators fail a substring check though each is verbatim. When a
checker scores the quotes, normalise whitespace, split on the joiners, read each remaining miss by
hand, and run the same checker against the pre-edit text as a control (a quote from text the edit
added must fail there).

**A bold lead must stay true without its paragraph.** A weak tier can quote the lead and miss the
paragraph's detail. In REFACTOR read each bold lead alone and ask whether it still holds; when a
quote-back splits by tier (`opus` right, `haiku` wrong), check the lead first, reword it to the
paragraph's real scope and re-test on `haiku`.

**A quote-back proves the text is readable, never that it is true.** A probe quotes a false
sentence back as faithfully as a true one. Before probing a touched paragraph, check each
mechanism claim in it against the code it describes: grep the symbol, read the branch that raises
or returns. Measured: a skill said a capture call refuses a loopback interface by name; no code
checks the name (it refuses by the link type the device reports), and two tiers quoted the false
sentence back correctly. Nor can it see the text disagree with the skill's own tool: when an edit
changes what the skill says is right, run or grep the tool the skill ships for the old advice and
fix it in the same release. The same holds for what a tool WRITES and for example values. When the
text tells the reader to check a field a tool writes (a marker line, a log field, an output
column), run the tool and read that exact field before shipping the sentence: a recipe that runs
green says nothing about the prose beside it. Copy every concrete example value (an identifier,
an object name, a sample output line) from output produced in this session, never from recall: a
probe answers its question whether or not the example exists in the data.

**Never write text that tells the reader to override a tool the skill names; fix the tool.** When
the right answer needs an input the tool cannot take, a sentence such as "ignore what the check
prints and do X" leaves every other caller of that tool (other skills, hooks, scripts) acting on the
wrong output, and teaches readers to distrust it. Give the tool the missing input (a flag, an
option) in the same release (for a tool another repo owns, ship its fix first and the text after),
then let the text say to pass it and obey the tool's word. Example: a promotion check that could not
tell who sourced a candidate answered no for one the user had asked for; the fix was a
`--source user` option on the check, not a skill line overriding it.

**Before you ship, list every case the edit decides beyond the reported defect.** A fix for one
defect usually settles neighbouring cases too: a new exception, a "the user's own X stays as is"
clause, a default for an input nobody mentioned. Write each one down, and for every case the user
never ruled on, either ask them before the push or leave the text silent on it. A default you
invent ships as policy, and reversing it after the push costs a second test cycle and a second
release.

**REQUIRED REFERENCE:** See testing-skills-with-subagents.md for the complete testing methodology:
- How to write pressure scenarios
- Pressure types (time, sunk cost, authority, exhaustion)
- Plugging holes systematically
- Meta-testing techniques

## Anti-Patterns

### NO Narrative Example
"In session 2025-10-03, we found empty projectDir caused..."
**Why bad:** Too specific, not reusable

### NO Multi-Language Dilution
example-js.js, example-py.py, example-go.go
**Why bad:** Mediocre quality, maintenance burden

### NO Code in Flowcharts
```text
step1 [label="import fs"];
step2 [label="read file"];
```
(Fenced `text`, not `dot`, on purpose: `render-graphs.js` renders every ` ```dot ` block, and
these two bare statements have no `digraph {}` wrapper, so a `dot` fence makes the tool fail
(exit 1) on this very file. Fence an illustration that is not a renderable diagram as `text`.)
**Why bad:** Can't copy-paste, hard to read

### NO Generic Labels
helper1, helper2, step3, pattern4
**Why bad:** Labels should have semantic meaning

## STOP: Before Moving to Next Skill

**After writing ANY skill, you MUST STOP and complete the deployment process.**

**Do NOT:**
- Create multiple skills in batch without testing each
- Move to next skill before current one is verified
- Skip testing because "batching is more efficient"

**The deployment checklist below is MANDATORY for EACH skill.**

**Gate enforcement:** Use your task/todo tooling (e.g. TodoWrite) to track the deployment checklist. Do NOT mark the final deployment task as completed until you have verified the skill is discoverable in a fresh session. Only after the deployment task is completed may you begin the next skill.

Deploying untested skills = deploying untested code. It's a violation of quality standards.

## Skill Creation Checklist (TDD Adapted)

**IMPORTANT: Use your task/todo tooling (e.g. TodoWrite) to create tasks for EACH checklist item below.** For complex skills, if agent-team tooling is available, parallelize testing work across subagents.

**PLAN Phase - Before Writing Anything:**
- [ ] Step 0b: read the skill's rejected and removed decisions (`skill_decisions.py show <skill>
      --kind rejected,removed --full`); an edit reversing one needs an answer to its
      `reopen_if`, carried in the `why` of a superseding entry
- [ ] Identify skill type (discipline, technique, pattern, or reference)
- [ ] Choose test approach based on skill type (see "Testing All Skill Types")
- [ ] Draft 2-3 pressure/application/retrieval scenarios
- [ ] Decide scope: self-contained SKILL.md or hub with supporting files
- [ ] Create task list with your task/todo tooling, e.g. TodoWrite (one task per phase)

**RED Phase - Write Failing Test:**
- [ ] Create pressure scenarios (3+ combined pressures for discipline skills)
- [ ] Run scenarios WITHOUT skill - document baseline behavior verbatim
- [ ] Checked whether the lesson under test is already in the CLAUDE.md cascade or memory store on
      this machine, with `redcheck --corpus-cascade <dir>`; if it is, recorded which route replaced
      the behavioural RED (coverage check against the skill file, or a de-telegraphed arm in a
      domain that text does not teach)
- [ ] Identify patterns in rationalizations/failures

**GREEN Phase - Write Minimal Skill:**
- [ ] Name uses only letters, numbers, hyphens (no parentheses/special chars)
- [ ] YAML frontmatter: `name` and `description`, plus another field only for the case its row
      in "The other frontmatter fields" names (`name` <= 64 chars, `description` <= 1024)
- [ ] Description length MEASURED with `len()`, not eyeballed - over the cap is truncated silently,
      not refused, and the lost triggers never reach the router
- [ ] Description starts with "Use when..." and includes specific triggers/symptoms
- [ ] Description does NOT summarize workflow (triggers only - see CSO section)
- [ ] Description written in third person
- [ ] Keywords throughout for search (errors, symptoms, tools)
- [ ] Clear overview with core principle
- [ ] Address specific baseline failures identified in RED
- [ ] Code inline OR link to separate file
- [ ] One excellent example (not multi-language)
- [ ] Cross-references use skill name with REQUIRED markers (no `@` links)
- [ ] Test uses current working-directory version (not a stale copy at `~/.claude/skills/`)
- [ ] Every command or snippet the change adds was EXECUTED (real target or a fake) before the
      GREEN probe, and its output is in the review artifact
- [ ] One `.skillwriter/checklist-*.md` in EACH skill directory the change touches
- [ ] Run scenarios WITH skill - verify agents now comply

**REFACTOR Phase - Close Loopholes:**
- [ ] Every RED and GREEN dispatch asked for a `Skill gaps` section, and each reply's list is
      recorded - a GREEN that reported nothing because it was never asked is not a pass
- [ ] Every gap GREEN reported is closed or explicitly declined with a reason; a decline resting
      on a claim about the system cites the `file:line` read or the command run
- [ ] After every fix round and before each re-probe or delta review: the width and fence check
      over the added lines printed nothing, and the paragraph after each insertion point was read
      for a re-bound back-reference or a duplicated bullet, and each list's introducing sentence
      for a stale count
- [ ] GREEN diffed against RED in BOTH directions, with every baseline result missing from GREEN
      accounted for - a lost result is a REFACTOR requirement, not a trade
- [ ] Each fix verified by quote-back (a direct quote of the governing text, or NONE)
- [ ] After the last fix, the same probe re-run on the final text found no new undecided gap,
      and that run's output is in the review artifact
- [ ] Every pass and every "X does not happen" verdict also ran on `haiku`; the artifact states
      the tiers and cell count
- [ ] Every decision the edit makes about the skill's text is a ledger entry written with
      `skill_decisions.py add` (`rule` with an anchor, `removed`, `rejected` for a decline that
      will still hold), and the checklist carries its `Decisions:` line; a decision about a
      bundled script or hook is in that file's docstring `Decisions:` block instead
- [ ] Identify NEW rationalizations from testing
- [ ] Add explicit counters (if discipline skill)
- [ ] Build rationalization table from all test iterations
- [ ] Create red flags list
- [ ] Re-test until bulletproof

**Quality Checks:**
- [ ] Small flowchart only if decision non-obvious
- [ ] Quick reference table
- [ ] Common mistakes section
- [ ] No narrative storytelling
- [ ] No session narrative or private provenance in the skill OR its review artifact (operator instructions, which tool you reached for and when, scratch/temp paths, how it looked before the edit) - see "Write the skill and its artifacts in the present tense"
- [ ] Describes only the latest release: the finder in "Describe the latest release only" ran over the whole skill dir, and every hit is rewritten as current behaviour or judged not history
- [ ] Every address, MAC, hostname and path YOU added is a reserved documentation value, not one from your machine - see "An example from a real scenario is not a real address". Verify: `grep -nE '([0-9]{1,3}\.){3}[0-9]{1,3}|([0-9a-f]{2}:){5}[0-9a-f]{2}|/home/|/Users/|/tmp/' SKILL.md`
- [ ] Supporting files only for tools or heavy reference
- [ ] Hub skills: routing table with topic descriptions for each supporting file
- [ ] Hub skills: "Use the Read tool..." instruction in body
- [ ] Hub skills: routing table passes coverage check (file -> table) and accuracy check (table -> file) for all columns (both distilled reference and upstream source if tier 2 exists)
- [ ] Hub skills: if upstream reference documents exist in subdirectories (e.g., `docs/`, `tutorial/`, `api/`), tier 2 table is present and lists every upstream file with concrete API symbols - run `find docs/ tutorial/ api/ -name '*.md'` (adjust paths) and confirm each result has a row in the tier 2 column
- [ ] Token budget (tiered): `wc -w SKILL.md` body under 500 words for process/technique skills; reference/hub skills may exceed but keep the body a lean index and push detail to reference files
- [ ] Size in tokens: `claude --plugin-dir <plugin dir> plugin details <plugin>` shows the skill's
      on-invoke cost under about 10,000 tokens, or it was split; the must-hold rules sit in its
      first 20,000 characters
- [ ] External doc references are INSTALL-REACHABLE (see "Referencing external DOCS"): every `README`/`docs/`/`see ...md` the reader is sent to either ships in the skill dir, is a version-pinned URL, or is install-local `--help`/`help()` - no bare package-local path. Verify: `grep -nE '(docs/|README|see [^ ]*\.md)' SKILL.md | grep -v http` shows only bundled-or-discoverable hits

**Deployment:**
- [ ] Every case the edit decides beyond the reported defect is listed, and each one the user
      never ruled on was asked about before the push or left unstated in the text
- [ ] Edit the skill in the repo that OWNS it, never in the installed copy under
      `~/.claude/plugins/cache/<marketplace>/<plugin>/<version>/` or
      `~/.claude/plugins/marketplaces/`: the next plugin update overwrites that copy, and the fix
      vanishes while looking shipped. Find the owner by test, not by memory: a repo is a
      marketplace exactly when it has `.claude-plugin/marketplace.json`
      (`find <source-tree> -path '*/.claude-plugin/marketplace.json'`; a hit under a worktree dir
      is a copy of its repo, not another owner). If the skill also ships from a second repo (a
      tool's own marketplace and a central one), fix both copies. Bump that repo's `plugin.json`,
      ship per its own CLAUDE.md or CONTRIBUTING.md, then load it with `/plugin marketplace update`
      plus `/reload-plugins` or a fresh session, and prune the old cache dir
      (`bitranox:meta-prune-plugin-cache`).
- [ ] Place skill in the correct directory, chosen by what it teaches:
  - **USING a tool or library** (install, configure, operate): make the tool's own repo a
    single-plugin marketplace (`.claude-plugin/plugin.json` plus a `marketplace.json` listing one
    plugin with `"source": "."`, skill at `skills/skill-name/SKILL.md`), and mirror it into your
    central marketplace if you keep one, keeping both copies in sync. Never
    `<repo>/.claude/skills/`: that loads only while editing that one repo, so the skill silently
    never loads where the tool is actually used.
  - **DEVELOPING one repo** (shared with team): `<project-root>/.claude/skills/skill-name/SKILL.md`
  - **A generic procedure across projects** (your own): `~/.claude/skills/skill-name/SKILL.md`,
    with no project paths in it and any hook it needs registered in `~/.claude/settings.json`; put
    project-specific bindings in a small extension skill under that project's `.claude/skills/`
    that runs the universal procedure with those bindings.
- [ ] Verify frontmatter parses with a real YAML loader after every edit to it, never by eye:
      `uv run --no-project --with pyyaml python -c 'import sys, yaml; t = open(sys.argv[1], encoding="utf-8").read().split("\n"); print(sorted(yaml.safe_load("\n".join(t[1:t.index("---", 1)]))))' SKILL.md`
      prints the field names you set (`['description', 'name']` for most skills). A `: ` inside
      the plain-scalar description (`drive C: will not extend`) makes the block invalid YAML
      while regex readers still recover the value and report nothing; reword it with ` - `
      (`drive C will not extend`)
- [ ] Check token budget: `wc -w SKILL.md` - target under 500 words for process/technique SKILL.md bodies; reference/hub skills may exceed but should keep the body lean and push detail to reference files
- [ ] **If the skill ships Python scripts: `tests/` exists, covers every main function, and PASSES** (`uv run --with pytest pytest tests/`). Do not ship with missing or failing tests.
- [ ] **Security review before any PR/push:** review the full diff for secrets, credentials, private hostnames/IPs, internal paths, PII, and unsafe code (`shell=True` on untrusted input, `eval`/`exec`, command injection, path traversal, unpinned `curl | sh`). Run the `security-review` skill/command on the change. Fix findings before opening the PR.
- [ ] Commit skill to git: `git add skills/skill-name/ && git commit -m "Add skill-name skill"`
- [ ] Push to remote (if configured): `git push`
- [ ] **Verify discoverability:** Start a fresh Claude session, describe a problem the skill should match, and confirm Claude selects and loads the skill
- [ ] Consider contributing back via PR (if broadly useful)
- [ ] Close the session receipt: `skill_receipt.py end meta-skill-writer` (see "Last step" under
      Planning Before You Start)

## Discovery Workflow

How future Claude finds your skill:

1. **Encounters problem** ("tests are flaky")
2. **Searches skills** (description keywords match query)
3. **Finds SKILL** (description matches)
4. **Scans overview** (is this relevant?)
5. **Reads patterns** (quick reference table)
6. **Loads example** (only when implementing)

**Optimize for this flow** - put searchable terms early and often.

## The Bottom Line

**Creating skills IS TDD for process documentation.**

Same Iron Law: No skill without failing test first.
Same cycle: RED (baseline) -> GREEN (write skill) -> REFACTOR (close loopholes).
Same benefits: Better quality, fewer surprises, bulletproof results.

If you follow TDD for code, follow it for skills. It's the same discipline applied to documentation.
