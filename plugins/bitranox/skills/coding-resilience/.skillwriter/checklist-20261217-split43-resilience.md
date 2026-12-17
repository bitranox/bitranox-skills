# Review: coding-resilience (plan 43, resilience family)

Change: the Python calls and Python-only behaviour move to the new coding-python-resilience; the
router keeps the neutral rules, gains a route table and says what a language without a companion
does; the timeout cap is stated without Python names.

- Decisions: d-20261217-2c7df928, d-20261217-d17af0b5
- [x] Step 0b: three live rules, all on untrusted peers; none moves and none is reworded, so no
      `removed` entry is due. No rejected or removed entry.
- [x] RED test: `test_resilience_skill_family_text.py` on the base text: 24 failed, 14 passed. With
      the new text: 38 passed.
- [x] Loss check: 29 of 196 non-blank base lines are not in either new file; all 29 belong to the
      moves and rewordings in the table below.
- [x] RED probe (opus and haiku, base excerpt, a Go payment client): both answer that the text names
      nothing for Go; opus: "there are no Go picks and no sentence saying what to do in a language
      without picks".
- [x] GREEN probe (same question): both quote "**Any other language** (Go, TypeScript, Java, Bash,
      ...) has no companion: map each part by its role" or its table row, the four retry parts, and
      "look up that timeout's DEFAULT".
- [x] Routing probe (Go service with a flaky payment API): both load `coding-resilience` alone.
- [x] On-invoke size: about 5.7k tokens before, 4.5k after. Body 12,487 characters, description 624.
- [x] ASCII only; no private names.

Every moved or reworded rule:

| Old place (coding-resilience)                          | New place                                                                             |
|--------------------------------------------------------|---------------------------------------------------------------------------------------|
| Patterns, pointer to the Python library picks          | coding-python-resilience, opening paragraph                                           |
| Retry bullet, `tenacity` sentence                      | coding-python-resilience, "Retries, timeouts and headroom", first bullet              |
| Retry bullet, `httpx2` and `asyncio.wait_for` sentence | same section, second bullet; the router says to set the client's timeout explicitly   |
| Client-timeout bullet, "kills only the direct child"   | router: "may kill only the direct child, or nothing"; companion: `subprocess.run`     |
| Cap bullet, the number and the one fixed constant      | router, same bullet, without `threading.TIMEOUT_MAX`                                  |
| Cap bullet, `TIMEOUT_MAX` and `OverflowError`          | coding-python-resilience, "Checking a user-supplied timeout" (corrected, see there)   |
| Cap bullet, shape of the check                         | router in neutral words; companion with `float()`, `math.isfinite()`, `str()`         |
| Cap bullet, test list                                  | router in neutral words; companion with the Python values                             |
| Guard resources, `shutil.disk_usage`, `os.cpu_count`   | coding-python-resilience, "Retries, timeouts and headroom", last bullet               |
| "Python asyncio: two shutdowns that hang", whole       | coding-python-resilience, same heading; its two bullets and code blocks word for word |

Gaps the probes reported, each declined:

- "timeouts" stand among the failures to retry while the next bullet calls a timed-out call's
  outcome unknown. The next bullet decides it, and both probes applied it to the payment call.
- Idempotency keys, other 5xx replies, and a client that reports an error status as success.
  Predates the change, and the fix is a property of the API and the client in use.
- No attempt counts or delays. The right numbers depend on the dependency.
