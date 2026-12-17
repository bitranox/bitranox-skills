# Review: coding-input-sanitization (plan 43, coding-bash-input-sanitization)

Change: the description, the route table and the sentence on sink headings name
`coding-bash-input-sanitization`; Bash was routed to `coding-bash-reference`, which has no sink rules.

- Decisions: d-20261217-9666ebbf
- [x] Step 0b: `show` lists no rejected or removed entry that covers this text.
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
- [x] On-invoke size: about 6k tokens before, 6k after.
- [x] ASCII only; no private names (`grep -nP '[^\x00-\x7F]' SKILL.md` printed nothing).

Gaps the probes reported, each declined:

- A numeric position such as `LIMIT` has no example. Both models passed the checked number as a
  psql variable; neither ran it.
- `(( ))` on malformed input returns false, so a guard of the form "if too big, exit" lets it
  through. The text check comes before the arithmetic, so the case does not arise.
- A valid octal such as `0144` is read differently by Bash and by a database. `10#` covers it.
- A length cap and character set for a free-text name, CGI headers and status codes, and who may
  read a record are not covered. The first is the router's rule; the rest is not sanitization.
