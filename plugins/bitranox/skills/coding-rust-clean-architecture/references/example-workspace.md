# Example workspace: a ledger in layer crates

Reference page of `bitranox:coding-rust-clean-architecture`, read from its SKILL.md when
generating a new workspace or when a fragment there needs its surroundings. Every file below is
the verbatim text of a workspace that built, passed `cargo test --workspace` (6 tests),
`cargo clippy --workspace --all-targets -- -D warnings`, `cargo fmt --all --check` and
`cargo deny check bans` on cargo 1.95.0 (edition 2024) with axum 0.8.9, sqlx 0.8.6 (sqlite),
tokio 1.54.1, serde 1.0.230, serde_json 1.0.157, thiserror 2.0.21, tower 0.5.3 and anyhow 1.0.105.
The planted violations and mutants that turned each check red are listed in SKILL.md.

The binary serves `POST /transfers` (`LEDGER_DB=memory` or a sqlx SQLite URL such as
`sqlite://ledger.db?mode=rwc`, `LEDGER_ADDR=127.0.0.1:8080`). Idempotency is not part of this
example.

Layout:

```text
Cargo.toml                     workspace: members, [workspace.dependencies]
deny.toml                      cargo-deny: which crates may depend on sqlx and axum
crates/
  ledger-domain/               rules; depends on thiserror only
  ledger-application/          use case + ports (traits); depends on the domain
  ledger-adapter-memory/       ports in memory (dev and tests)
  ledger-adapter-sqlite/       ports with sqlx; outbox in the same transaction
  ledger-adapter-http/         axum handlers, serde DTOs, error -> status mapping
  ledger-testing/              port contract suite; a dev-dependency only
  ledger-app/                  binary: the composition root, plus tests/layering.rs
```

## `Cargo.toml`

```toml
[workspace]
members = ["crates/*"]
resolver = "3"

[workspace.package]
edition = "2024"
version = "0.1.0"
publish = false

[workspace.dependencies]
ledger-domain = { path = "crates/ledger-domain" }
ledger-application = { path = "crates/ledger-application" }
ledger-adapter-memory = { path = "crates/ledger-adapter-memory" }
ledger-adapter-sqlite = { path = "crates/ledger-adapter-sqlite" }
ledger-adapter-http = { path = "crates/ledger-adapter-http" }
ledger-testing = { path = "crates/ledger-testing" }
thiserror = "2"
serde = { version = "1", features = ["derive"] }
serde_json = "1"
tokio = { version = "1", features = ["macros", "rt-multi-thread", "net"] }
sqlx = { version = "0.8", default-features = false, features = ["sqlite", "runtime-tokio"] }
axum = "0.8"
tower = { version = "0.5", features = ["util"] }
anyhow = "1"
```

## `deny.toml`

```toml
[bans]
multiple-versions = "allow"
deny = [
    { crate = "sqlx", wrappers = ["ledger-adapter-sqlite"] },
    { crate = "axum", wrappers = ["ledger-adapter-http", "ledger-app"] },
]
```

## `crates/ledger-domain/Cargo.toml`

```toml
[package]
name = "ledger-domain"
edition.workspace = true
version.workspace = true
publish.workspace = true

[dependencies]
thiserror.workspace = true
```

## `crates/ledger-domain/src/lib.rs`

```rust
//! Pure business rules: no I/O, no async, no framework, no shared mutable state.
use std::fmt;

#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Hash)]
pub struct AccountId(u64);

impl AccountId {
    #[must_use]
    pub const fn new(raw: u64) -> Self {
        Self(raw)
    }
    #[must_use]
    pub const fn get(self) -> u64 {
        self.0
    }
}

impl fmt::Display for AccountId {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{}", self.0)
    }
}

/// Money in integer minor units.
#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
pub struct Cents(u64);

impl Cents {
    #[must_use]
    pub const fn new(raw: u64) -> Self {
        Self(raw)
    }
    #[must_use]
    pub const fn get(self) -> u64 {
        self.0
    }
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Account {
    id: AccountId,
    balance: Cents,
}

impl Account {
    #[must_use]
    pub const fn new(id: AccountId, balance: Cents) -> Self {
        Self { id, balance }
    }
    #[must_use]
    pub const fn id(&self) -> AccountId {
        self.id
    }
    #[must_use]
    pub const fn balance(&self) -> Cents {
        self.balance
    }
}

#[derive(Debug, Clone, PartialEq, Eq, thiserror::Error)]
pub enum DomainError {
    #[error("amount must be positive")]
    ZeroAmount,
    #[error("cannot transfer to the same account")]
    SameAccount,
    #[error("account {account} holds {available} cents, {wanted} wanted")]
    InsufficientFunds {
        account: AccountId,
        available: u64,
        wanted: u64,
    },
    #[error("account {0} would overflow")]
    Overflow(AccountId),
}

/// Move `amount` from `from` to `to`; returns both accounts as they are afterwards.
///
/// # Errors
/// Returns a [`DomainError`] when the transfer breaks a business rule.
pub fn transfer(
    from: &Account,
    to: &Account,
    amount: Cents,
) -> Result<(Account, Account), DomainError> {
    if amount.0 == 0 {
        return Err(DomainError::ZeroAmount);
    }
    if from.id == to.id {
        return Err(DomainError::SameAccount);
    }
    let rest = from
        .balance
        .0
        .checked_sub(amount.0)
        .ok_or(DomainError::InsufficientFunds {
            account: from.id,
            available: from.balance.0,
            wanted: amount.0,
        })?;
    let sum = to
        .balance
        .0
        .checked_add(amount.0)
        .ok_or(DomainError::Overflow(to.id))?;
    Ok((
        Account::new(from.id, Cents(rest)),
        Account::new(to.id, Cents(sum)),
    ))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn transfer_moves_money() {
        let a = Account::new(AccountId::new(1), Cents::new(500));
        let b = Account::new(AccountId::new(2), Cents::new(0));
        let (a, b) = transfer(&a, &b, Cents::new(200)).unwrap();
        assert_eq!((a.balance().get(), b.balance().get()), (300, 200));
    }

    #[test]
    fn transfer_refuses_overdraft() {
        let a = Account::new(AccountId::new(1), Cents::new(5));
        let b = Account::new(AccountId::new(2), Cents::new(0));
        assert!(matches!(
            transfer(&a, &b, Cents::new(6)),
            Err(DomainError::InsufficientFunds { .. })
        ));
    }
}
```

## `crates/ledger-application/Cargo.toml`

```toml
[package]
name = "ledger-application"
edition.workspace = true
version.workspace = true
publish.workspace = true

[dependencies]
ledger-domain.workspace = true
thiserror.workspace = true
```

## `crates/ledger-application/src/lib.rs`

```rust
//! Use cases and the ports they own.
pub mod ports;
mod transfer;

pub use transfer::{TransferCommand, TransferError, TransferFunds};
```

## `crates/ledger-application/src/ports.rs`

```rust
//! Ports: traits the application owns and adapters implement.
use std::error::Error;
use std::future::Future;

use ledger_domain::{Account, AccountId, Cents};

/// Port-level failure. The cause is boxed so no backend type (sqlx, io) appears in a signature.
#[derive(Debug, thiserror::Error)]
#[error("storage backend failed")]
pub struct StoreError(#[source] Box<dyn Error + Send + Sync>);

impl StoreError {
    pub fn backend(cause: impl Into<Box<dyn Error + Send + Sync>>) -> Self {
        Self(cause.into())
    }
}

/// Outbox row, written in the same transaction as the balance change.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct TransferRecorded {
    pub from: AccountId,
    pub to: AccountId,
    pub amount: Cents,
    pub at_unix_ms: u64,
}

/// Opens transactions. Generic use, so its async methods need no boxing.
pub trait UnitOfWork: Send + Sync {
    type Tx: Transaction;
    fn begin(&self) -> impl Future<Output = Result<Self::Tx, StoreError>> + Send;
    fn unpublished(&self)
    -> impl Future<Output = Result<Vec<TransferRecorded>, StoreError>> + Send;
}

/// Transaction-bound repository. Dropping it without `commit` rolls back.
pub trait Transaction: Send {
    fn load(
        &mut self,
        id: AccountId,
    ) -> impl Future<Output = Result<Option<Account>, StoreError>> + Send;
    fn save(&mut self, account: &Account) -> impl Future<Output = Result<(), StoreError>> + Send;
    fn record(
        &mut self,
        event: &TransferRecorded,
    ) -> impl Future<Output = Result<(), StoreError>> + Send;
    fn commit(self) -> impl Future<Output = Result<(), StoreError>> + Send;
}

/// Synchronous port: dyn-compatible, so it can be shared as `Arc<dyn Clock>`.
pub trait Clock: Send + Sync {
    fn now_unix_ms(&self) -> u64;
}
```

## `crates/ledger-application/src/transfer.rs`

```rust
use std::sync::Arc;

use ledger_domain::{AccountId, Cents, DomainError};

use crate::ports::{Clock, StoreError, Transaction, TransferRecorded, UnitOfWork};

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct TransferCommand {
    pub from: AccountId,
    pub to: AccountId,
    pub amount: Cents,
}

#[derive(Debug, thiserror::Error)]
pub enum TransferError {
    #[error("account {0} not found")]
    UnknownAccount(AccountId),
    #[error(transparent)]
    Rejected(#[from] DomainError),
    #[error("storage failed")]
    Store(#[from] StoreError),
}

pub struct TransferFunds<U> {
    uow: U,
    clock: Arc<dyn Clock>,
}

impl<U: UnitOfWork> TransferFunds<U> {
    pub fn new(uow: U, clock: Arc<dyn Clock>) -> Self {
        Self { uow, clock }
    }

    pub fn into_uow(self) -> U {
        self.uow
    }

    /// # Errors
    /// [`TransferError`] when an account is missing, a rule refuses, or storage fails.
    pub async fn execute(&self, cmd: TransferCommand) -> Result<TransferRecorded, TransferError> {
        if cmd.from == cmd.to {
            return Err(DomainError::SameAccount.into());
        }
        let mut tx = self.uow.begin().await?;
        // Lock ordering: load the lower id first, whatever the direction.
        let (low, high) = if cmd.from < cmd.to {
            (cmd.from, cmd.to)
        } else {
            (cmd.to, cmd.from)
        };
        let low_acc = load(&mut tx, low).await?;
        let high_acc = load(&mut tx, high).await?;
        let (from, to) = if low == cmd.from {
            (low_acc, high_acc)
        } else {
            (high_acc, low_acc)
        };
        let (from, to) = ledger_domain::transfer(&from, &to, cmd.amount)?;
        let event = TransferRecorded {
            from: cmd.from,
            to: cmd.to,
            amount: cmd.amount,
            at_unix_ms: self.clock.now_unix_ms(),
        };
        tx.save(&from).await?;
        tx.save(&to).await?;
        tx.record(&event).await?;
        tx.commit().await?;
        Ok(event)
    }
}

async fn load<T: Transaction>(
    tx: &mut T,
    id: AccountId,
) -> Result<ledger_domain::Account, TransferError> {
    tx.load(id).await?.ok_or(TransferError::UnknownAccount(id))
}
```

## `crates/ledger-adapter-memory/Cargo.toml`

```toml
[package]
name = "ledger-adapter-memory"
edition.workspace = true
version.workspace = true
publish.workspace = true

[dependencies]
ledger-domain.workspace = true
ledger-application.workspace = true

[dev-dependencies]
ledger-testing.workspace = true
tokio.workspace = true
```

## `crates/ledger-adapter-memory/src/lib.rs`

```rust
//! In-memory adapter: a test and dev plugin for the application's ports.
use std::collections::BTreeMap;
use std::sync::{Arc, Mutex, PoisonError};

use ledger_application::ports::{StoreError, Transaction, TransferRecorded, UnitOfWork};
use ledger_domain::{Account, AccountId};

#[derive(Debug, Default, Clone)]
struct State {
    accounts: BTreeMap<AccountId, Account>,
    outbox: Vec<TransferRecorded>,
}

#[derive(Debug, Default, Clone)]
pub struct InMemoryUow {
    shared: Arc<Mutex<State>>,
}

/// Works on a copy; `commit` writes it back, drop discards it.
pub struct InMemoryTx {
    shared: Arc<Mutex<State>>,
    work: State,
}

fn snapshot(shared: &Mutex<State>) -> State {
    shared
        .lock()
        .unwrap_or_else(PoisonError::into_inner)
        .clone()
}

impl UnitOfWork for InMemoryUow {
    type Tx = InMemoryTx;

    async fn begin(&self) -> Result<InMemoryTx, StoreError> {
        Ok(InMemoryTx {
            shared: Arc::clone(&self.shared),
            work: snapshot(&self.shared),
        })
    }

    async fn unpublished(&self) -> Result<Vec<TransferRecorded>, StoreError> {
        Ok(snapshot(&self.shared).outbox)
    }
}

impl Transaction for InMemoryTx {
    async fn load(&mut self, id: AccountId) -> Result<Option<Account>, StoreError> {
        Ok(self.work.accounts.get(&id).cloned())
    }

    async fn save(&mut self, account: &Account) -> Result<(), StoreError> {
        self.work.accounts.insert(account.id(), account.clone());
        Ok(())
    }

    async fn record(&mut self, event: &TransferRecorded) -> Result<(), StoreError> {
        self.work.outbox.push(event.clone());
        Ok(())
    }

    async fn commit(self) -> Result<(), StoreError> {
        *self.shared.lock().unwrap_or_else(PoisonError::into_inner) = self.work;
        Ok(())
    }
}
```

## `crates/ledger-adapter-memory/tests/contract.rs`

```rust
use ledger_adapter_memory::InMemoryUow;

#[tokio::test]
async fn in_memory_uow_honours_the_port_contract() {
    ledger_testing::uow_contract(|| async { InMemoryUow::default() }).await;
}
```

## `crates/ledger-adapter-sqlite/Cargo.toml`

```toml
[package]
name = "ledger-adapter-sqlite"
edition.workspace = true
version.workspace = true
publish.workspace = true

[dependencies]
ledger-domain.workspace = true
ledger-application.workspace = true
sqlx.workspace = true

[dev-dependencies]
ledger-testing.workspace = true
tokio.workspace = true
```

## `crates/ledger-adapter-sqlite/src/lib.rs`

```rust
//! SQLite adapter: implements the ports with sqlx; sqlx types never leave this crate.
use ledger_application::ports::{StoreError, Transaction, TransferRecorded, UnitOfWork};
use ledger_domain::{Account, AccountId, Cents};
use sqlx::Sqlite;
use sqlx::sqlite::{SqlitePool, SqlitePoolOptions};

pub struct SqliteUow {
    pool: SqlitePool,
}

pub struct SqliteTx {
    tx: sqlx::Transaction<'static, Sqlite>,
}

impl SqliteUow {
    /// # Errors
    /// [`StoreError`] when the database cannot be opened or migrated.
    pub async fn connect(url: &str, max_connections: u32) -> Result<Self, StoreError> {
        let pool = SqlitePoolOptions::new()
            .max_connections(max_connections)
            .connect(url)
            .await
            .map_err(StoreError::backend)?;
        sqlx::raw_sql(SCHEMA)
            .execute(&pool)
            .await
            .map_err(StoreError::backend)?;
        Ok(Self { pool })
    }
}

const SCHEMA: &str = "
CREATE TABLE IF NOT EXISTS accounts (id INTEGER PRIMARY KEY, cents INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS outbox (seq INTEGER PRIMARY KEY AUTOINCREMENT,
  from_id INTEGER NOT NULL, to_id INTEGER NOT NULL, cents INTEGER NOT NULL, at_ms INTEGER NOT NULL);";

// Row mapping stays private to the adapter: the second fence inside the crate.
fn to_db(raw: u64) -> Result<i64, StoreError> {
    i64::try_from(raw).map_err(StoreError::backend)
}

fn from_db(raw: i64) -> Result<u64, StoreError> {
    u64::try_from(raw).map_err(StoreError::backend)
}

fn event_from_row(
    (from, to, cents, at): (i64, i64, i64, i64),
) -> Result<TransferRecorded, StoreError> {
    Ok(TransferRecorded {
        from: AccountId::new(from_db(from)?),
        to: AccountId::new(from_db(to)?),
        amount: Cents::new(from_db(cents)?),
        at_unix_ms: from_db(at)?,
    })
}

impl UnitOfWork for SqliteUow {
    type Tx = SqliteTx;

    async fn begin(&self) -> Result<SqliteTx, StoreError> {
        let tx = self.pool.begin().await.map_err(StoreError::backend)?;
        Ok(SqliteTx { tx })
    }

    async fn unpublished(&self) -> Result<Vec<TransferRecorded>, StoreError> {
        let rows: Vec<(i64, i64, i64, i64)> =
            sqlx::query_as("SELECT from_id, to_id, cents, at_ms FROM outbox ORDER BY seq")
                .fetch_all(&self.pool)
                .await
                .map_err(StoreError::backend)?;
        rows.into_iter().map(event_from_row).collect()
    }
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

    async fn save(&mut self, account: &Account) -> Result<(), StoreError> {
        sqlx::query("INSERT INTO accounts (id, cents) VALUES (?, ?) ON CONFLICT(id) DO UPDATE SET cents = excluded.cents")
            .bind(to_db(account.id().get())?)
            .bind(to_db(account.balance().get())?)
            .execute(&mut *self.tx)
            .await
            .map_err(StoreError::backend)?;
        Ok(())
    }

    async fn record(&mut self, event: &TransferRecorded) -> Result<(), StoreError> {
        sqlx::query("INSERT INTO outbox (from_id, to_id, cents, at_ms) VALUES (?, ?, ?, ?)")
            .bind(to_db(event.from.get())?)
            .bind(to_db(event.to.get())?)
            .bind(to_db(event.amount.get())?)
            .bind(to_db(event.at_unix_ms)?)
            .execute(&mut *self.tx)
            .await
            .map_err(StoreError::backend)?;
        Ok(())
    }

    async fn commit(self) -> Result<(), StoreError> {
        self.tx.commit().await.map_err(StoreError::backend)
    }
}
```

## `crates/ledger-adapter-sqlite/tests/contract.rs`

```rust
use ledger_adapter_sqlite::SqliteUow;

#[tokio::test]
async fn sqlite_uow_honours_the_port_contract() {
    ledger_testing::uow_contract(|| async {
        SqliteUow::connect("sqlite::memory:", 1)
            .await
            .expect("connect")
    })
    .await;
}
```

## `crates/ledger-adapter-http/Cargo.toml`

```toml
[package]
name = "ledger-adapter-http"
edition.workspace = true
version.workspace = true
publish.workspace = true

[dependencies]
ledger-domain.workspace = true
ledger-application.workspace = true
axum.workspace = true
serde.workspace = true

[dev-dependencies]
ledger-adapter-memory.workspace = true
tokio.workspace = true
tower.workspace = true
serde_json.workspace = true
```

## `crates/ledger-adapter-http/src/lib.rs`

```rust
//! HTTP adapter: serde DTOs and axum handlers. Maps wire <-> application types.
use std::sync::Arc;

use axum::extract::State;
use axum::http::StatusCode;
use axum::routing::post;
use axum::{Json, Router};
use ledger_application::ports::UnitOfWork;
use ledger_application::{TransferCommand, TransferError, TransferFunds};
use ledger_domain::{AccountId, Cents, DomainError};
use serde::{Deserialize, Serialize};

#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
struct TransferRequest {
    from: u64,
    to: u64,
    cents: u64,
}

#[derive(Debug, Serialize)]
struct ErrorBody {
    code: &'static str,
    message: String,
}

impl From<TransferRequest> for TransferCommand {
    fn from(r: TransferRequest) -> Self {
        Self {
            from: AccountId::new(r.from),
            to: AccountId::new(r.to),
            amount: Cents::new(r.cents),
        }
    }
}

fn to_response(err: &TransferError) -> (StatusCode, Json<ErrorBody>) {
    let (status, code) = match err {
        TransferError::UnknownAccount(_) => (StatusCode::NOT_FOUND, "unknown_account"),
        TransferError::Rejected(DomainError::InsufficientFunds { .. }) => {
            (StatusCode::CONFLICT, "insufficient_funds")
        }
        TransferError::Rejected(_) => (StatusCode::UNPROCESSABLE_ENTITY, "rejected"),
        TransferError::Store(_) => (StatusCode::SERVICE_UNAVAILABLE, "storage"),
    };
    (
        status,
        Json(ErrorBody {
            code,
            message: err.to_string(),
        }),
    )
}

async fn transfer<U: UnitOfWork + 'static>(
    State(uc): State<Arc<TransferFunds<U>>>,
    Json(req): Json<TransferRequest>,
) -> Result<StatusCode, (StatusCode, Json<ErrorBody>)> {
    uc.execute(req.into())
        .await
        .map(|_| StatusCode::NO_CONTENT)
        .map_err(|e| to_response(&e))
}

pub fn router<U: UnitOfWork + 'static>(uc: Arc<TransferFunds<U>>) -> Router {
    Router::new()
        .route("/transfers", post(transfer::<U>))
        .with_state(uc)
}
```

## `crates/ledger-adapter-http/tests/http.rs`

```rust
use std::sync::Arc;

use axum::body::Body;
use axum::http::{Request, StatusCode};
use ledger_adapter_memory::InMemoryUow;
use ledger_application::TransferFunds;
use ledger_application::ports::{Clock, Transaction, UnitOfWork};
use ledger_domain::{Account, AccountId, Cents};
use tower::ServiceExt;

struct Zero;
impl Clock for Zero {
    fn now_unix_ms(&self) -> u64 {
        0
    }
}

async fn post(app: axum::Router, body: &str) -> StatusCode {
    let req = Request::post("/transfers")
        .header("content-type", "application/json")
        .body(Body::from(body.to_owned()))
        .unwrap();
    app.oneshot(req).await.unwrap().status()
}

#[tokio::test]
async fn http_maps_outcomes_to_status_codes() {
    let uow = InMemoryUow::default();
    let mut tx = uow.begin().await.unwrap();
    tx.save(&Account::new(AccountId::new(1), Cents::new(50)))
        .await
        .unwrap();
    tx.save(&Account::new(AccountId::new(2), Cents::new(0)))
        .await
        .unwrap();
    tx.commit().await.unwrap();
    let app = ledger_adapter_http::router(Arc::new(TransferFunds::new(uow, Arc::new(Zero))));
    assert_eq!(
        post(app.clone(), r#"{"from":1,"to":2,"cents":20}"#).await,
        StatusCode::NO_CONTENT
    );
    assert_eq!(
        post(app.clone(), r#"{"from":1,"to":2,"cents":99}"#).await,
        StatusCode::CONFLICT
    );
    assert_eq!(
        post(app.clone(), r#"{"from":1,"to":9,"cents":1}"#).await,
        StatusCode::NOT_FOUND
    );
    assert_eq!(
        post(app, r#"{"from":1,"to":2,"cents":1,"x":0}"#).await,
        StatusCode::UNPROCESSABLE_ENTITY
    );
}
```

## `crates/ledger-testing/Cargo.toml`

```toml
[package]
name = "ledger-testing"
edition.workspace = true
version.workspace = true
publish.workspace = true

[dependencies]
ledger-domain.workspace = true
ledger-application.workspace = true
```

## `crates/ledger-testing/src/lib.rs`

```rust
//! Testing API: the port contract every adapter must pass. A dev-dependency only.
use std::future::Future;
use std::sync::Arc;

use ledger_application::ports::{Clock, Transaction, UnitOfWork};
use ledger_application::{TransferCommand, TransferError, TransferFunds};
use ledger_domain::{Account, AccountId, Cents, DomainError};

pub struct FrozenClock(pub u64);

impl Clock for FrozenClock {
    fn now_unix_ms(&self) -> u64 {
        self.0
    }
}

/// Seed accounts through the port itself, committed.
pub async fn seed<U: UnitOfWork>(uow: &U, accounts: &[(u64, u64)]) {
    let mut tx = uow.begin().await.expect("begin");
    for &(id, cents) in accounts {
        tx.save(&Account::new(AccountId::new(id), Cents::new(cents)))
            .await
            .expect("save");
    }
    tx.commit().await.expect("commit");
}

/// Run the whole contract against fresh adapters built by `make`.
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

async fn committed_write_is_visible<U: UnitOfWork>(uow: U) {
    seed(&uow, &[(1, 100)]).await;
    let mut tx = uow.begin().await.expect("begin");
    let got = tx.load(AccountId::new(1)).await.expect("load");
    assert_eq!(got.map(|a| a.balance().get()), Some(100));
}

async fn dropped_transaction_rolls_back<U: UnitOfWork>(uow: U) {
    {
        let mut tx = uow.begin().await.expect("begin");
        tx.save(&Account::new(AccountId::new(7), Cents::new(1)))
            .await
            .expect("save");
    }
    let mut tx = uow.begin().await.expect("begin");
    assert_eq!(tx.load(AccountId::new(7)).await.expect("load"), None);
}

async fn transfer_writes_balances_and_outbox_together<U: UnitOfWork>(uow: U) {
    seed(&uow, &[(1, 100), (2, 0)]).await;
    let uc = TransferFunds::new(uow, Arc::new(FrozenClock(42)));
    let cmd = TransferCommand {
        from: AccountId::new(2),
        to: AccountId::new(1),
        amount: Cents::new(0),
    };
    assert!(matches!(
        uc.execute(cmd).await,
        Err(TransferError::Rejected(DomainError::ZeroAmount))
    ));
    let cmd = TransferCommand {
        from: AccountId::new(1),
        to: AccountId::new(2),
        amount: Cents::new(30),
    };
    let event = uc.execute(cmd).await.expect("transfer");
    assert_eq!(event.at_unix_ms, 42);
    let uow = uc.into_uow();
    assert_eq!(uow.unpublished().await.expect("outbox"), vec![event]);
}

async fn refused_transfer_changes_nothing<U: UnitOfWork>(uow: U) {
    seed(&uow, &[(1, 10), (2, 0)]).await;
    let uc = TransferFunds::new(uow, Arc::new(FrozenClock(1)));
    let cmd = TransferCommand {
        from: AccountId::new(1),
        to: AccountId::new(2),
        amount: Cents::new(11),
    };
    assert!(matches!(
        uc.execute(cmd).await,
        Err(TransferError::Rejected(
            DomainError::InsufficientFunds { .. }
        ))
    ));
    let uow = uc.into_uow();
    assert!(uow.unpublished().await.expect("outbox").is_empty());
    let mut tx = uow.begin().await.expect("begin");
    assert_eq!(
        tx.load(AccountId::new(1))
            .await
            .expect("load")
            .map(|a| a.balance().get()),
        Some(10)
    );
}
```

## `crates/ledger-app/Cargo.toml`

```toml
[package]
name = "ledger-app"
edition.workspace = true
version.workspace = true
publish.workspace = true

[dependencies]
ledger-domain.workspace = true
ledger-application.workspace = true
ledger-adapter-sqlite.workspace = true
ledger-adapter-memory.workspace = true
ledger-adapter-http.workspace = true
tokio.workspace = true
axum.workspace = true
anyhow.workspace = true

[dev-dependencies]
serde_json.workspace = true
```

## `crates/ledger-app/src/main.rs`

```rust
//! Composition root: reads config, builds adapters, wires them to the use case, serves.
use std::sync::Arc;
use std::time::{SystemTime, UNIX_EPOCH};

use ledger_adapter_http::router;
use ledger_adapter_memory::InMemoryUow;
use ledger_adapter_sqlite::SqliteUow;
use ledger_application::TransferFunds;
use ledger_application::ports::{Clock, UnitOfWork};

struct SystemClock;

impl Clock for SystemClock {
    fn now_unix_ms(&self) -> u64 {
        SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .map_or(0, |d| u64::try_from(d.as_millis()).unwrap_or(u64::MAX))
    }
}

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

## `crates/ledger-app/tests/layering.rs`

```rust
//! The dependency rule, checked: each layer crate may declare only the crates listed here.
use std::collections::BTreeSet;
use std::process::Command;

const ALLOWED: &[(&str, &[&str])] = &[
    ("ledger-domain", &["thiserror"]),
    ("ledger-application", &["ledger-domain", "thiserror"]),
    (
        "ledger-adapter-memory",
        &["ledger-domain", "ledger-application"],
    ),
    (
        "ledger-adapter-sqlite",
        &["ledger-domain", "ledger-application", "sqlx"],
    ),
    (
        "ledger-adapter-http",
        &["ledger-domain", "ledger-application", "axum", "serde"],
    ),
    ("ledger-testing", &["ledger-domain", "ledger-application"]),
];

#[test]
fn layer_crates_declare_only_allowed_dependencies() {
    let out = Command::new(env!("CARGO"))
        .args([
            "metadata",
            "--format-version",
            "1",
            "--no-deps",
            "--offline",
        ])
        .output()
        .expect("run cargo metadata");
    assert!(
        out.status.success(),
        "{}",
        String::from_utf8_lossy(&out.stderr)
    );
    let meta: serde_json::Value = serde_json::from_slice(&out.stdout).expect("metadata json");
    let packages = meta["packages"].as_array().expect("packages");
    for (name, allowed) in ALLOWED {
        let pkg = packages
            .iter()
            .find(|p| p["name"] == *name)
            .unwrap_or_else(|| panic!("{name} missing"));
        // kind null = normal, "build" = build-dependency; dev-dependencies are the tests' business.
        let declared: BTreeSet<&str> = pkg["dependencies"]
            .as_array()
            .expect("dependencies")
            .iter()
            .filter(|d| d["kind"].is_null() || d["kind"] == "build")
            .map(|d| d["name"].as_str().expect("name"))
            .collect();
        let allowed: BTreeSet<&str> = allowed.iter().copied().collect();
        let extra: Vec<_> = declared.difference(&allowed).collect();
        assert!(
            extra.is_empty(),
            "{name} declares {extra:?}, outside its layer's allow-list"
        );
    }
}
```
