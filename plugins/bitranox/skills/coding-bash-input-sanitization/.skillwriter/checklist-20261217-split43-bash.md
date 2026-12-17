# Review: coding-bash-input-sanitization (plan 43, coding-bash-input-sanitization)

Change: new skill: the Bash mechanisms for the input-sanitization rules, one heading per sink of
the router.

- Decisions: d-20261217-e63d53cc, d-20261217-f3a1bbb3, d-20261217-b12f3307, d-20261217-6cf38624, d-20261217-ff592dc6, d-20261217-85cd037a, d-20261217-befdfb06
- [x] Step 0b: no ledger yet (new skill).
- [x] RED test: `test_input_sanitization_skill_family_text.py` fails on the base text (5 failed,
      11 passed); with the new text it and `test_bash_script_house_rules_text.py` pass (31 passed).
- [x] RED probe (base router text plus the description of `coding-bash-reference`; a Bash CGI helper
      that tests `(( count > 100 ))` on `$1` and puts `$2` into `psql -c`; opus and haiku): both
      named the arithmetic evaluation of `count` and the psql variables on stdin from their own
      knowledge, quote NONE for each mechanism, and both wrote the number check with `[0-9]`.
- [x] GREEN probe (new router and companion, opus and haiku): both named both findings from the
      text, quoted "Feed the query to `psql` on stdin and pass each value as a psql variable" and
      wrote the number check with `[[:digit:]]`. Haiku quoted "Check a number as text before any
      arithmetic context reads it."; opus quoted the next sentence of that rule ("with
      `x='a[$(cmd)]'`, both `(( x > 0 ))` and `[[ $x -eq 1 ]]` run `cmd`"), so for opus the
      plan's criterion, which asks for the first sentence, is met in substance and not to the
      letter.
- [x] Routing probe (a Bash script taking a name and a row count from a web form, querying with
      psql): opus and haiku both load `coding-input-sanitization` and
      `coding-bash-input-sanitization`, and `coding-bash-reference` for syntax.
- [x] Measured on bash 5.3.9 (glibc), jq 1.8.1, curl 8.18.0, and psql 18.6 against a PostgreSQL 18
      container: every behaviour the text states as measured.
- [x] The number, path and URL blocks were extracted from the SKILL.md and run under `C`,
      `C.UTF-8`, `en_US.UTF-8` and `de_AT.UTF-8`: the same verdicts in all four. shellcheck reports
      nothing on the four blocks. A control, the URL pattern without `LC_ALL=C`, accepts a non-ASCII
      host under the last two.
- [x] On-invoke size: none before, about 2.8k tokens after.
- [x] ASCII only; no private names (`grep -nP '[^\x00-\x7F]' SKILL.md` printed nothing).

Gaps the probes reported, each declined:

- A numeric position such as `LIMIT` has no example. Both models passed the checked number as a
  psql variable; neither ran it.
- `(( ))` on malformed input returns false, so a guard of the form "if too big, exit" lets it
  through. The text check comes before the arithmetic, so the case does not arise.
- A valid octal such as `0144` is read differently by Bash and by a database. `10#` covers it.
- A length cap and character set for a free-text name, CGI headers and status codes, and who may
  read a record are not covered. The first is the router's rule; the rest is not sanitization.
