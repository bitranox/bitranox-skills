---
name: coding-rust-clean-architecture
description: Use when structuring a Rust workspace or crate into domain, application, adapter and composition-root layers - one crate per layer, a binary crate wiring adapters in main.rs, port traits in the application crate, generics versus Box<dyn Trait> or Arc<dyn Trait> for a port, async fn in a trait failing E0038 not dyn compatible or a future not Send in tokio::spawn or an axum handler, async-trait, sqlx transactions behind a unit-of-work trait, serde, axum or sqlx types reaching the domain, cargo metadata, cargo tree or cargo-deny to check what a layer crate depends on, pub(crate) as a fence, or contract tests run against every adapter. Loads alongside bitranox:coding-clean-architecture.
---

# Clean architecture in Rust

## Overview

Invoke `bitranox:coding-clean-architecture` as well: it holds the method (the layers, the
dependency rule, ports owned by the application, unit of work, outbox, idempotency, the testing
API, the composition root, the non-negotiables and the GENERATE / REVIEW / LIBRARY / SCRIPT
modes). This skill adds how Cargo, traits and visibility carry that method in Rust. It ships no
scripts.

Everything marked measured ran on cargo, rustc 1.95.0 and clippy 0.1.95 (edition 2024) on Linux,
with axum 0.8.9, sqlx 0.8.6 (sqlite), tokio 1.54.1, serde 1.0.230, thiserror 2.0.21, async-trait
0.1.89 and cargo-deny 0.22.3. The code below is cut from one workspace that built and passed its
tests, clippy with `-D warnings` and `cargo fmt --check`; its full text is in
`references/example-workspace.md` (use the Read tool on it when generating a new workspace).
Idempotency was not built there.

Errors, newtypes and `TryFrom` at boundaries are not repeated here: see
`bitranox:coding-rust-data-architecture`; secrets at a boundary:
`bitranox:coding-rust-input-sanitization`.

## Workspace layout: a crate per layer

```text
Cargo.toml              [workspace] members = ["crates/*"], [workspace.dependencies]
crates/
  ledger-domain/        rules; depends on thiserror only
  ledger-application/   use cases + ports (traits); depends on the domain
  ledger-adapter-memory/
  ledger-adapter-sqlite/  sqlx lives here and nowhere else
  ledger-adapter-http/    axum and serde live here
  ledger-testing/       port contract suite; only ever a dev-dependency
  ledger-app/           binary crate: the composition root (main.rs)
```

- **One crate per layer, and per bounded context once there are several**
  (`orders-domain`, `billing-domain`, ...). Two contexts stay independent when neither declares
  the other; a shared kernel is its own small crate both declare.
- **One crate per adapter technology**, so sqlx or axum compile only where they are used and the
  binary picks which adapters exist in the process.
- **Declare every internal crate once** in `[workspace.dependencies]`
  (`ledger-domain = { path = "crates/ledger-domain" }`) and in each member as
  `ledger-domain.workspace = true`. Listing a crate there does not make it visible to any member:
  only the member's own `[dependencies]` do.
- **The binary crate is the composition root.** A trivial adapter only the binary needs (a system
  clock) may live in it.

## Cargo's dependency graph is the layer check

Inside a workspace the dependency rule reduces to which crates each layer declares, because:

- **A crate can name only std, core, alloc and the crates it declares.** Measured:
  `use sqlx::Sqlite;` planted in the domain failed with `E0432 unresolved import sqlx` although
  sqlx was in the same workspace and lockfile. A crate reached only transitively cannot be named.
- **Cargo refuses a cycle.** Measured: the application declaring the memory adapter (which
  declares the application) failed with
  `cyclic package dependency: package ledger-application ... depends on itself`. A
  DEV-dependency back is accepted (measured: the application dev-depending on the memory adapter
  built and tested), so its tests may use adapters.

A wrong line in a `Cargo.toml` is easy to miss in review, so make the rule a test. It reads the
declared dependencies with `cargo metadata` and fails on anything outside an allow-list (an
allow-list, not a deny-list: a new dependency fails until someone decides which layer may have
it):

```rust
const ALLOWED: &[(&str, &[&str])] = &[
    ("ledger-domain", &["thiserror"]),
    ("ledger-application", &["ledger-domain", "thiserror"]),
    ("ledger-adapter-sqlite", &["ledger-domain", "ledger-application", "sqlx"]),
    // ... one row per layer crate
];

#[test]
fn layer_crates_declare_only_allowed_dependencies() {
    let out = Command::new(env!("CARGO"))
        .args(["metadata", "--format-version", "1", "--no-deps", "--offline"])
        .output()
        .expect("run cargo metadata");
    assert!(out.status.success(), "{}", String::from_utf8_lossy(&out.stderr));
    let meta: serde_json::Value = serde_json::from_slice(&out.stdout).expect("metadata json");
    let packages = meta["packages"].as_array().expect("packages");
    for (name, allowed) in ALLOWED {
        let pkg = packages.iter().find(|p| p["name"] == *name).unwrap_or_else(|| panic!("{name} missing"));
        // kind null = normal, "build" = build-dependency; dev-dependencies are the tests' business.
        let declared: BTreeSet<&str> = pkg["dependencies"].as_array().expect("dependencies").iter()
            .filter(|d| d["kind"].is_null() || d["kind"] == "build")
            .map(|d| d["name"].as_str().expect("name"))
            .collect();
        let allowed: BTreeSet<&str> = allowed.iter().copied().collect();
        let extra: Vec<_> = declared.difference(&allowed).collect();
        assert!(extra.is_empty(), "{name} declares {extra:?}, outside its layer's allow-list");
    }
}
```

It lives in the binary crate's `tests/`, with serde_json as a dev-dependency there and
`std::collections::BTreeSet` and `std::process::Command` imported. Measured RED:
`sqlx.workspace = true` planted in the domain gave
`ledger-domain declares ["sqlx"], outside its layer's allow-list`, and `axum.workspace = true`
in the application gave the same for axum; both passed again once removed. `--no-deps` is right
here: it lists what each member DECLARES, which is exactly what it can name. It does not see what
a declared crate pulls in behind it; pin that with cargo-deny.

For a quick look by hand, `cargo tree -p ledger-domain -e normal --depth 1` lists the domain's
direct dependencies and `cargo tree -i sqlx -e normal --depth 1` lists who depends on sqlx
(measured: only `ledger-adapter-sqlite`).

**cargo-deny** pins one heavy crate to the crates allowed to depend on it directly, wherever in
the graph the dependent sits. Measured, this `deny.toml` passed `cargo deny check bans`, and with
sqlx planted in the domain it exited non-zero (2) with
`error[banned]: crate 'sqlx = 0.8.6' is explicitly banned` and
`direct parent 'ledger-domain = 0.1.0' of banned crate 'sqlx = 0.8.6' was not marked as a wrapper`:

```toml
[bans]
multiple-versions = "allow"
deny = [
    { crate = "sqlx", wrappers = ["ledger-adapter-sqlite"] },
    { crate = "axum", wrappers = ["ledger-adapter-http", "ledger-app"] },
]
```

`wrappers` names the crates allowed to be a DIRECT parent of the banned crate; any other direct
parent fails, however deep it sits. Measured: the domain declaring a new `ledger-util` that
declares sqlx failed cargo-deny with
`direct parent 'ledger-util = 0.1.0' ... was not marked as a wrapper`, and failed the
allow-list test with `ledger-domain declares ["ledger-util"]`. It
checks only the crates you list, and a crate many libraries use (serde) has too many direct
parents to list; the allow-list test covers every layer crate. Use cargo-deny beside it, not
instead of it.

## The domain crate

- No async, no I/O, no serde, no framework: the allow-list holds `thiserror` and nothing else.
  `thiserror` is a derive with no type of its own in your signatures, so it is a deliberate
  allow-list entry, not a leak.
- No `#[derive(Serialize, Deserialize)]` on domain types: the wire format belongs to an adapter's
  DTO, mapped at the boundary (see `bitranox:coding-rust-data-architecture` for `TryFrom` there).
- `&mut self` on a value the caller owns is not shared state. What stays out of the domain is
  state shared across calls: a `static`, a `Mutex`, `RefCell` or `OnceLock` cache. Prefer rules
  as functions from values to values:
  `transfer(&from, &to, amount) -> Result<(Account, Account), DomainError>`.
- Money in integer minor units behind a newtype (`Cents(u64)`), arithmetic with `checked_add` and
  `checked_sub`, each failure its own `DomainError` variant.

## Ports: traits owned by the application crate

```rust
/// Port-level failure. The cause is boxed so no backend type (sqlx, io) appears in a signature.
#[derive(Debug, thiserror::Error)]
#[error("storage backend failed")]
pub struct StoreError(#[source] Box<dyn Error + Send + Sync>);

/// Opens transactions. Generic use, so its async methods need no boxing.
pub trait UnitOfWork: Send + Sync {
    type Tx: Transaction;
    fn begin(&self) -> impl Future<Output = Result<Self::Tx, StoreError>> + Send;
    fn unpublished(&self)
    -> impl Future<Output = Result<Vec<TransferRecorded>, StoreError>> + Send;
}

/// Transaction-bound repository. Dropping it without `commit` rolls back.
pub trait Transaction: Send {
    fn load(&mut self, id: AccountId)
    -> impl Future<Output = Result<Option<Account>, StoreError>> + Send;
    fn save(&mut self, account: &Account) -> impl Future<Output = Result<(), StoreError>> + Send;
    fn record(&mut self, event: &TransferRecorded)
    -> impl Future<Output = Result<(), StoreError>> + Send;
    fn commit(self) -> impl Future<Output = Result<(), StoreError>> + Send;
}

/// Synchronous port: dyn-compatible, so it can be shared as `Arc<dyn Clock>`.
pub trait Clock: Send + Sync {
    fn now_unix_ms(&self) -> u64;
}
```

- **A port signature names only std, domain types and the application's own types.** The port's
  error boxes the backend cause, so `sqlx::Error` never appears in it; the adapter maps with
  `.map_err(StoreError::backend)`.
- **Declare an async port method as `fn m(..) -> impl Future<Output = T> + Send`, not `async fn`.**
  Measured: `async fn` in a `pub trait` warns `async_fn_in_trait` ("auto trait bounds cannot be
  specified"), and a port written with `async fn` and called from a generic task in
  `tokio::spawn` failed `future cannot be sent between threads safely`. An axum handler needs a
  `Send` future too. Implementations may still write `async fn` (measured: both adapters did, and
  the compiler checked the `Send` bound for them).
- **`commit(self)` consumes the transaction; dropping it rolls back.** The use case cannot touch
  the transaction after commit, and an early `?` return rolls back on its own. Measured for both
  adapters by the contract below.
- **Keep ports narrow:** a use case takes the trait it needs, and a wide repository splits into
  reader and writer traits.

## Static or dynamic dispatch for a port

| Port declared as                          | Pass it as                    | `dyn` works?                      |
|-------------------------------------------|-------------------------------|-----------------------------------|
| Sync methods only (`Clock`)               | `Arc<dyn Clock>` or a generic | Yes                               |
| `-> impl Future + Send` or `async fn`     | Generic `U: UnitOfWork`       | No: E0038                         |
| `#[async_trait]`                          | `Arc<dyn Port>`               | Yes; every call allocates a `Box` |
| `-> Pin<Box<dyn Future<..> + Send + '_>>` | `Box<dyn Port>`               | Yes; boxed by hand, no macro      |

Measured: `Box<dyn Native>` over a trait with `-> impl Future + Send` failed with E0038, "the
trait `Native` is not dyn compatible ... because method `load` references an `impl Trait` type in
its return type"; the `#[async_trait]` and hand-boxed versions both ran as `Arc<dyn _>` and
`Box<dyn _>`.

Default to generics for async ports (`TransferFunds<U: UnitOfWork>`): no allocation per call and
no macro. Use `dyn` for sync ports and for a list of plugins chosen at run time. To pick an
adapter at run time without `dyn`, branch in `main` and call one generic function per branch:

```rust
/// Generic over the adapter: one monomorphised copy per branch in `main`, no `dyn`.
async fn serve<U: UnitOfWork + 'static>(uow: U, addr: &str) -> anyhow::Result<()> {
    let use_case = Arc::new(TransferFunds::new(uow, Arc::new(SystemClock)));
    let listener = tokio::net::TcpListener::bind(addr).await?;
    axum::serve(listener, router(use_case)).await?;
    Ok(())
}

#[tokio::main]
async fn main() -> anyhow::Result<()> {
    // Config is read here and nowhere else.
    let db = std::env::var("LEDGER_DB").unwrap_or_else(|_| "memory".to_owned());
    let addr = std::env::var("LEDGER_ADDR").unwrap_or_else(|_| "127.0.0.1:8080".to_owned());
    match db.as_str() {
        "memory" => serve(InMemoryUow::default(), &addr).await,
        url => serve(SqliteUow::connect(url, 1).await?, &addr).await,
    }
}
```

That `main` is the whole composition root: it reads config, builds adapters, wires them to the
use case and serves. Measured: it served against a SQLite file and answered `404` for an unknown
account and `{"code":"rejected",...}` for a transfer to the same account.

## axum, serde and sqlx stay in their adapters

- **HTTP:** the serde DTO is private to the adapter crate, with `#[serde(deny_unknown_fields)]`,
  and becomes the application's command through `From` (or `TryFrom` when it must validate):

  ```rust
  impl From<TransferRequest> for TransferCommand {
      fn from(r: TransferRequest) -> Self {
          Self { from: AccountId::new(r.from), to: AccountId::new(r.to), amount: Cents::new(r.cents) }
      }
  }
  ```

  A generic handler is registered per adapter type: `post(transfer::<U>)` with
  `State<Arc<TransferFunds<U>>>`. It compiles only because every port future is `Send`.
- **Errors to status codes:** the adapter matches the application error with no wildcard arm, so
  a new variant is a compile error where it must be mapped. Measured: adding `Frozen` to
  `TransferError` failed `E0004 non-exhaustive patterns: &TransferError::Frozen not covered` in
  the HTTP adapter.

  ```rust
  let (status, code) = match err {
      TransferError::UnknownAccount(_) => (StatusCode::NOT_FOUND, "unknown_account"),
      TransferError::Rejected(DomainError::InsufficientFunds { .. }) => {
          (StatusCode::CONFLICT, "insufficient_funds")
      }
      TransferError::Rejected(_) => (StatusCode::UNPROCESSABLE_ENTITY, "rejected"),
      TransferError::Store(_) => (StatusCode::SERVICE_UNAVAILABLE, "storage"),
  };
  ```

- **SQL:** rows become domain types inside the adapter, in private functions; integer width
  changes go through `try_from`, never `as` (`i64::try_from(raw).map_err(StoreError::backend)`).

## Errors per layer

| Layer          | Type                                                      | Crosses outward as                             |
|----------------|-----------------------------------------------------------|------------------------------------------------|
| Domain         | `DomainError` enum (`thiserror`)                          | `TransferError::Rejected(#[from] DomainError)` |
| Port           | `StoreError(Box<dyn Error + Send + Sync>)`, app crate     | `TransferError::Store(#[from] StoreError)`     |
| Application    | `TransferError`, one variant per outcome a caller acts on | matched by each driving adapter                |
| Driven adapter | `sqlx::Error`, `std::io::Error`                           | `.map_err(StoreError::backend)`, never further |
| Binary         | `anyhow::Result` in `main`                                | exit status                                    |

The rules for well-behaved error types (variant naming, `source()`, no `unwrap` on input paths)
are in `bitranox:coding-rust-data-architecture` ("Errors").

## Unit of work with sqlx

`pool.begin()` returns `sqlx::Transaction<'static, Sqlite>`, so the adapter's transaction type
needs no lifetime and `type Tx = SqliteTx;` needs no generic associated type:

```rust
pub struct SqliteTx {
    tx: sqlx::Transaction<'static, Sqlite>,
}

impl Transaction for SqliteTx {
    async fn load(&mut self, id: AccountId) -> Result<Option<Account>, StoreError> {
        let row: Option<(i64,)> = sqlx::query_as("SELECT cents FROM accounts WHERE id = ?")
            .bind(to_db(id.get())?)
            .fetch_optional(&mut *self.tx)
            .await
            .map_err(StoreError::backend)?;
        row.map(|(cents,)| Ok(Account::new(id, Cents::new(from_db(cents)?))))
            .transpose()
    }
    // save, record (the outbox row) and commit follow the same shape
    async fn commit(self) -> Result<(), StoreError> {
        self.tx.commit().await.map_err(StoreError::backend)
    }
}
```

- Every statement runs on `&mut *self.tx`, so balances and the outbox row commit together.
- Lock ordering lives in the use case: load the lower id first whatever the direction of the
  transfer, then call the domain rule, save both, record the event, commit.
- The in-memory adapter mirrors the contract: `begin` copies the state, `commit` writes the copy
  back, drop discards it.
- **sqlx shares one `sqlite::memory:` database across a pool's connections.** Measured: a table
  created on one of two connections held at once from the same pool was visible on the other,
  while a separate `SqliteConnection::connect("sqlite::memory:")` did not see it. A pool of one
  connection is not needed for an in-memory contract test; a second pool or connection is a
  second, empty database.

## Testing: in-memory adapters and one contract for all

- **The contract is generic code in a `-testing` crate** that every adapter crate takes as a
  plain dev-dependency (no feature flag needed), with one test per adapter:

  ```rust
  pub async fn uow_contract<U, F, Fut>(make: F)
  where
      U: UnitOfWork,
      F: Fn() -> Fut,
      Fut: Future<Output = U>,
  {
      committed_write_is_visible(make().await).await;
      dropped_transaction_rolls_back(make().await).await;
      transfer_writes_balances_and_outbox_together(make().await).await;
      refused_transfer_changes_nothing(make().await).await;
  }

  #[tokio::test]
  async fn in_memory_uow_honours_the_port_contract() {
      ledger_testing::uow_contract(|| async { InMemoryUow::default() }).await;
  }
  ```

  Measured, each of these mutants turned the suite red: the in-memory `commit` writing nothing,
  the in-memory `save` writing through to the shared state before commit, and the SQLite
  `commit` dropping the transaction instead of committing it.
- **The testing crate is the testing API:** seeding through the port (`seed(&uow, &[(1, 100)])`),
  a `FrozenClock` for the `Clock` port. It is never a normal dependency, which the allow-list test
  enforces.
- **A driving adapter is tested without a socket:** build the router over the in-memory adapter
  and send requests with `tower::ServiceExt::oneshot` (measured: 204, 409, 404 and 422 for a good
  transfer, an overdraft, an unknown account and an unknown JSON field).

## Visibility: the second fence inside a crate

- A layer crate's `pub` items are its contract. Keep helpers private or `pub(crate)`, modules
  private, and re-export the API from `lib.rs` (`mod transfer; pub use transfer::{...};`).
  Measured: the binary calling the SQLite adapter's private `to_db` failed with
  `E0603 function to_db is private`.
- Visibility gives no direction INSIDE a crate: `pub(crate)` items are visible to every module of
  the crate, the domain module included. Direction between layers needs crate boundaries.

## One crate (SCRIPT mode, a small tool)

Layers become modules (`mod domain; mod application; mod adapters;` in `main.rs`, ports as
`pub(crate) trait`). Nothing enforces their direction: measured, a domain module naming
`crate::adapters::Stdin` built without complaint. A test over the domain module's source is the
cheap fence:

```rust
#[test]
fn domain_module_names_no_sibling_module() {
    let src = include_str!("domain.rs");
    for needle in [
        "crate::", "super::", "std::io", "std::fs", "std::net", "std::env",
    ] {
        assert!(!src.contains(needle), "domain.rs mentions {needle}");
    }
}
```

It forbids every `crate::` path, the domain's own included, so inside `domain.rs` refer to its
own items by plain name or `self::`. Measured RED with that planted line:
`domain.rs mentions crate::`. It is a text check, so it
misses a path spelled another way (a `use` group, a re-export under another name); split into a
workspace once the rule has to hold under review.

## Common mistakes

| Mistake                                                          | Fix                                                                        |
|------------------------------------------------------------------|----------------------------------------------------------------------------|
| One crate with `domain/` and `adapters/` folders, called layered | A crate per layer; or the single-crate fence test, knowing what it misses  |
| `sqlx::Error`, `axum` or `serde_json::Value` in a port signature | The application's own error and types; map in the adapter                  |
| `#[derive(Serialize, Deserialize)]` on domain types              | A DTO in the adapter crate, converted with `From` / `TryFrom`              |
| `async fn` in a port trait                                       | `fn m(..) -> impl Future<Output = T> + Send`                               |
| `Box<dyn Port>` over an async port, then E0038                   | Generics; or `#[async_trait]` / hand-boxed futures where `dyn` is needed   |
| Config read with `std::env::var` in a use case or adapter        | Read it in `main`, pass values into the adapter constructors               |
| The testing crate as a normal dependency                         | `[dev-dependencies]` only; the allow-list test refuses it                  |
| A wildcard arm when mapping the application error to a status    | Match every variant, so a new one fails to compile where it must be mapped |
| Trusting review to keep `Cargo.toml` clean                       | The `cargo metadata` allow-list test, plus cargo-deny for heavy crates     |

## Non-negotiables in Rust terms

- [ ] One crate per layer (per context); the binary crate is the only one declaring every adapter
- [ ] The allow-list test over `cargo metadata` passes, and was seen RED once with a planted line
- [ ] The domain crate declares no async runtime, serde, database or web crate
- [ ] Ports are traits in the application crate; their signatures name no adapter crate's types
- [ ] Async port methods return `impl Future<Output = T> + Send`; `dyn` only where the port is
      sync, `#[async_trait]` or hand-boxed
- [ ] The transaction type commits by value and rolls back on drop; the outbox row shares it
- [ ] One generic contract suite in a dev-only testing crate, run against every adapter
- [ ] `main.rs` alone reads config and constructs adapters

## See also

`bitranox:coding-clean-architecture` (the method this serves),
`bitranox:coding-rust-data-architecture` (newtypes, `TryFrom`, serde boundaries, error types),
`bitranox:coding-rust-use-modern-libraries` (crate choices),
`bitranox:coding-rust-input-sanitization` (what to validate in the HTTP adapter),
`bitranox:coding-resilience` (retries and timeouts around adapters),
`bitranox:coding-python-clean-architecture` (the same method in Python).
