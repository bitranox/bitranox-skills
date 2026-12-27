---
name: coding-resilience
description: Use when code depends on any external resource that can be absent, slow, flaky, rate-limited, or vanish mid-run - a network connection, remote service or HTTP/REST API, proxy, DNS name, database or connection pool, mount, disk space, CPU/memory headroom, or SSH/VNC session. Keywords - retry, backoff, jitter, timeout, health check, circuit breaker, graceful degradation, self-healing, pool eviction, rate limit, 429, connection reset, flaky, hang. For where resilience lives in a layered app see coding-clean-architecture; for library picks see coding-use-modern-libraries. Routes Python to coding-python-resilience and Rust to coding-rust-resilience.
---

# Design for self-healing; never assume an external resource is up

## Overview

No external resource is guaranteed. A connection, remote service, API, proxy, DNS name, disk,
CPU/memory, mount, or DB pool can be absent, slow, flaky, rate-limited, or vanish mid-run. Never
treat one as granted or stable. Build the self-healing in from the start instead of coding the
happy path and bolting on error handling later. Resilience lives at the I/O boundary (the adapter),
not in the domain - see `bitranox:coding-clean-architecture`.

## Route by language

| Code that uses the resource | Load as well                                                                                                             |
|-----------------------------|--------------------------------------------------------------------------------------------------------------------------|
| Python                      | `bitranox:coding-python-resilience` (`tenacity`, client timeouts, checking a timeout value, asyncio shutdowns that hang) |
| Rust                        | `bitranox:coding-rust-resilience` (what a tokio timeout stops and what runs on, reqwest timeouts and their defaults)     |
| anything else               | nothing: this skill alone; map each part by its role, as below                                                           |

**Any other language** (Go, TypeScript, Java, Bash, ...) has no companion: map each part by its
role. The retry is that language's maintained retry library or a short loop, as long as it keeps
all four parts (transient errors only, backoff, jitter, capped attempts). Every wait takes the
timeout its client or runtime offers; look up that timeout's DEFAULT, since some clients wait
forever, and what it stops when it fires, the wait only or the work too. The headroom check uses
the platform's own disk, memory and CPU figures.

## When to use

- Calling a network service, HTTP/REST API, proxy, or DNS name.
- Reading/writing a DB, connection pool, mount, or remote filesystem.
- Driving a remote host over SSH (`bitranox:compuse-ssh`) or VNC (`bitranox:compuse-vnc`).
- Bulk-fetching from a host that throttles per IP (see `bitranox:net-rotating-proxies`).
- A heavy step that needs disk / CPU / memory headroom that may not be there.
- Any adapter sitting at an I/O boundary.

## Patterns

- **Retry with backoff + jitter, always under a hard timeout.** Retry only transient failures
  (timeouts, connection resets, 429/503); never retry a deterministic 4xx. Exponential backoff with
  random jitter avoids a thundering herd. Cap the attempts AND put a timeout on every individual
  wait and on the whole operation - an unbounded retry with no timeout is a hang, not resilience.
  Set the client's own timeout explicitly rather than trusting its default.
- **A client timeout ends the WAIT, not the work.** Before calling a timeout protection, check
  whether the other side stops when the caller leaves. A server whose handler runs on after the
  connection drops, a job handed to a thread pool, a child process that outlives the parent's
  timeout (which may kill only the direct child, or nothing): each keeps working, so a timed-out
  call has an UNKNOWN outcome, not a failed one. Before retrying a non-idempotent call after a
  timeout, re-read the state it would have changed (does the VM run, was the row written, did the
  job start), and report "outcome unknown" when the state cannot be read.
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
- **Validate a user-supplied socket timeout or deadline against one portable cap, 2147483 s.** The
  limit differs by platform: `poll()` takes its timeout as a signed 32-bit count of milliseconds
  (`2**31 - 1` ms is 2147483.647 s), and a value past that count can be refused on one platform
  and silently turned into a much SHORTER wait on another. One fixed whole number also
  keeps the refusal message identical on every platform. Shape the check so it cannot crash
  itself: compare an integer before converting it to a float, reject infinity and NaN before the
  range check, and never put the refused value into the error; name the field and the allowed
  range. Test a value just over the cap, a huge integer, infinity and NaN, and run the test on the
  platform with the low limit too.
- **Readiness is an ANSWERED request, not a socket file and not a connect.** A unix socket file
  outlives the server that made it, so testing for the file passes on a dead one. A connect
  succeeds as soon as the server listens, before it serves: the kernel queues the connection with
  nobody accepting it, and a start that then hangs reads as up. Send the cheapest real request (a
  ping, a greeting, a health URL) under a short timeout, repeat it up to an overall deadline, and
  count only an answer that means "serving": a 503 is not one. Test the check against a fake that
  listens and never answers (not ready) and against one that answers (ready).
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
  a heavy step rather than assuming it is there; stream or paginate large data instead of
  materializing it whole.
- **ISOLATE each item in a batch of INDEPENDENT tasks.** A loop over N unrelated units (sync 38
  apps, poll 20 hosts) must not let one failure end the run. `set -euo pipefail` around such a loop
  does exactly that: the FIRST failing unit aborts the script, every later unit silently never runs,
  and the log shows no error because nothing errored - it stopped. The symptom is "sometimes only
  some of them updated", which reads like a flaky dependency and is not. Catch per unit, record the
  failure with the unit's name, keep going, and exit non-zero at the END with a tally. Reserve
  fail-fast for a genuine DEPENDENCY chain, where later steps are meaningless once one fails.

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
