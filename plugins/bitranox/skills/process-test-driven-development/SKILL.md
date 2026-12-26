---
name: process-test-driven-development
description: Use when implementing any feature or bugfix, before writing implementation code
---

# Test-Driven Development (TDD)

> Adapted from the superpowers plugin (MIT).

## Overview

Write the test first. Watch it fail. Write minimal code to pass.

**Core principle:** If you didn't watch the test fail, you don't know if it tests the right thing.

> For test DESIGN and quality - real-vs-mock, dependency injection over monkeypatching, the adversarial
> input battery, determinism/order-independence, and pruning low-value tests - see
> `bitranox:process-test-design`. This skill owns the red-green discipline; that one owns what to write.

**Violating the letter of the rules is violating the spirit of the rules.**

## When to Use

**Always:**
- New features
- Bug fixes
- Refactoring
- Behavior changes

**Exceptions (ask your human partner):**
- Throwaway prototypes
- Generated code
- Configuration files

Thinking "skip TDD just this once"? Stop. That's rationalization.

## The Iron Law

```
NO PRODUCTION CODE WITHOUT A FAILING TEST FIRST
```

Write code before the test? Delete it. Start over.

**No exceptions:**
- Don't keep it as "reference"
- Don't "adapt" it while writing tests
- Don't look at it
- Delete means delete

Implement fresh from tests. Period.

## Red-Green-Refactor

```dot
digraph tdd_cycle {
    rankdir=LR;
    red [label="RED\nWrite failing test", shape=box, style=filled, fillcolor="#ffcccc"];
    verify_red [label="Verify fails\ncorrectly", shape=diamond];
    green [label="GREEN\nMinimal code", shape=box, style=filled, fillcolor="#ccffcc"];
    verify_green [label="Verify passes\nAll green", shape=diamond];
    refactor [label="REFACTOR\nClean up", shape=box, style=filled, fillcolor="#ccccff"];
    next [label="Next", shape=ellipse];

    red -> verify_red;
    verify_red -> green [label="yes"];
    verify_red -> red [label="wrong\nfailure"];
    green -> verify_green;
    verify_green -> refactor [label="yes"];
    verify_green -> green [label="no"];
    refactor -> verify_green [label="stay\ngreen"];
    verify_green -> next;
    next -> red;
}
```

### RED - Write Failing Test

Write one minimal test showing what should happen.

<Good>
```typescript
test('retries failed operations 3 times', async () => {
  let attempts = 0;
  const operation = () => {
    attempts++;
    if (attempts < 3) throw new Error('fail');
    return 'success';
  };

  const result = await retryOperation(operation);

  expect(result).toBe('success');
  expect(attempts).toBe(3);
});
```
Clear name, tests real behavior, one thing
</Good>

<Bad>
```typescript
test('retry works', async () => {
  const mock = jest.fn()
    .mockRejectedValueOnce(new Error())
    .mockRejectedValueOnce(new Error())
    .mockResolvedValueOnce('success');
  await retryOperation(mock);
  expect(mock).toHaveBeenCalledTimes(3);
});
```
Vague name, tests mock not code
</Bad>

**Requirements:**
- One behavior
- Clear name
- Real code (no mocks unless unavoidable)

### Verify RED - Watch It Fail

**MANDATORY. Never skip.**

```bash
npm test path/to/test.test.ts
```

Confirm:
- Test fails (not errors)
- Failure message is expected
- Fails because feature missing (not typos)

**Test passes?** You're testing existing behavior. Fix test.

**Test errors?** Fix error, re-run until it fails correctly.

**A RED that drives a state-changing `main()` passes its `--dry-run` from the start.** The RED arm
has lost the guard by design, so without the flag it takes the real path: a RED of a deploy deploys.

**Failed, but for which reason?** A RED counts only when it fails ON the assertion you owe, and
the word FAILED is all a checkbox reads. Two doors give a red that proves nothing. (1) The test
could not run, which a runner can still report as a failure: an async test the runner does not
support, a fixture error, an ImportError at collection, or a skip that fires where the check
counts anything but PASSED as red. The ImportError is no RED even when it names exactly the
symbol the test is about: a new test importing a function or class that does not exist yet errors
at COLLECTION, taking every test in its file with it, before any assertion runs. Add a no-op stub
of the symbol first (a function returning `None`, an empty class) so each test fails on its
behaviour, and carry that same stub into every other RED arm you run. (2) It failed legitimately on
an EARLIER assertion (a boot or setup precondition, an absent leaf the owed check reads), so the
owed assertion never executed. Read WHY each new test failed, compare it with the assertion you
owe, and require the arm to fail BY NAME on that assertion. When an earlier check shadows it,
narrow the mutation so that check still passes (keep the leaf, break the count) instead of
reverting more.

**A failure that exists only on another OS is not RED on yours.** A test for a defect that only
one platform shows (CRLF line endings on Windows, a path separator, a case-insensitive filesystem)
passes against the unfixed code on the dev box, and a GREEN there proves nothing either. Run its
RED arm on that platform: the old code plus the new test (plus the stub above, when the symbol is
new), and require it to fail on the owed assertion there before calling the test proven.

**A RED against the old source can load the fixed one.** An arm that runs the new test on a
checkout of the unfixed code can still import the fixed tree: through the environment's editable
install, or through pytest's `pythonpath` setting, which goes ahead of `PYTHONPATH`. The test then
passes on code you believe is unfixed. Pass `-o "pythonpath=<old>/src"` (plus the other entries
the setting lists) AND set `PYTHONPATH=<old>/src`, because a child the test starts with
`sys.executable` never sees the pytest setting. Print `<pkg>.__file__` inside the pytest run, and
inside such a child, before you believe either colour; a separate `python -c` check resolves the
import differently.

**A double off the path.** The same symptom appears after a fix moves the call a test injects a
fault into (a subclass overriding a per-item `take()` while the fix replaced the loop with one
batch `take_many()`): the override stops firing, so the test fails on an EARLIER assertion than
the one it was written for, or passes, while its real subject goes untested and still counts as
coverage, which is worse than a missing test. Re-run that test after the move and read WHICH
assertion fails. Re-seam the double to the window that still exists (an advisory read before the
batch call, say), keep every assertion unchanged, and prove it RED against the pre-fix code,
naming the real defect, and GREEN against the fix. Related: an assertion about the ENVIRONMENT in
a test file that runs in more than one tree (a repo and a seeded copy of it) must hold in every
tree, or whoever meets it in the other tree deletes it.

**Editing an assertion after its RED spends the RED.** The RED is evidence about the assertion
exactly as it stood when it failed. The risky edit is the TIDY one, made because the failure output
was noisy and the edit is obviously right on its own terms: slicing a list whose LENGTH mismatched
(one read delivered seven items, the test expected three), loosening a type. It can remove the only
thing that was failing, and nothing in the loop asks for the RED again. After any edit to an
assertion that already failed, re-run the test against the unfixed code and read the failure
again. When a test is meant to cover a specific fix, the check is the mutation: remove the fix and
require that test to fail, once more at the very end, after every edit the test received on the
way to green.

**New behaviour is a refusal?** Assert the specific message or field, not only the exit code. An
argument parser refusing a not-yet-existing flag (argparse exits 2) makes an exit-code-only test
pass before the feature exists, green for the wrong reason. Run it against the pre-feature code
and require RED.

**Defect is in a cleanup path (reset, close, teardown, eviction)?** Ask what the probe does AFTER
the cleanup runs. If the cleanup makes the probe succeed (it removed the state the probe would
have failed on), the arm measures the cleanup, not the defect, and passes against the unfixed
code. Use a probe whose outcome the cleanup cannot change - an unsupported command, a malformed
request - and confirm it reds on the unfixed source.

### GREEN - Minimal Code

Write simplest code to pass the test.

<Good>
```typescript
async function retryOperation<T>(fn: () => Promise<T>): Promise<T> {
  for (let i = 0; i < 3; i++) {
    try {
      return await fn();
    } catch (e) {
      if (i === 2) throw e;
    }
  }
  throw new Error('unreachable');
}
```
Just enough to pass
</Good>

<Bad>
```typescript
async function retryOperation<T>(
  fn: () => Promise<T>,
  options?: {
    maxRetries?: number;
    backoff?: 'linear' | 'exponential';
    onRetry?: (attempt: number) => void;
  }
): Promise<T> {
  // YAGNI
}
```
Over-engineered
</Bad>

Don't add features, refactor other code, or "improve" beyond the test.

### Verify GREEN - Watch It Pass

**MANDATORY.**

```bash
npm test path/to/test.test.ts
```

Confirm:
- Test passes
- Other tests still pass
- Output pristine (no errors, warnings)

**Test fails?** Fix code, not test - unless it now fails on an EARLIER assertion than the one it
owes because your fix moved the call its double injects into; then re-seam the double (see "A
double off the path" under Verify RED), keeping every assertion unchanged.

**Other tests fail?** Fix now.

**An existing test asserts the very behaviour a user reported as a defect?** REPLACE it; do not
bend the fix to keep it green or keep both tests. It passed only because its fixture never reached
the user's case. Say why the old fixture missed it, give the replacement a fixture that does reach
it, and name the changed assertion in the commit message, so a reviewer sees an assertion changing
meaning rather than a test deleted to get green. If the old behaviour was deliberate somewhere,
that is a design question for your human partner, not a reason to keep the test.

### Scenario-Based RED: Can It Even Fail? (redcheck)

A RED is not always code. When it is a PROMPT handed to an agent - proving the agent takes the
wrong action without a fix, rather than proving a function returns the wrong value - "watch it
fail" gets two extra failure modes that a compiler or a test runner never has:

1. **Inherited coverage.** The agent under test is handed everything it starts with (an ancestor
   config cascade, shipped reference material) before it ever sees your scenario. If the lesson
   the RED is meant to test is already written down there, the agent answers from that - not from
   your scenario - and the RED passes whatever the scenario says.
2. **Telegraphing.** The scenario names the trap, pre-diagnoses the cause, or frames the decision
   as suspicious, so the prompt hands over its own answer.

Both leaks make a RED that CANNOT fail look exactly like a good result: it fails, for the wrong
reason, and nothing about the transcript says so.

`scripts/redcheck.py` checks a scenario for both leaks before an agent dispatch is spent on it:

```
uv run scripts/redcheck.py --scenario scenario.txt --corpus-cascade . --json
uv run scripts/redcheck.py --scenario scenario.txt --answer conclusion.txt --corpus docs/ --json
```

**"Is my RED contaminated by what the agent already knows?" is what `--corpus-cascade DIR`
answers.** Leak 1 is about the agent's own always-loaded context, so pointing the check at some
docs directory tests the wrong thing. Give it the directory the agent would be dispatched in and
it assembles that context itself: every `CLAUDE.md` and `CLAUDE.local.md` from there up to the
filesystem root, plus every memory fact body under a `.claude-memory/facts/` on that chain. It
walks the filesystem to find them, because project `CLAUDE.md` files and memory stores are
routinely gitignored and any gitignore-aware search drops them silently, leaving a small corpus
in which everything looks clean.

Installed plugin skills are deliberately not assembled - where they live depends on the reader's
plugin cache and installed versions, and a built-in guess would report a falsely clean corpus on
someone else's machine. Pass `--corpus ~/.claude/skills` or wherever yours actually are.

**The two answers are not worth the same, and the tool says which one it gave you.** A hit is a
term overlap, not a reading, even though the report labels it STRONG and names the file. Before
treating it as strong evidence or dropping the baseline over it, read the hit's shared-terms list
(printed under the file name, `shared` in `--json`). If the terms are ordinary words ("going",
"walk", "replacement") rather than the subject's own vocabulary, it is a false positive. Otherwise
open the named document and grep it for the lesson's real keywords. A document on the chain that
is about something else is no evidence the lesson is reachable: the text that really teaches it
may sit on a sibling branch the dispatched agent never inherits. When the hit does not hold up,
run the behavioural RED and read whether it actually fails. A clean result is WEAK: the check
compares distinctive terms, so it cannot see a paraphrase, and "no hit" means NOT CAUGHT rather
than absent. Do not read a clean run as a sealed fixture.

A long document that names nearly every topic of its store (a `CLAUDE.local.md` memory index)
holds almost any rare term by chance, so the check weights each shared term by how unlikely a
document of that size is to hold it, and a hit must clear the count AND that weighted bar
(`evidence` and `evidence_needed` per hit in `--json`, and on the hit line in text mode). An
index is scored as ONE document, so it no longer matches every scenario, and it also no longer
reports the one pointer line that does state your lesson. The fact body that line points at is
in the cascade too, but it is caught only when it shares enough of your scenario's rare terms.
So after every clean run, grep each `CLAUDE.local.md` on the chain for the lesson's own
keywords before dispatching, and read the body of any pointer line that matches.

| Exit | Meaning                                                                                                           |
|------|-------------------------------------------------------------------------------------------------------------------|
| 0    | clean - neither leak found. Rules out these two reasons; does not prove the RED CAN fail                          |
| 1    | a leak was found - the report names the document whose terms overlap it, or the phrase that telegraphs it         |
| 2    | usage or IO error, or unchecked (see below); `--json` `data.unchecked` tells them apart and `ok` is false on both |

Unchecked is its own outcome for a reason (exit 2, with `data.unchecked` true): an empty corpus
makes every scenario look clean, so a mistyped start directory would otherwise read as a pass -
and a gate reads the exit code, not the stderr warning. Naming either flag is the caller promising
a corpus, so both arm it: a mistyped or empty `--corpus-cascade` start directory, a `--corpus` dir
that is missing or holds nothing, or an `--answer` that yields no distinctive terms (an empty
file), so the corresponding check never ran. Passing neither is not a promise and stays exit 0.
The run always prints how many documents it read, and a file reached by more than one flag
(`--corpus` naming a directory the cascade also walks) is read once, so it cannot dilute the
rarity weighting.

If a hit comes back, rewrite the scenario (a different domain, de-telegraphed prose) and re-check
before dispatching the real baseline run. If your corpus reuses one vocabulary throughout and
nothing ever hits, raise `--rarity-max-fraction`; if boilerplate hits, lower it.

### REFACTOR - Clean Up

After green only:
- Remove duplication
- Improve names
- Extract helpers

Keep tests green. Don't add behavior.

### Repeat

Next failing test for next feature.

## Good Tests

| Quality          | Good                                | Bad                                                 |
|------------------|-------------------------------------|-----------------------------------------------------|
| **Minimal**      | One thing. "and" in name? Split it. | `test('validates email and domain and whitespace')` |
| **Clear**        | Name describes behavior             | `test('test1')`                                     |
| **Shows intent** | Demonstrates desired API            | Obscures what code should do                        |

## Why Order Matters

**"I'll write tests after to verify it works"**

Tests written after code pass immediately. Passing immediately proves nothing:
- Might test wrong thing
- Might test implementation, not behavior
- Might miss edge cases you forgot
- You never saw it catch the bug

Test-first forces you to see the test fail, proving it actually tests something.

**"I already manually tested all the edge cases"**

Manual testing is ad-hoc. You think you tested everything but:
- No record of what you tested
- Can't re-run when code changes
- Easy to forget cases under pressure
- "It worked when I tried it" ≠ comprehensive

Automated tests are systematic. They run the same way every time.

**"Deleting X hours of work is wasteful"**

Sunk cost fallacy. The time is already gone. Your choice now:
- Delete and rewrite with TDD (X more hours, high confidence)
- Keep it and add tests after (30 min, low confidence, likely bugs)

The "waste" is keeping code you can't trust. Working code without real tests is technical debt.

**"TDD is dogmatic, being pragmatic means adapting"**

TDD IS pragmatic:
- Finds bugs before commit (faster than debugging after)
- Prevents regressions (tests catch breaks immediately)
- Documents behavior (tests show how to use code)
- Enables refactoring (change freely, tests catch breaks)

"Pragmatic" shortcuts = debugging in production = slower.

**"Tests after achieve the same goals - it's spirit not ritual"**

No. Tests-after answer "What does this do?" Tests-first answer "What should this do?"

Tests-after are biased by your implementation. You test what you built, not what's required. You verify remembered edge cases, not discovered ones.

Tests-first force edge case discovery before implementing. Tests-after verify you remembered everything (you didn't).

30 minutes of tests after ≠ TDD. You get coverage, lose proof tests work.

## Common Rationalizations

| Excuse                                 | Reality                                                                 |
|----------------------------------------|-------------------------------------------------------------------------|
| "Too simple to test"                   | Simple code breaks. Test takes 30 seconds.                              |
| "I'll test after"                      | Tests passing immediately prove nothing.                                |
| "Tests after achieve same goals"       | Tests-after = "what does this do?" Tests-first = "what should this do?" |
| "Already manually tested"              | Ad-hoc ≠ systematic. No record, can't re-run.                           |
| "Deleting X hours is wasteful"         | Sunk cost fallacy. Keeping unverified code is technical debt.           |
| "Keep as reference, write tests first" | You'll adapt it. That's testing after. Delete means delete.             |
| "Need to explore first"                | Fine. Throw away exploration, start with TDD.                           |
| "Test hard = design unclear"           | Listen to test. Hard to test = hard to use.                             |
| "TDD will slow me down"                | TDD faster than debugging. Pragmatic = test-first.                      |
| "Manual test faster"                   | Manual doesn't prove edge cases. You'll re-test every change.           |
| "Existing code has no tests"           | You're improving it. Add tests for existing code.                       |

## Red Flags - STOP and Start Over

- Code before test
- Test after implementation
- Test passes immediately
- Can't explain why test failed
- Tests added "later"
- Rationalizing "just this once"
- "I already manually tested it"
- "Tests after achieve the same purpose"
- "It's about spirit not ritual"
- "Keep as reference" or "adapt existing code"
- "Already spent X hours, deleting is wasteful"
- "TDD is dogmatic, I'm being pragmatic"
- "This is different because..."

**All of these mean: Delete code. Start over with TDD.**

## Example: Bug Fix

**Bug:** Empty email accepted

**RED**
```typescript
test('rejects empty email', async () => {
  const result = await submitForm({ email: '' });
  expect(result.error).toBe('Email required');
});
```

**Verify RED**
```bash
$ npm test
FAIL: expected 'Email required', got undefined
```

**GREEN**
```typescript
function submitForm(data: FormData) {
  if (!data.email?.trim()) {
    return { error: 'Email required' };
  }
  // ...
}
```

**Verify GREEN**
```bash
$ npm test
PASS
```

**REFACTOR**
Extract validation for multiple fields if needed.

## Verification Checklist

Before marking work complete:

- [ ] Every new function/method has a test
- [ ] Watched each test fail before implementing
- [ ] Each test failed for expected reason (feature missing, not typo)
- [ ] Wrote minimal code to pass each test
- [ ] All tests pass
- [ ] Output pristine (no errors, warnings)
- [ ] Tests use real code (mocks only if unavoidable)
- [ ] Edge cases and errors covered

Can't check all boxes? You skipped TDD. Start over.

## When Stuck

| Problem                | Solution                                                             |
|------------------------|----------------------------------------------------------------------|
| Don't know how to test | Write wished-for API. Write assertion first. Ask your human partner. |
| Test too complicated   | Design too complicated. Simplify interface.                          |
| Must mock everything   | Code too coupled. Use dependency injection.                          |
| Test setup huge        | Extract helpers. Still complex? Simplify design.                     |

## Debugging Integration

Bug found? Write failing test reproducing it. Follow TDD cycle. Test proves fix and prevents regression.

Never fix bugs without a test.

## Testing Anti-Patterns

When adding mocks or test utilities, read testing-anti-patterns.md (Read tool) to avoid common pitfalls:
- Testing mock behavior instead of real behavior
- Adding test-only methods to production classes
- Mocking without understanding dependencies

## Final Rule

```
Production code → test exists and failed first
Otherwise → not TDD
```

No exceptions without your human partner's permission.
