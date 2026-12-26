# meta-skill-writer: test traps found in use

Added to `references/silent-test-defeaters.md`: the fake that returns "stopped" without setting the
stop event, a stand-in behind a detached worker, mutating the line that passes a parameter on, a
threshold test that stops just past the threshold, a pin that fires on a deliberate change, naming
the fixture file, a test over a data file that operation rewrites, reproducing a hang on an open
stdin, the peak-memory recipe, the planted `sitecustomize` that replaces the interpreter's own.
Corrected there: what `--cov=` may be given. Added to `SKILL.md`: strict fakes before a removal, a
stub of a peer process, the independent check of a hand-built format, the triggers of the new pages.

Executed before the text was written:
- `--cov=` with a directory and with the top-level package collects; with a file path, and with a
  hyphenated script's own name, it prints "never imported" and "No data was collected" with the
  test passing; with a dotted submodule under a parent that imports SQLAlchemy the test fails with
  `'InternalTraversal' object is not callable`, 2 of 2 runs, against 2 of 2 passes for each other
  form.
- `Mock(spec=...)`, `create_autospec(..., instance=True)` and a plain dataclass accept an unknown
  attribute; `spec_set`, `create_autospec(..., spec_set=True)` and `@dataclass(slots=True)` refuse
  it. `spec_set=<class>` also refuses an attribute that only `__init__` sets; an instance accepts
  it.
- A child reading stdin exits at once on `/dev/null` and under `subprocess.run(stdin=PIPE)`, and
  hangs on a pipe whose write end is held open.
- A detached `sleep` outlives a green pytest run; with the subreaper fixture none is left.
- The `rise` snippet on Python 3.10, 3.14 and 3.14t: equal rises for streaming work, a rise that
  grows with the count for work that holds its items. Under coverage the first call reads higher.
- A planted `sitecustomize` hides one that adds a site directory (`ModuleNotFoundError`); the hook
  in the `-c` program with `runpy` does not. The Homebrew sentence itself was not run on macOS.
- The `ndiff` assertion passes on an added line and fails on a reworded, a lost duplicate and a
  reordered line.
- A fake pause that sets no event leaves its caller waiting; one that sets it does not.
- `openssl asn1parse` exits 0 on a valid DER integer sequence and 1 on random bytes.

Quoted from recorded measurements, not run again: the 799 leftover processes and the 495,000-byte
peak of a 256 KiB read under coverage.

Gaps closed: a value other than the default for a passed-on parameter; the branch and missing-lines
flags beside `--cov=`; how to RED a memory test; strict fakes after a removal as well as before.

Gaps declined:
- How to choose the allowed bytes per item: it depends on the code under test.
- A dead attribute the real class still has: a strict fake cannot see it, and the bullet claims only
  unknown attributes.
- Where to observe the passed-on value: the "test through the outer entry point" names the level;
  the seam depends on the code.
- No reason for avoiding the dotted submodule, `rise()` undefined: excerpt artifacts, both are in
  the full text.

- [x] Step 0b: `skill_decisions.py show` run for the skill before the first edit; it lists no
      rejected or removed decision, and `check` reports 0 findings on the edited text.
- [x] RED: text check of the pre-edit text (`git show HEAD:<path>`): each added rule's key term has
      zero hits. No behavioural RED was run: the memory store on this machine already teaches these
      lessons, so an agent here cannot fail honestly.
- [x] GREEN: application questions on `opus` (effort medium) with the edited text pasted inline, the
      report ending in a `Skill gaps` section. The probe covered five of the new entries.
- [x] Every gap is closed or declined above.
- [x] After the fix round a second probe on the changed text answered every question from it.
- [x] Width, fence, backtick and ASCII checks over the added lines printed nothing.
- [x] No session narrative, private name or history line was added.

- [x] Decisions: none - additions and one corrected fact; no alternative was weighed and rejected
- [x] Weak tier: the same text on `haiku`, text only, 14 questions over the changed text of this
      group, 14 answered as the text says, each with a quote found in the text. Gaps it named are
      limits the text states or choices left to the reader; none asked for a change.
