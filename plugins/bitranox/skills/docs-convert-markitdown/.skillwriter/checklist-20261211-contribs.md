# Checklist: docs-convert-markitdown - contribution batch 2026-12-11

- [x] Change: Section "A fetched page came back as a binary file"; description gains the web-fetch
      trigger (388 characters).
- [x] Entries: E215
- [x] Decisions: none - additions only; show listed no rule they touch
- [x] Verified:
  - markitdown (uvx, markitdown[docx]) converts a generated .docx with and without an extension; the
    unzip word/document.xml fallback prints the text: run locally.
  - The harness saving binary fetches under tool-results/: as documented in the web-fetch agent
    description of this harness.
- [x] GREEN probe (haiku, text-only): Applied: converted the saved file instead of refetching.
      Quote: "Convert that saved file instead of fetching again or giving up".
- [x] RED: not run; the batch brief requires one GREEN text-only probe per skill.
- [x] `skill_decisions.py check docs-convert-markitdown`: 0 findings.
- [x] ASCII only, added lines at most 100 columns (generated docs lines excepted).
