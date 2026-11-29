# Review checklist: meta-skill-writer, router plus companion skills split (2026-11-29)

Change covered: the size rule under "Token Efficiency" now names two splits: a router skill plus
companion skills when a skill's bulk divides by language or domain, reference pages otherwise.
A new "Skill family: a router plus companion skills" section under File Organization gives the
shape (router keeps the name, shared method, Route by language section, description naming the
companions; each companion holds one language's part, its "Loads alongside" phrase is a cue and
its body tells the reader to invoke the router; each family member is held to the size limit and
the first-5,000-token rule on its own), the ledger and text-test steps, the catalogue entry, the
routing probe, and the four router families already in the marketplace.

Decisions: d-20261129-d188aba2

## Evidence

- [x] Step 0b ran: `show meta-skill-writer --kind rejected,removed --full` (3 entries:
      history-file, probe-handback-from-subagent, gate-refuses-uncited-decline; none touches
      splitting) and `show meta-skill-writer`. The live split rules (lossless recipe, references
      split, size rule) stay true; the new section adds a second split shape beside them.
- [x] Facts checked against the repo before writing: the four routers each have a
      `## Route by language` section and a description ending "Routes Python to ... and Rust to
      ..." (grep); the input-sanitization split recorded moved rules as `removed` in the router's
      ledger and `rule` in the companion's (git show cdda58d3); the family text tests
      (`test_*_skill_family_text.py`) check front matter, resolving references, and the routing
      links both ways. The performance-review companions name the router in the body, not the
      description, so "ends Loads alongside" is the prescribed form, not a census.
- [x] RED on the pre-edit text (`git show HEAD:`; excerpts Token Efficiency and File Organization,
      plus all of process-plan-writing-plans), opus and haiku, four questions. Q1 (12,800-token
      skill, 5,500 Python + 4,300 Rust): both split into `python.md` / `rust.md` reference pages,
      opus: "Don't split it into separate skills, because the texts never describe that". Both
      listed separate skills vs pages as a gap.
- [x] GREEN on the edited text, same questions, both tiers: Q1 router plus
      `coding-python-performance-review` / `coding-rust-performance-review`, quoting "Split by
      language or domain into a router plus companion skills, not reference pages."; Q2 (one
      tool's flag table) reference pages, quoting "Reference pages stay the split for bulk that
      does not divide this way"; Q4 the Python companion plus the router the reader invokes.
- [x] Fix rounds from GREEN gaps, each re-probed on both tiers: "Loads alongside" read as
      automatic (now "a cue, not a mechanism"; diagram comments now "points to the router");
      the precedent list sat after the reference-page sentence (now its own paragraph); per-skill
      size limit and first-5,000 rule across a family (now a bullet); "pays for the shared method"
      implied auto-loading (now "with the router it tells the reader to invoke"). Delta probe
      (Q4 loading, Q5 where a companion's must-hold rule sits) answered with direct quotes on both
      tiers; the last re-run covered the diagram fix.
- [x] Gaps declined:
      - Q1 premise conflicts with the precedent list (`coding-performance-review` already a
        family): an artifact of the probe scenario, not of the text.
      - A family with one Rust part only, or bulk partly per-language and partly a flag table:
        left to the author's judgement; the rule gives the test ("a typical task needs only one
        part").
      - How to estimate tokens of text not written yet, a tolerance band on "about 10,000", how
        to locate token 5,000, the shared 25,000 re-attach budget, what counts as must-hold:
        pre-existing in the size rule, not introduced by this change.
      - Ledger format, `skill_decisions.py`, the loss check, the routing probe: covered elsewhere
        in the skill (Step 0b, the recipe directly below the new section); the probe saw excerpts.
      - Whether a reference page has its own size limit: out of scope.
- [x] Fix-round check (width and fence over added lines): nothing reported after the last round;
      the paragraph after each insertion ("Put the must-hold rules..." and the recipe) still reads
      right, and "the recipe below" in the new section points at it.
- [x] Size: `claude --plugin-dir ./plugins/bitranox plugin details bitranox` reads
      meta-skill-writer ~33k on-invoke (31.9k before). It was already far over 10,000; OPEN-WORK
      [60] tracks its next split.
- [x] `skill_decisions.py check meta-skill-writer`: run before commit (see the commit gate).
