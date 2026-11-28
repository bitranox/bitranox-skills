# The mechanical check after every fix round

Reference page of `bitranox:meta-skill-writer`, read from its SKILL.md ("REFACTOR").
SKILL.md holds the procedure; this page holds the detail it points at.

- **Mechanical: line width and fence closure over the ADDED lines.** The script below reads
  `git diff -U0` for the file, maps each hunk to the new file's line numbers, and reports an added
  prose line over 100 columns (fenced code and `|` table rows skipped), an added line outside a
  fence with an odd backtick count (a code span split across lines), and any closing fence with
  text after it. A closer that carries text does not close the fence, so everything after it
  renders as code until the next bare fence. Fix an overflow by reflowing the WHOLE paragraph,
  never one wide line at a time: each single fix pushes the overflow onto the next line.
  `mdwrap.py` (home: `skills/compuse-toolbox/scripts/`) reflows one paragraph by anchor, but it
  wraps inside a code span, so rejoin any span this check reports. A hand-rolled reflow asserts
  the word sequence is unchanged and protects spans (a sentinel for their spaces).

  ```bash
  git diff -U0 -- SKILL.md | python3 -c '
  import re, sys
  added = set()
  for h in re.finditer(r"^@@ -\S+ \+(\d+)(?:,(\d+))? @@", sys.stdin.read(), re.M):
      added.update(range(int(h[1]), int(h[1]) + int(h[2] or 1)))
  fence = None
  for no, line in enumerate(open(sys.argv[1], encoding="utf-8").read().splitlines(), 1):
      m = re.match(r" {0,3}(`{3,}|~{3,})(.*)", line)
      if fence:
          if m and m[1][0] == fence[0] and len(m[1]) >= len(fence):
              if m[2].strip():
                  print(f"{no}: text after a closing fence, so the fence stays open")
              else:
                  fence = None
          continue
      if m:
          fence = m[1]
          continue
      if no in added and line.count("`") % 2:
          print(f"{no}: odd backtick count, so a code span is split across lines")
      if no in added and not line.lstrip().startswith("|") and len(line) > 100:
          print(f"{no}: {len(line)} columns")
  ' SKILL.md
  ```
