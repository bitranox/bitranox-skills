# Checklist: files-edit-yml - contribution batch 2026-12-11

- [x] Change: Library bullet: PyYAML loads the key `on` as True; description gains reading a YAML
      file from Python code and GitHub Actions workflows (397 characters).
- [x] Entries: E048
- [x] Decisions: none - additions only; show listed no rule they touch
- [x] Verified:
  - PyYAML 6.0.4 safe_load gives [True, 'jobs']; ruamel.yaml 0.19.1 (safe and round-trip) gives
    ['on', 'jobs']: run locally.
- [x] GREEN probe (haiku, text-only): Applied: switched to ruamel.yaml or doc.get(True, ...). Quote:
      "a check written as `doc.get(...)` sees no triggers at all, silently".
- [x] RED: not run; the batch brief requires one GREEN text-only probe per skill.
- [x] `skill_decisions.py check files-edit-yml`: 0 findings.
- [x] ASCII only, added lines at most 100 columns (generated docs lines excepted).
