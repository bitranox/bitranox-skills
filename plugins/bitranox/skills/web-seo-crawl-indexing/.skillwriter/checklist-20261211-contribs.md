# Checklist: web-seo-crawl-indexing - contribution batch 2026-12-11

- [x] Change: Sitemaps bullet: gate a generated sitemap on RFC 3986 valid <loc> values, with a
      defusedxml checker, plus HEAD-request sampling for what the parse cannot see.
- [x] Entries: E080
- [x] Decisions: none - additions only; show listed no rule they touch
- [x] Verified:
  - The snippet extracted from SKILL.md run on a test sitemap: flags raw space, umlaut, bare %, #;
    passes %20 and a query; exit 1.
- [x] GREEN probe (haiku, text-only): Applied: parse gate plus HEAD sample before replacing the live
      sitemap. Quote: "Gate a generated sitemap on valid URLs before it replaces the live one."
- [x] RED: not run; the batch brief requires one GREEN text-only probe per skill.
- [x] `skill_decisions.py check web-seo-crawl-indexing`: 0 findings.
- [x] ASCII only, added lines at most 100 columns (generated docs lines excepted).
