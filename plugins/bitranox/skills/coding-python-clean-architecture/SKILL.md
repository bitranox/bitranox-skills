---
name: coding-python-clean-architecture
description: Use when structuring Python projects with layered ports-and-adapters architecture - typing.Protocol ports, frozen dataclass entities, Pydantic only at the edges, import-linter layers, independence or forbidden contracts, a UnitOfWork or port bundle, a FastAPI, Django or SQLAlchemy dependency kept out of the domain, a typed facade for an untyped library, async or sync use cases, or deciding where a module belongs across domain, application, adapter and composition packages. Also use when writing or reviewing a Python function by the house rules - keyword-only parameters, no boolean flag arguments, command-query separation, Google-style docstrings with doctests, no bare except, imports at module top, __all__. Loads alongside bitranox:coding-clean-architecture.
---

# Layered Architecture for Python

## Overview

Invoke `bitranox:coding-clean-architecture` as well: it holds the method every language shares -
the layers and the dependency rule, boundaries, the reliability patterns, the testing strategy,
the composition root and the non-negotiables. This skill holds how to do them in Python, under the
same section names.

**Target:** Python >=3.12 for new projects | Typed | Pure domain | Framework-agnostic core |
No compatibility shims

**A project whose `requires-python` is below 3.12 still uses this skill.** No pattern here needs a
3.11 or 3.12 feature. Leave its `requires-python` as it is: raising a floor is a change of its own
with its own release, never a side effect of restructuring. Write only what that floor supports:

- `class Status(str, Enum)`, not `StrEnum` (3.11); read a member's text with `.value`, since
  `f"{Status.OPEN}"` gives `open` on 3.10 and `Status.OPEN` on 3.11 and newer
- `T = TypeVar("T")` with `class Repo(Protocol[T])`, not `class Repo[T](Protocol)` (3.12)
- no `type X = ...` alias or `typing.override` (3.12), no `typing.Self`, `asyncio.TaskGroup` or
  `tomllib` (3.11)

The list names the common cases, not all of them. Check with `pyright --pythonversion <floor>`,
which also reports the rest (`datetime.UTC`, `NotRequired`, `except*`, ...), and run the tests on
the floor's interpreter (`uv run --python <floor> pytest`): pyright does not report
`import tomllib`, which only fails at run time.

## When to Use

- Starting a new Python project that needs long-term maintainability
- Reviewing existing code for architecture violations (imports crossing layers)
- Deciding where a new class/function belongs (domain vs application vs adapter)
- Structuring data flow between external inputs, domain logic, and outputs
- Setting up testing strategy with proper isolation
- Implementing reliability patterns (UoW, outbox, idempotency)
- Refactoring framework-centric code to layered architecture

**When NOT to use:**
- Projects already using a different established architecture

**Single-file scripts and throwaway prototypes stay in this skill** - they route to SCRIPT mode
(see `script-mode.md` and the mode table below), one of the four operating modes. Do not drop the
skill for them.

## Layers & Dependency Rule

```
+------------------------------------------------------------+
|  Composition Root (outermost)                               |
|  compose.py, main entrypoints, framework wiring             |
|  +------------------------------------------------------+  |
|  |  Adapters                                             |  |
|  |  Route handlers, ORM repositories, Pydantic models,   |  |
|  |  message consumers, CLI parsers, HTTP clients          |  |
|  |  +------------------------------------------------+  |  |
|  |  |  Application                                    |  |  |
|  |  |  Use case classes, Protocol ports,               |  |  |
|  |  |  request/response dataclasses                    |  |  |
|  |  |  +------------------------------------------+   |  |  |
|  |  |  |  Domain                                   |   |  |  |
|  |  |  |  @dataclass(frozen=True) entities,         |   |  |  |
|  |  |  |  Value Objects, Domain Services,           |   |  |  |
|  |  |  |  Domain Events                             |   |  |  |
|  |  |  +------------------------------------------+   |  |  |
|  |  +------------------------------------------------+  |  |
|  +------------------------------------------------------+  |
+------------------------------------------------------------+
```

| Layer                | Python                                                                                 |
|----------------------|----------------------------------------------------------------------------------------|
| **Domain**           | `@dataclass(frozen=True, slots=True)` entities and value objects with business methods |
| **Application**      | Use case classes with `execute()` in `application/use_cases/`, `Protocol` ports        |
| **Adapters**         | Pydantic boundary models, ORM repositories, route handlers, HTTP clients               |
| **Composition Root** | `composition/compose.py`: the only module importing every concrete adapter             |

Never pass ORM row structures or Pydantic request models inward -- adapters convert to domain
types at the boundary. The boundary parser is Pydantic at the edge.

## Domain-Centric Project Structure

**Bad** -- framework-centric:
```
src/api/routes/ middleware/ dependencies/ models/ schemas/ crud/
```

**Good** -- domain-centric:
```
src/lending_platform/
  loans/
    domain/         # Loan entity, Money VO, interest rules
    application/
      use_cases/    # create_loan.py, approve_loan.py
      ports/        # loan_repository.py, credit_check.py
    adapters/       # sqlalchemy_loan_repo.py, experian_credit.py
  customers/
    domain/ application/ adapters/
  composition/      # compose.py -- FastAPI only appears here
```

## Design Principles in Python

**Keep the domain immutable.** Use `@dataclass(frozen=True, slots=True)` for entities and value
objects. With `slots=True` the class attribute `Cls.limit` is the slot's descriptor, not the
default, so `value == Cls.limit` is never true and nothing raises: read a default from an instance
or from `dataclasses.fields(Cls)`.

**Use `Protocol` to invert dependencies.** Domain and application layers import only `Protocol`s
and dataclasses; the `Protocol` lives in the inner layer and the outer layer implements it.

**Config is a Pydantic model.** Paths, URLs and hostnames reach adapters as a Pydantic model passed
from the composition root, never as an env var read in the core.

## Code inside a module

The layers decide where code lives; these rules decide how a function inside any layer reads.
The size targets (about 20 lines, nesting at most 2) and the two gates (cyclomatic complexity 10,
ruff `C90`; 5 parameters, ruff `PLR0913`) live in **bitranox:coding-refactoring**
(`references/refactoring-job.md`).

- **Signatures:** beyond one positional argument, make the rest keyword-only (`*,`). No boolean
  flag argument that switches behaviour (ruff `FBT` flags a positional one): split the function or
  pass a strategy.
- **Command-query separation:** a function either returns a value or changes state, not both. A
  name that reads as a question (`get_`, `is_`, `find_`) has no side effect.
- **Names:** classes and modules are nouns, functions are verbs, both in the domain's own words.
- **Types:** pyright strict; write `X | None`, never `Optional[X]`.
- **Imports** sit at module top. A function-local import needs a stated reason (an import cycle,
  an optional or platform-only dependency, a monkeypatch seam), marked
  `# noqa: PLC0415 - <reason>`.
- **Exports:** every module states its public surface with `__all__`.
- **Errors:** no bare `except:` and no `except Exception: pass`. Catch the specific type, keep the
  `try` around the one call that can fail, and re-raise with context
  (`raise NewError(...) from exc`).
- **Subprocess:** `subprocess.run([...], check=True, timeout=...)` with an argument list; never
  `shell=True` with input that came from outside.
- **Docstrings (Google style):** a one-line imperative summary of at most 79 characters ("Return
  the user", not "Returns the user"), then `Args`, `Returns` or `Yields`, `Raises`, `Examples`, in
  that order, without repeating the type hints. A public function's docstring states its
  preconditions, postconditions and every exception it raises. `Examples` holds a doctest showing
  typical use and one edge case, run by `pytest --doctest-modules`.
- **Property and golden tests:** an invariant is tested with Hypothesis (`@given`), a rendered
  output (a report, CLI help, a file format) against a golden file compared byte for byte.
- **Do not fake the operating system to reach another OS's code path.** Monkeypatching
  `sys.platform` or `os.name` runs the Windows branch on Linux with Linux's filesystem and process
  behaviour underneath, so it tests a machine that does not exist. Mark the test for its OS
  (`pytest.mark.skipif(sys.platform != "win32", reason=...)`) and let that OS's CI cell run it.
  The one exception is a pure selection that only reads the value and calls no OS API (a lookup
  table keyed by platform): patch `os.name` there and assert the choice.

## Data Modeling

```
External Input -> Pydantic (validate) -> Dataclass (domain) -> Pydantic (serialize) -> Output
     (raw)         (adapter boundary)     (pure business logic)   (adapter boundary)      (JSON/API)
```

| Use Case            | Type                                  | Notes                                |
|---------------------|---------------------------------------|--------------------------------------|
| Domain entities/VOs | `@dataclass(frozen=True, slots=True)` | Pure, no deps                        |
| Internal DTOs       | `@dataclass`                          | When data already trusted            |
| Boundary validation | Pydantic `BaseModel`                  | Parse untrusted input, coerce types  |
| Serialization       | Pydantic `BaseModel`                  | `.model_dump()`, `.model_validate()` |
| Configuration       | Pydantic `BaseSettings`               | Env var parsing                      |

**Never:** Pass `dict[str, Any]` between modules or layers. Dicts acceptable only when: truly dynamic data, <3 keys, single function scope, no business logic.

**Define types; do not suppress the checker.** When pyright/mypy strict flags your code - often a third-party stub gap, not a real defect - DEFINE the missing types: the real annotation, or a typed facade you write (a `Protocol` plus a `cast`, or a local `.pyi` stub on `stubPath`) so call sites are complete. Never reach first for a per-file `reportX = false`, an `exclude` entry, or a bare `# type: ignore` - they blind the same scope to real errors and rot silently; a narrow, rule-specific `# pyright: ignore[rule]` with a remove-when comment is the last resort. Worked example (rich-click's partially-typed decorators fixed with a module-cast Protocol facade): **bitranox:coding-python-data-architecture**; the language-neutral rule is in **bitranox:coding-data-architecture**.

## Core Patterns

### Ports (Application-owned Protocols)

```python
class PaymentPort(Protocol):
    async def charge(self, customer_id: str, amount: Money) -> str: ...
```

Ports are `Protocol`s in `application/ports/`. Adapters implement them. See `port-contracts.md` for all standard port definitions (UoW, Outbox, IdempotencyStore, IdProvider, Clock).

**Many adapters: inject one port bundle.** When a service reaches more adapter functions than the
two or three a signature carries comfortably (a subprocess runner, file reads, a socket send),
inject ONE `@dataclass(frozen=True, slots=True)` bundle of typed callables instead of N
parameters threaded through the whole call tree. Type each field precisely, with a `Protocol` for
any callable that has defaults or keyword-only arguments. Composition builds the real bundle from
the concrete adapters, which removes every adapter import from the application layer in one move
(the import-linter application -> adapters violation disappears). Store it on the instance
(`self._io`) in a class; pass it as a parameter to free functions. Tests build a fake with a helper
that fills the REAL-adapter defaults and takes per-port overrides, so a test names only the ports
it fakes, and pass it in directly - the default route for every test.

When an entry dispatcher needs a process-wide bundle, define it in one small, low composition
module that the composition root and every module calling the dispatched code import (never in the
root itself: the root imports those modules, so they would import it back, a cycle). A bundle built
at import CAPTURES the adapter references, so patching the adapter module rebinds nothing; that one
module attribute is the deliberate seam for tests that must enter through the dispatcher, and it
stays the same patch point when the modules around it are split.

### Unit of Work

```python
class UnitOfWork(Protocol[D]):
    async def run(self, fn: Callable[[D, RequestContext], Awaitable[T]], *,
                  ctx: RequestContext | None = None, timeout: float | None = None) -> T: ...
```

### Timeouts

`asyncio.wait_for(coro, timeout=)`; propagate `CancelledError`.

## Boundaries

### Plugin Architecture

```python
# Business rules own the interface (port)
class WikiPageRepository(Protocol):
    def find(self, slug: str) -> WikiPage | None: ...
    def save(self, page: WikiPage) -> None: ...

# Adapters are plugins -- each implements the same port
class InMemoryWikiPageRepo: ...     # development/testing plugin
class FileSystemWikiPageRepo: ...   # flat-file plugin
class PostgresWikiPageRepo: ...     # production plugin
```

The boundary sits at the `Protocol`.

| Crossing mode               | Python example                            |
|-----------------------------|-------------------------------------------|
| **Source-level** (monolith) | Standard `import` + `Protocol`            |
| **Deployment component**    | `myapp-domain`, `myapp-adapters-postgres` |
| **Local process**           | FastAPI + Celery on same host             |
| **Service**                 | Separate deployments                      |

The most common partial boundary in Python is the Strategy Pattern: a single `Protocol` with one
concrete implementation.

## I/O Boundary Isolation

**Presenter example:**

```python
@dataclass
class LoanViewModel:
    principal_display: str    # "$1,234.56"
    rate_display: str         # "4.50%"
    is_overdue: bool
    status_label: str         # "Active" | "Defaulted"

class LoanPresenter:
    def present(self, loan: Loan, today: date) -> LoanViewModel:
        return LoanViewModel(
            principal_display=f"${loan.principal.to_decimal():,.2f}",
            rate_display=f"{loan.rate * 100:.2f}%",
            is_overdue=loan.next_due_date < today,
            status_label="Defaulted" if loan.is_defaulted else "Active",
        )
# View just renders the ViewModel -- zero logic, strings/bools only
```

## Folder Layout

```
src/<pkg>/
  <bounded_context>/
    domain/        # entities.py, values.py, events.py, services.py
    application/
      use_cases/
      ports/       # uow.py, outbox.py, idempotency.py, id_provider.py, clock.py, <entity>_repository.py
    adapters/
      memory/      # in-memory implementations
      uow/
    platform/      # config.py, observability.py
  composition/     # compose.py (wiring)
  testing/         # Testing API (NOT deployed to production)
```

Flatten if single small domain; re-introduce `<bounded_context>/` on growth.

**Guardrails:** `domain` imports nothing outside `domain`. `application` imports `domain` and its own `ports`. `adapters` implement `application.ports` and map to/from domain DTOs. Composition wires everything.

Each package directory requires an `__init__.py` (can be empty). Omit only if using implicit namespace packages (PEP 420).

**Enforce boundaries in Python.** Python lacks `package-private`. Use `import-linter` contracts,
`_`-prefixed modules, `__all__` in `__init__.py`, and leading-underscore convention to enforce
boundaries. Cross-context independence is an import-linter `independence` contract (see
`review-checklists.md`).

## Sync vs Async

The examples use `async` throughout. Adapt based on I/O profile:

| Profile                                     | Style                          | Notes                                       |
|---------------------------------------------|--------------------------------|---------------------------------------------|
| Network I/O dominant (APIs, DBs, messaging) | `async`                        | Use `asyncio`, `async def`, `await`         |
| CPU-bound or simple CLI tools               | Sync                           | Drop `async`/`await`; use regular functions |
| Mixed                                       | `async` with `run_in_executor` | Keep domain pure either way                 |

**Domain stays the same regardless:** pure, sync, no I/O. The choice affects application and adapter layers only. Ports can define sync or async methods -- pick one per project and stay consistent.

## Testing API

```python
# testing/api.py -- NOT deployed to production
class TestingAPI:
    def __init__(self, app: Application) -> None:
        self._app = app

    async def seed_user(self, user_id: str, name: str, role: str = "admin") -> User:
        """Bypass registration, create user directly."""
        ...

    def freeze_time(self, at: datetime) -> None:
        """Replace clock port with frozen clock."""
        self._app.clock = FrozenClock(at)

    async def execute_as(self, user_id: str, use_case, input):
        """Execute any use case as any user, bypassing auth."""
        ctx = RequestContext(user_id=user_id, roles=("admin",))
        return await use_case.execute(input, ctx=ctx)
```

```python
# tests/conftest.py
@pytest.fixture
async def api() -> TestingAPI:
    app = create_test_app()  # In-memory adapters, no real infra
    return TestingAPI(app)
```

**Test through behavior, not structure:**
```python
# GOOD: Tests business rules through the Testing API
class TestPlaceOrder:
    async def test_valid_order_succeeds(self, api: TestingAPI):
        await api.seed_user("u1", "Alice")
        order_id = await api.execute_as("u1", api.place_order, PlaceOrderCommand(...))
        assert order_id is not None
```

## Framework Isolation

| Principle                                          | Python application                                                                             |
|----------------------------------------------------|------------------------------------------------------------------------------------------------|
| Keep at arm's length                               | Framework imports only in `adapters/` and `composition/`, never in `domain/` or `application/` |
| Don't derive business objects from framework bases | Entities are plain `@dataclass`, not Django `Model` or SQLAlchemy `Base`                       |
| Use proxies in outer layers                        | Adapter classes wrap framework behavior and implement your ports                               |
| Let only composition root know the framework       | `compose.py` wires FastAPI/Django; it's the dirtiest module -- that's OK                       |

```python
# WRONG: Framework in domain
class Order(DeclarativeBase): ...  # Entity married to SQLAlchemy

# RIGHT: Framework stays in adapters
# domain/entities.py
@dataclass(frozen=True, slots=True)
class Order: ...

# adapters/persistence/models.py
class OrderModel(DeclarativeBase):
    def to_domain(self) -> Order: ...
    @classmethod
    def from_domain(cls, order: Order) -> "OrderModel": ...
```

**Frameworks you must depend on** (stdlib, `typing`, `dataclasses`): that's fine -- but it should be a *decision*, not an accident.

### Typed Facade for Untyped Third-Party Libraries

An untyped or partially-typed dependency makes a strict type checker (pyright `strict`, mypy `--strict`) report errors at its call sites (`reportUnknownMemberType`, "type is partially unknown", `reportUnknownArgumentType`). Do NOT reach for the blunt fix of disabling the rule -- globally, via a per-directory `executionEnvironments` block, or scattered `# type: ignore` / `# pyright: ignore` at every call site. Disabling blinds the checker to real regressions in your OWN code too, and the suppression spreads.

Instead wrap the untyped surface behind a small **typed facade / adapter module** at the boundary: re-export the handful of affected callables through thin wrappers with explicit, fully-known signatures, and confine the single unavoidable `# pyright: ignore` (or `# type: ignore`) to that one file. The rest of the codebase imports the typed wrappers and stays strict-clean; the checker still guards everything else. Same edge-quarantine habit as the rest of Framework Isolation, applied to the type layer.

Keep the facade minimal: wrap only the members the checker flags (import cleanly-typed members directly), and give each wrapper a concrete, fully-known return type -- never an unbound generic that re-introduces "unknown" inference at call sites.

```python
# adapters/cli/typed_click.py -- the ONE file carrying the suppression
import rich_click as click
from collections.abc import Callable
from typing import Any

# Non-generic alias: works both as @option(...) and as a value in a
# shared-options functools.reduce list.
_Decorator = Callable[[Callable[..., Any]], Callable[..., Any]]

def option(*param_decls: str, **attrs: Any) -> _Decorator:
    return click.option(*param_decls, **attrs)  # pyright: ignore[reportUnknownMemberType]

# Call sites import the typed wrapper and stay strict-clean:
#     from .typed_click import option
# Cleanly-typed members stay direct: click.command, click.echo, click.Context, ...
```

Disable the rule only as a genuine last resort -- when the untyped surface is too broad to wrap sensibly (an entire dynamic web framework emitting hundreds of unrelated findings, not a few decorators). Then scope the suppression as narrowly as possible (a single `executionEnvironments` root, never the whole project) and disable only that one rule, never the others.

## Composition Root

```python
# composition/main_prod.py
def create_app() -> Application:
    config = ProdConfig.from_env()
    return Application(uow=PostgresUoW(config.db_url), cache=RedisCache(config.redis_url))

# composition/main_test.py
def create_app() -> Application:
    return Application(uow=InMemoryUoW(), cache=InMemoryCache())

# composition/main_dev.py
def create_app() -> Application:
    return Application(uow=SqliteUoW(":memory:"), cache=InMemoryCache())
```

## Observability & Security

- Thread `trace_id` via `contextvars`
- Centralize config in one module; **never** read `os.environ` outside it

## Non-Negotiables Checklist (Python additions)

- [ ] Dependencies point inward only (enforced via `import-linter`)
- [ ] Boundary validation (Pydantic at edges)
- [ ] UoW generic over typed deps (`UnitOfWork[D]`); no `Mapping[str, Any]` for deps
- [ ] Domain events extend `DomainEvent` base TypedDict

## Operating Modes

| Mode         | Reference                  | Python specifics                                          |
|--------------|----------------------------|-----------------------------------------------------------|
| **GENERATE** | See `canonical-example.md` | Full domain-first project with tests                      |
| **REVIEW**   | See `review-checklists.md` | Violations + PR-ready fix checklist                       |
| **LIBRARY**  | See `library-mode.md`      | Small public API, `py.typed`, deprecation policy, plugins |
| **SCRIPT**   | See `script-mode.md`       | Deliverable is a single file; no `pyproject.toml`         |

## Import Enforcement (pyproject.toml)

Enforce the layers with `import-linter` contracts in `pyproject.toml`: a `layers` contract listed
from the HIGHEST layer down (`composition` first), an `independence` contract across contexts,
and a `forbidden` contract naming the third-party packages the domain must not import, because
`layers` and `independence` see only modules under `root_package`. Prove each contract bites by
planting one violation and watching it go red. The contracts, these traps and the rule for
banning a SUBMODULE of a library are in `import-enforcement.md`; read it before writing or
reviewing a contract.

The last step of the router's Refactoring Path is, in Python: add the `import-linter` contracts
and run them clean.

## Common Mistakes

| Mistake                                 | Fix                                                                                                                                                        |
|-----------------------------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Pydantic models in domain layer         | Pydantic at boundaries only; domain uses `@dataclass(frozen=True, slots=True)`                                                                             |
| Passing `dict[str, Any]` between layers | Define typed dataclasses or Pydantic models at each boundary                                                                                               |
| Reading `os.environ` in core            | Centralize config parsing; inject via composition root                                                                                                     |
| Framework types leaking into ports      | No framework/driver types in ports. Stdlib (`Protocol`, `dataclass`, `TypedDict`) plus your own domain types and DTOs (`Money`, `RequestContext`) are fine |
| A green `lint-imports` taken as proof   | Add a `forbidden` contract for third-party packages; plant one violation and watch it go red                                                               |

## Reference Files

| File                    | Content                                                                                                                         |
|-------------------------|---------------------------------------------------------------------------------------------------------------------------------|
| `port-contracts.md`     | Standard Protocol definitions with full code: UnitOfWork, Outbox, IdempotencyStore, IdProvider, Clock, repository               |
| `canonical-example.md`  | Complete Money Transfer example (domain through composition)                                                                    |
| `library-mode.md`       | Library/SDK development: public API, versioning, plugins, packaging                                                             |
| `script-mode.md`        | Single-file scripts: PEP 723, logical layout. Every CLI: exit codes, `--json` output, broken pipe, click usage errors           |
| `review-checklists.md`  | REVIEW mode checklists: architecture, reliability, boundaries, observability, tests, error handling, imports                    |
| `import-enforcement.md` | import-linter contracts in full: layer order, `forbidden` contracts for third-party packages, submodule bans, vacuous contracts |

Use the Read tool to load the relevant reference file for full detail.

## Glossary (Python terms)

| Term            | Definition                                                          |
|-----------------|---------------------------------------------------------------------|
| **DomainEvent** | Base `TypedDict` all domain events extend (`type`, `v`, `id`, `at`) |
| **Port**        | Core-owned interface, written as a `Protocol`                       |
