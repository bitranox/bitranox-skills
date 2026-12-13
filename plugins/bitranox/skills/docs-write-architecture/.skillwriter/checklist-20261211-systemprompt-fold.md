# Review: new skill docs-write-architecture (systemprompt fold)

Change: new skill for lean architecture docs (four sections), why-not-what comments, README
quickstart and `.env.example`, and Quickstart notebooks; a template in
`references/architecture-doc-template.md`.

- Decisions: d-20261211-ed26d649, d-20261211-39226ec6, d-20261211-56af0bce, d-20261211-b81c2433, d-20261211-9dc24008, d-20261211-f798913d
- [x] Prior art: anthropics/skills `doc-coauthoring` (section-by-section drafting, "appendices
      to provide depth without bloating the main doc") and the awesome-claude-code-toolkit
      listing (`/adr`, adr-writer, codebase-documenter, readme-generator). None states the
      four-section limit or the notebook `_exit_code` rule; nothing adopted verbatim.
- [x] RED test: `test_docs_write_architecture_skill_text.py` fails before the skill exists (22
      failed).
- [x] RED probe: no text exists, both tiers answered NONE for the module reference and the
      notebook question.
- [x] GREEN probe (opus and haiku): both listed the four sections and quoted "holds exactly
      these"; both explained `!` never raising and quoted the `_exit_code` sentence.
- [x] Gap declined: "when does a doc sprawl" (judgement).
- [x] Pointer checked: `bitranox:devops-bmk` `references/gate-enforcement.md` holds the CI
      notebook command.
- [x] Derived artifacts regenerated in the same change: skill_triggers.json, docs/skills.md,
      skill counts in README.md and docs/installation.md (99 to 100).
- [x] On-invoke size ~1.8k.
