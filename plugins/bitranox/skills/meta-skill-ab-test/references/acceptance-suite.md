# Writing a hidden acceptance suite

Supporting page of `meta-skill-ab-test` (SKILL.md says what the suite count may and may not
decide: completeness only, never the verdict). Read it before writing the suite that `seal`
freezes, especially when no reference implementation exists to run it against.

## Without a reference implementation

A suite that has never run against a correct implementation can fail every arm for its own
mistake, and nothing shows that before the paid run. So:

- **Test at the public boundary only.** Drive the CLI or the documented entry point as a
  subprocess; import no internal module and name no internal function or class. A suite keyed
  to internal names fails an arm on naming, not on behaviour.
- **Assert only what the spec pins verbatim.** An output the spec leaves open (a count, an
  order, a message wording, a column set it does not list) is either not asserted or asserted
  loosely (a regex, a superset).
- **Validate it at the base commit before `seal`.** It must collect cleanly there and fail on
  the MISSING feature, never on a fixture, an import or a typo; read the failure lines, not only
  the count.
- **Adjudicate each arm's failures before counting them.** A failure the suite caused (a wrong
  assertion, an environment difference) is the suite's defect and is reported as such, for
  every arm alike.

## Loosen what a correct arm could fail

Loosen such an assertion when writing the suite, without waiting for a reviewer to rule on it:

- **Sets the tool may grow:** assert a superset, not equality. Measured: SQLite's
  `PRAGMA optimize` / `ANALYZE` add a `sqlite_stat1` table, which failed every exact table-set
  test of a correct arm.
- **Counts the spec leaves undefined:** match them with a pattern, not a literal.
- **Rows that depend on the mount:** tolerate them (measured: access-time-only changes depended
  on `strictatime` against `relatime`, and changed one arm's score).

## Bound the suite's run time

- **Bound each subprocess call well under the floor's `timeout_s`.** A hanging CLI otherwise
  uses up the whole step, and pytest prints no partial count (measured: 180 s per call times 229
  calls against an 1800 s step). A short per-call timeout fails that one test and the rest
  still count.
- **Cache a probe that timed out** (whether the CLI starts at all, a capability check), so one
  hang is paid once, not once per test.
- **Run every arm's floor in the same place.** The floor runs where `run` runs; do not re-run
  one arm's suite on another host or filesystem and compare its count with the others'.
