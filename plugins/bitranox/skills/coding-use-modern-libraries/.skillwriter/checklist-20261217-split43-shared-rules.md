# Review: coding-use-modern-libraries (plan 43, two shared rules move in)

Change: the router gains the vetting rule and the rule on library APIs named in a brief, both from
coding-python-use-modern-libraries, and their triggers in its description.

- Decisions: d-20261217-dc054b5b, d-20261217-eed7a4b2
- [x] Step 0b: ledger read; the one rejected entry (a TypeScript companion) is not touched.
- [x] RED test: 6 failed, 61 passed over the library and resilience family tests; 67 pass with the
      new text.
- [x] RED probe (this skill alone; a look-alike npm package as the smallest pick, a tokio name
      written from memory in a brief; opus and haiku): both reject the package through "widely used"
      alone, give quote NONE for the name check and for the brief, and report that the size rule
      favours the look-alike with no order stated.
- [x] GREEN probe (same questions, opus and haiku): both quote "Vet a library before you add it",
      "This comes before size" and "Check every library API a brief names against the installed
      package".
- [x] Routing probe (opus and haiku): a Python brief naming httpx2 calls loads this skill and then
      the Python one; an unknown npm package loads this skill alone; `lazy_static` loads this skill and
      the Rust one. Picking a YAML library: opus loads this skill and the Python one, haiku the Python
      one and files-edit-yml, without this skill.
- [x] On-invoke size: 860 tokens before, about 1.2k after. Body 3,177 characters, description 559.
- [x] ASCII only; no private names.

## Moved and reworded rules

| Rule                                                  | Old place                                       | New place                   |
|-------------------------------------------------------|-------------------------------------------------|-----------------------------|
| vet a library: trustworthy, common, modern            | Python skill, "Adding an entry", first sentence | here, "Rules", first bullet |
| a brief that names a library API passes it on as fact | Python skill, "Notes", last bullet              | here, "Rules", last bullet  |
| trigger "writing a subagent brief or design that ..." | Python skill, description                       | here, description           |

New in the vetting rule, from the RED gaps: how to spot a look-alike name, and that vetting comes
before size. New in the brief rule: "at the version the project uses", and "the companion's table"
for "this table".

Gaps the probes reported, each declined: no download threshold for "widely adopted" (it differs by
ecosystem), no command per ecosystem (the role paragraph maps them), licences and install scripts
(a wider topic than the two moved rules).
