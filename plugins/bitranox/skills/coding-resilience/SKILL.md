---
name: coding-resilience
description: Use when code depends on any external resource that can be absent, slow, flaky, rate-limited, or vanish mid-run - a network connection, remote service or HTTP/REST API, proxy, DNS name, database or connection pool, mount, disk space, CPU/memory headroom, or SSH/VNC session. Keywords - retry, backoff, jitter, timeout, health check, circuit breaker, graceful degradation, self-healing, pool eviction, rate limit, 429, connection reset, flaky, hang. For where resilience lives in a layered app see coding-clean-architecture; for library picks see coding-python-use-modern-libraries.
---

# Design for self-healing; never assume an external resource is up

## Overview

No external resource is guaranteed. A connection, remote service, API, proxy, DNS name, disk,
CPU/memory, mount, or DB pool can be absent, slow, flaky, rate-limited, or vanish mid-run. Never
treat one as granted or stable. Build the self-healing in from the start instead of coding the
happy path and bolting on error handling later. Resilience lives at the I/O boundary (the adapter),
not in the domain - see `bitranox:coding-clean-architecture`.

## When to use

- Calling a network service, HTTP/REST API, proxy, or DNS name.
- Reading/writing a DB, connection pool, mount, or remote filesystem.
- Driving a remote host over SSH (`bitranox:compuse-ssh`) or VNC (`bitranox:compuse-vnc`).
- Bulk-fetching from a host that throttles per IP (see `bitranox:net-rotating-proxies`).
- A heavy step that needs disk / CPU / memory headroom that may not be there.
- Any adapter sitting at an I/O boundary.

## Patterns

For the modern Python pick behind each, see `bitranox:coding-python-use-modern-libraries`.

- **Retry with backoff + jitter, always under a hard timeout.** Retry only transient failures
  (timeouts, connection resets, 429/503); never retry a deterministic 4xx. Exponential backoff with
  random jitter avoids a thundering herd. Cap the attempts AND put a timeout on every individual
  wait and on the whole operation - an unbounded retry with no timeout is a hang, not resilience.
  Python: `tenacity` (`@retry(stop=stop_after_attempt(n), wait=wait_exponential_jitter())`); set an
  explicit client timeout (`httpx2.Client(timeout=...)`) and `asyncio.wait_for(coro, timeout=)`.
- **A client timeout ends the WAIT, not the work.** Before calling a timeout protection, check
  whether the other side stops when the caller leaves. A server whose handler runs on after the
  connection drops, a job handed to a thread pool, a child process that outlives the parent's
  timeout (a timeout kills only the direct child): each keeps working, so a timed-out call has an
  UNKNOWN outcome, not a failed one. Before retrying a non-idempotent call after a timeout,
  re-read the state it would have changed (does the VM run, was the row written, did the job
  start), and report "outcome unknown" when the state cannot be read.
- **A strict status read stays strict for a DECISION, not inside a bounded WAIT.** Making a read
  strict (an unparseable or failed answer now raises instead of being read as a negative) is right
  where one answer decides what to do. But inside a loop that polls until a state is reached (wait
  for a VM to stop, a service to come up, a job to finish), a failed read means "not there yet":
  the loop must keep polling through it to its deadline, and on timeout name the LAST failure in
  its error. When you make a read strict, grep every caller and check each wait loop, or the
  refactor turns one transient failure during a stop or start into an aborted run. Pin it with two
  tests driven by a fake reader: one transient failure mid-wait (the wait must still succeed) and a
  reader that never recovers (it must time out naming the last error). Both must FAIL on a
  fail-fast loop, so run them against one before trusting them.
- **Validate a user-supplied socket timeout or deadline against a cap of 2147483 s, not
  `threading.TIMEOUT_MAX`.** Windows holds a socket timeout as `2**31 - 1` ms, which is
  2147483.647 s; use the whole-second 2147483 as the cap, so the allowed range is one integer a
  message can name. On Windows (observed on CPython 3.14) `TIMEOUT_MAX` is 4294967 s, yet a socket
  timeout above the `2**31 - 1` ms limit is ACCEPTED by `settimeout()` and fails only when the
  socket is used, with `OverflowError: timeout doesn't fit into C timeval` - mid-delivery, far from
  the bad value. On Linux both limits are about 9.2e9 s, so Linux CI never sees it. One fixed
  portable constant also keeps the refusal message identical on every platform, where a message
  built from `TIMEOUT_MAX` prints a platform-specific number. Shape the check so it cannot crash
  itself: refuse an int over the cap BEFORE calling `float()` (`isinstance(v, int) and v > CAP`;
  `float(10**400)` raises `OverflowError`), and after converting any other value (a config
  string) reject a non-finite result with `math.isfinite()` before the range check, since
  `float("1e400")` returns `inf` and `float("nan")` returns `nan` without raising. Never
  interpolate the refused value into the error (`str()` of an int over 4300 digits raises
  `ValueError`); name the field and the allowed range instead. Test the cap on Windows with a real
  socket read (a `socketpair` recv), not with `settimeout()` alone, and add a `10**400` int, the
  strings `"1e400"` and `"nan"`, and a value just over the cap.
- **Health-check, evict, replace.** Probe a member before/while using it; drop a faulty, flaky, or
  slow one and pull in a fresh one. Track per-member success/failure and evict on a failure ratio,
  not just on a hard-dead connection.
- **Answers from untrusted peers (proxies, mirrors, other nodes) can choose a value, never stop,
  ban or discard.** Three rules, one root cause: a lying peer gets whatever power its answer is
  given.
  1. A first-contact value every later step trusts (object size, ETag or identity, whether Range
     works) comes from two independent paths that agree (all that answered, with a warning when
     only one did), never from the first reply: one lying peer otherwise switches the mode,
     plants a wrong size, or plants an identity that gets every honest peer banned. When the
     answers disagree, ask further paths; a value no two paths agree on is not chosen, and the
     run ends as a plain failure naming the answers. A value chosen this way is still only a
     working value; a trusted check (a hash, the record below) catches a wrong one later.
  2. Never write a PERMANENT shared ban on an answer the ORIGIN could have produced (a 404, an
     identity change, a TLS certificate, a CONNECT refused with a status): one origin event then
     bans the whole pool for every later job. Measured: one ETag change banned 6 of 6 clean
     proxies, a CONNECT 502 banned 4 of 4. Evict for this run only, and ban only a peer that gave
     no answer at all: the TCP connection to the peer itself refused, failed or timed out. A
     peer that answers with a status, even one refusing CONNECT, did answer.
  3. Never build a hard stop ("the origin changed, abort") or a refusal of saved progress from
     peers AGREEING: peers that lie alike (page-injecting free proxies all answering 200 with the
     same page) fake agreement, and tightening the rule only moves the hole (two, then three
     agreeing liars stopped healthy runs, 3 of 3). Let agreement only evict the peers that
     disagree. When the job resumes from its own record that was verified when written (a
     manifest, a checkpoint), trust that record over a fresh vote, and "disagree" means
     disagreeing with the RECORD, however many peers outvote it: never refuse the record or
     tell the user to delete saved progress. A real change of the remote object then shows up
     in the trusted check (the hash no longer matches) and ends as a plain failure whose
     message names the grouped answers and says how to start over: that advice is right here
     because a trusted check failed, never because peers outvoted the record.
- **Maintain a pool at a target size with margin.** Keep ~100% spare so the fast healthy members
  carry the load and the rest are warm backup; rotate so no single member is hammered. Worked
  example: `bitranox:net-rotating-proxies` (right-sized, speed-weighted pick, evict-on-failure).
- **Rediscover; do not trust a cached list.** Re-resolve / re-validate endpoints each run -
  yesterday's live host may be dead now. A cached endpoint list is a stale assumption.
- **Top up to the target in the background** so attrition is invisible to the running work.
- **Circuit breaker for a repeatedly-failing dependency.** After N consecutive failures, OPEN the
  circuit: fail fast (or serve a fallback) instead of hammering a dead service; after a cool-off,
  try one probe (HALF-OPEN) and CLOSE on success. Stops one sick dependency cascading into a stall.
- **Before automating a DISRUPTIVE remedy (reboot, driver reload, service restart), check whether
  past occurrences STARTED during that same remedy.** A remedy that is also a trigger can loop: each
  reboot "fixes" the hang by inducing the next one. Climb cheaper rungs first (probe, soft reset,
  service restart) before the disruptive one, cap the number of remedy attempts per episode so a
  loop cannot run forever, and order the refusal/guard checks so every refusal branch is actually
  REACHABLE - a broad earlier check that shadows a narrower one placed after it means that branch
  never fires and the disruptive remedy runs anyway.
- **Degrade gracefully.** On partial failure return a partial result + a clear warning + a non-zero
  exit - never a silent wrong answer. If a target resolves somewhere unexpected (e.g. a public host
  to an internal IP), say so.
- **Before a NON-IDEMPOTENT action, a busy target means wait, then refuse.** When a pre-check finds
  the target busy right before a step that cannot be repeated (send a print job, post, charge),
  wait for it under a bounded timeout, then REFUSE with an exit code that says nothing was done.
  Never go ahead "with a warning". Measure first what the target does with a request while busy: a
  device may accept and silently queue it, so the job goes out late and nothing reports an error.
- **Guard resources.** Cap concurrency, memory, and payload/collection size (unbounded input is a
  DoS vector - see `bitranox:coding-input-sanitization`). Check disk / CPU / memory headroom before
  a heavy step (`shutil.disk_usage`, `os.cpu_count`, load) rather than assuming it is there; stream
  or paginate large data instead of materializing it whole.
- **ISOLATE each item in a batch of INDEPENDENT tasks.** A loop over N unrelated units (sync 38
  apps, poll 20 hosts) must not let one failure end the run. `set -euo pipefail` around such a loop
  does exactly that: the FIRST failing unit aborts the script, every later unit silently never runs,
  and the log shows no error because nothing errored - it stopped. The symptom is "sometimes only
  some of them updated", which reads like a flaky dependency and is not. Catch per unit, record the
  failure with the unit's name, keep going, and exit non-zero at the END with a tally. Reserve
  fail-fast for a genuine DEPENDENCY chain, where later steps are meaningless once one fails.

## Python asyncio: two shutdowns that hang instead of failing

Both raise nothing: `stop()` simply never returns, and the service manager kills the process when
its stop timeout expires. Bound every wait in the stop path (`asyncio.timeout(...)`), keeping their
sum under that stop timeout (systemd `TimeoutStopSec`), so the hang becomes an error, and check
these two first.

- **A cancel of a task that is awaiting another task arrives THROUGH the awaited child.**
  `parent.cancel()` cancels the child the parent is suspended on, and the parent then sees the
  child's `CancelledError`. So `try: await child except CancelledError:`, written for "the child
  was cancelled, restart it", also catches the parent's OWN cancellation and swallows it; the
  parent loops on, and whatever gathers it waits forever. Prefer waiting without raising the
  child's outcome: the two cancels can then never be confused, and a crash arrives as
  `child.exception()` to inspect rather than an exception to catch. Re-raising when the cancel was
  aimed at you also works:

  ```python
  child = asyncio.create_task(work())
  try:
      await asyncio.wait({child})   # never raises the child's CancelledError
  finally:
      child.cancel()                # WE were cancelled: take the child down too (no-op if done)
  if child.cancelled():
      ...                           # someone else cancelled the child: restart it

  # or keep `await child` and tell the two cancels apart:
  try:
      await child
  except asyncio.CancelledError:
      task = asyncio.current_task()
      if task is not None and task.cancelling():   # 3.11+: a cancel is pending on US
          raise
      ...                           # only the child was cancelled: restart it
  ```

- **`Server.wait_closed()` waits for every client connection (from 3.12.0; on 3.11 it returned at
  once).** After `server.close()` it returns only when every accepted client transport has closed,
  so one client that stays connected and idle - a handler parked in `readline()`, a peer that
  never sends EOF - hangs the teardown forever. A server being stopped must close its clients. On
  3.12 that means tracking them: the handler does `clients.add(writer)` on entry and
  `clients.discard(writer)` plus `writer.close()` in its `finally`.

  A graceful close is not enough on its own: a client that stopped READING while the server still
  has data buffered for it never lets its transport finish closing, so `wait_closed()` hangs after
  `close_clients()` or `writer.close()` too. Close gracefully, then abort what is left:

  ```python
  server.close()                            # stops listening only
  if hasattr(server, "close_clients"):      # 3.13+
      server.close_clients()                # graceful: tries to flush buffered writes first
  else:                                     # 3.12: the tracked writers
      for writer in list(clients):
          writer.close()
  try:
      async with asyncio.timeout(5):
          await server.wait_closed()
  except TimeoutError:                      # a peer stopped reading: its buffer never drains
      if hasattr(server, "abort_clients"):  # 3.13+
          server.abort_clients()
      else:
          for writer in list(clients):
              writer.transport.abort()
      async with asyncio.timeout(5):
          await server.wait_closed()
  ```

## Common mistakes

| Mistake                                         | Do instead                                                                    |
|-------------------------------------------------|-------------------------------------------------------------------------------|
| Assuming a resource is always up / stable       | Treat every external call as fallible; health-check, retry, have a fallback   |
| Unbounded retries with no timeout               | Cap attempts AND bound every wait + the whole op with a timeout               |
| Retrying a deterministic error (4xx, bad input) | Retry only transient failures; fail fast on permanent ones                    |
| A strict status read that aborts a wait loop    | Strict for a decision; inside a bounded wait, poll on and name the last error |
| Fixed-interval retry from many clients          | Exponential backoff WITH jitter, to avoid a thundering herd                   |
| Trusting a cached endpoint / host list          | Rediscover and re-validate each run                                           |
| Hammering a dependency that keeps failing       | Circuit breaker: fail fast while OPEN, probe on HALF-OPEN                     |
| Silent degradation (partial result looks whole) | Partial result + explicit warning + non-zero exit                             |
| Letting untrusted peers' answers stop or ban    | Peers may pick a value; stop, ban or discard only on a trusted check          |
| No headroom / concurrency / size checks         | Bound concurrency, memory, payload; check disk/CPU before a heavy step        |
