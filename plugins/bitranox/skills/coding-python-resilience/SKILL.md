---
name: coding-python-resilience
description: Use when Python code needs its retry, timeout or shutdown right - a tenacity retry, an httpx2 client timeout, asyncio.wait_for, subprocess.run with a timeout, a user-supplied socket timeout checked against threading.TIMEOUT_MAX, "OverflowError timeout doesn't fit into C timeval" on Windows, an asyncio service whose stop() never returns until systemd kills it, except asyncio.CancelledError around an awaited task, task.cancelling(), Server.wait_closed() hanging, close_clients or abort_clients, or a disk and CPU check with shutil.disk_usage before a heavy step. Loads alongside bitranox:coding-resilience.
---

# Resilience in Python

Invoke `bitranox:coding-resilience` as well: it holds the rules (what to retry, what a timeout does
not stop, pools, circuit breakers, degrading, guarding resources). This skill adds the Python calls
for them and the Python behaviour that breaks them silently. The library per task is in
`bitranox:coding-python-use-modern-libraries`.

## Retries, timeouts and headroom

- **Retry with `tenacity`** (`@retry(stop=stop_after_attempt(n), wait=wait_exponential_jitter())`),
  and name the transient errors with `retry=retry_if_exception_type(...)`: without it every
  `Exception` is retried, a deterministic one too (measured: a `ValueError` ran three times).
- **Set an explicit client timeout** (`httpx2.Client(timeout=...)`) and bound each await with
  `asyncio.wait_for(coro, timeout=)`. `wait_for` does not bound a task that swallows its cancel, so
  wait for a task you cancelled with `asyncio.wait` (see the asyncio section below).
- **Map every client error a caller may see.** `except httpx2.TransportError` covers the timeouts
  and connection errors but not `DecodingError` (a body declared gzip that is not gzip) or
  `TooManyRedirects`: both derive from `RequestError` directly, so end the `except` chain with
  `except httpx2.RequestError`.
- **`settimeout(t)` bounds one whole `sendall()`, not the gap without progress.** A slow but healthy
  peer fails a big one: 600 KB at 200 KB/s with `t=1` timed out after 1.0 s, and the same data in
  1 KiB pieces went through. Send pieces small enough that `piece / slowest healthy rate` stays
  well under `t`, and never over 64 KiB: on Windows one `sendall(64 MB)` to a peer that never reads
  returned at once as sent (measured on Python 3.13), so test a stalled peer there.
- **`subprocess.run(timeout=...)` kills only the direct child** (measured: a grandchild ran to its
  end), so the work can go on after `TimeoutExpired`.
- **Check headroom before a heavy step** with `shutil.disk_usage`, `os.cpu_count` and the load.

## Checking a user-supplied timeout

**Check it against 2147483 s, the cap `bitranox:coding-resilience` sets, as a constant of your own,
never against `threading.TIMEOUT_MAX`.** On Windows a socket timeout above `2**31 - 1` ms
(2147483.647 s) raises `OverflowError: timeout doesn't fit into C timeval` in `settimeout()`,
`socket.setdefaulttimeout()` and `create_connection(timeout=...)` (measured on CPython 3.10 to
3.15), while `TIMEOUT_MAX` is 4294967 s there: a check against it passes a value that every
connection then refuses, far from where the value was read. On Linux, CPython 3.10 and 3.11 accept
such a value and wrap it in `poll()`'s C int: `settimeout(4294968)` timed out after 0.7 s, since
4294968000 ms modulo `2**32` is 704 ms. 3.12 and 3.14 waited the full time (3.13 and 3.15 not
measured on Linux). A message built from `TIMEOUT_MAX` also prints a platform-specific number.

Shape the check so it cannot crash itself:

- Range-check an int BEFORE calling `float()` (`isinstance(v, int) and abs(v) > CAP`;
  `float(10**400)` raises `OverflowError`).
- After converting any other value (a config string) reject a non-finite result with
  `math.isfinite()` before the range check, since `float("1e400")` returns `inf` and
  `float("nan")` returns `nan` without raising.
- Never interpolate the refused value into the error (`str()` of an int over 4300 digits raises
  `ValueError`); name the field and the allowed range instead.
- Test it with a `10**5000` int (too big for `float()` and for `str()`), the strings `"1e400"` and
  `"nan"`, and assert that your own check refuses the cap + 1 on every platform, because the
  platforms fail in different ways: Windows refuses at the call, older CPython on Linux silently
  shortens the wait.

## A thread cannot be timed out

`future.result(timeout=...)`, and `asyncio.wait_for` around `asyncio.to_thread(...)`, end the wait
while the thread runs on, and three places then wait for it (measured on CPython 3.12 and 3.14):

- **Leaving `with ThreadPoolExecutor()`** joins the workers, so a `result(timeout=0.3)` inside it
  raised only after the 2 s call had ended. Create the pool without `with` and call
  `shutdown(wait=False, cancel_futures=True)` in a `finally`.
- **The interpreter's exit** joins the workers of every `ThreadPoolExecutor`, one shut down with
  `wait=False` too.
- **`asyncio.run()`** joins the default executor before it returns, for up to 300 s (on 3.11 with no
  limit).

So give the blocking call its own bound (a socket timeout). Where it has none, run it in a
`threading.Thread(daemon=True)`, which exit does not wait for, or in a subprocess you can kill. In a
test, release the fake that blocks before the loop or pool closes, and assert the ELAPSED time, not
only the error type. Use a peer that trickles its reply: a silent one is cut by the socket timeout
and passes on the broken code too.

**Ctrl-C does not stop a worker that retries.** Interrupting `executor.map` cancels only the futures
still queued, and the `with` exit then waits until the running workers have used up their retries.
Have each worker check a `threading.Event` before every attempt and pause with `event.wait(delay)`,
not `time.sleep(delay)`. In the main thread wait in a loop of
`wait(pending, timeout=0.1, return_when=FIRST_EXCEPTION)` (from `concurrent.futures`; an untimed
wait can hold back the SIGINT handler), and in its `except BaseException:` set the event, call
`shutdown(wait=False, cancel_futures=True)` and re-raise. The exit still waits for the attempts in
flight, so bound each attempt too.

## Python asyncio: two shutdowns that hang instead of failing

Both raise nothing: `stop()` simply never returns, and the service manager kills the process when
its stop timeout expires. Bound every wait in the stop path, keeping their sum under that stop
timeout (systemd `TimeoutStopSec`), so the hang becomes an error, and check these two first. Wait
for a task you cancelled with `asyncio.wait({task}, timeout=...)` and treat a task still pending as
the error: `asyncio.timeout(...)` or `asyncio.wait_for` around `await task` ends the wait by
cancelling through that same task, so a task that swallows its cancel hangs them too (measured on
CPython 3.11 to 3.15).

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

## Checklist (Python)

- [ ] `tenacity` names the exceptions it retries and has a stop; every client and await has a
      timeout
- [ ] No timed-out thread is joined by a `with ThreadPoolExecutor()`, `asyncio.run()` or the exit
- [ ] A timeout value from outside is checked against 2147483, not `threading.TIMEOUT_MAX`
- [ ] No `except asyncio.CancelledError` around `await child` that goes on without checking
      `cancelling()`
- [ ] `stop()` waits with `asyncio.wait({task}, timeout=...)`; a stopped server closes its clients,
      then aborts what is left

## See also

`bitranox:coding-resilience` (the rules these calls serve),
`bitranox:coding-python-use-modern-libraries` (why `tenacity` and `httpx2`),
`bitranox:coding-python-clean-architecture` (the adapter that owns retries and timeouts).
