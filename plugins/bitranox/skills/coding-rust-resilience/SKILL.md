---
name: coding-rust-resilience
description: Use when Rust code bounds a call with a timeout or has to stop work it started - tokio::time::timeout around a spawned task or a JoinHandle, a dropped JoinHandle, handle.abort(), a spawn_blocking closure that runs on after the timeout, a tokio program that hangs at exit while a blocking closure finishes, Runtime::shutdown_timeout, a reqwest call that never returns, reqwest::Client::new() without a timeout, reqwest::blocking giving up after 30 seconds, or choosing between reqwest timeout, read_timeout and connect_timeout. Loads alongside bitranox:coding-resilience.
---

# Resilience in Rust

Invoke `bitranox:coding-resilience` as well: it holds the rules (what to retry, what a timed-out
call means, pools, circuit breakers, degrading, guarding resources). This skill adds what a tokio
or reqwest timeout stops, and what runs on. It ships no scripts.

Every behaviour below was measured with tokio 1.54.2 and reqwest 0.13.5 on rustc 1.95.0, on Linux.

## What a tokio timeout stops

| The wait                                          | After the timeout, the work              | To stop it                            |
|---------------------------------------------------|------------------------------------------|---------------------------------------|
| `timeout(d, work())`, the future itself           | is dropped, it goes no further           | nothing to do                         |
| `timeout(d, tokio::spawn(work()))`, or the handle | runs on to its end                       | `handle.abort()`                      |
| `timeout(d, spawn_blocking(closure))`             | runs on to its end, also after `abort()` | a shared stop flag the closure checks |

- **`tokio::time::timeout` drops the future it wraps**, and the drop has happened when `timeout`
  returns. The work stops at the `.await` it had reached, so what it did before that stays done.
- **`timeout` around a `JoinHandle` leaves the task running.** It drops the handle, and a task whose
  handle is dropped runs to its end unwatched. Pass `&mut handle`, so the handle survives the
  timeout, then abort the task and await it:

  ```rust
  let mut handle = tokio::spawn(write_report());
  match timeout(limit, &mut handle).await {
      Ok(joined) => { /* finished in time; joined is Err if the task panicked */ }
      Err(_) => {
          handle.abort();
          match handle.await {
              Err(e) if e.is_cancelled() => { /* stopped; the steps before stay done */ }
              joined => { /* finished or panicked before the abort: read the result */ }
          }
      }
  }
  ```

- **A running `spawn_blocking` closure cannot be cancelled.** `abort()` cancels it only while it
  still waits in the queue. Share an `AtomicBool` with the closure and check it between steps:

  ```rust
  let stop = Arc::new(AtomicBool::new(false));
  let flag = Arc::clone(&stop);
  let mut scan = tokio::task::spawn_blocking(move || {
      for dir in dirs {
          if flag.load(Ordering::Relaxed) {
              return false; // stopped early
          }
          scan_dir(&dir);
      }
      true
  });
  let complete = match timeout(limit, &mut scan).await {
      Ok(done) => done,
      Err(_) => {
          stop.store(true, Ordering::Relaxed);
          scan.await // returns after the step that was running
      }
  };
  ```

  Await the handle again only in the timeout arm: a second await of a finished `JoinHandle` panics.

- **A blocking closure holds up the exit.** Dropping the runtime waits until a running closure ends.
  `Runtime::shutdown_timeout(d)` returns after `d` with the closure still running; it bounds the
  exit, it does not stop the closure.

## reqwest timeouts

**The async and the blocking `reqwest` client have different defaults.** Against a server that
accepts the connection and never answers, `reqwest::Client::new()` was still waiting after 45
seconds, while `reqwest::blocking::Client::new()` gave up after 30. Set the timeout on both, so
moving a call from one client to the other does not change it. What each setting of
`Client::builder()` bounds, with the async client:

| Setting           | Server never answers | Body stalls   | Body arrives slowly but steadily |
|-------------------|----------------------|---------------|----------------------------------|
| `timeout`         | ends it              | ends it       | cuts it off at the limit         |
| `read_timeout`    | ends it              | ends it       | lets it finish                   |
| `connect_timeout` | keeps waiting        | keeps waiting | lets it finish                   |

- `timeout` bounds the whole request, the body included: use it for a short call. One request can
  set its own with `.timeout(d)` on the request builder.
- `read_timeout` bounds each silence: use it for a large download whose length you cannot predict.
- `connect_timeout` bounds only the connection setup, so it never replaces one of the other two.

## Checklist (Rust)

- [ ] No `timeout` around a `JoinHandle` whose task is not aborted afterwards
- [ ] Every `spawn_blocking` closure that can run long checks a stop flag
- [ ] A runtime that may hold a blocking closure at exit ends with `shutdown_timeout`
- [ ] Every `reqwest` client, async or blocking, sets `timeout` or `read_timeout`

## See also

`bitranox:coding-resilience` (a timed-out call has an unknown outcome),
`bitranox:coding-rust-use-modern-libraries` (which crate),
`bitranox:coding-rust-performance-review` (when to use `spawn_blocking`),
`bitranox:coding-rust-clean-architecture` (the adapter that owns timeouts).
