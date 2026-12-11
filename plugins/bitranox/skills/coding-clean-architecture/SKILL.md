---
name: coding-clean-architecture
description: Use when structuring a project or service in any language into layers (domain, application, adapters, composition root) or ports and adapters / hexagonal architecture, deciding where a piece of code belongs, reviewing imports or dependencies that point from an inner layer outward, keeping a web framework, ORM or database out of the business logic, drawing a boundary between bounded contexts, deciding which layer owns retries, transactions, an outbox or idempotency, or refactoring a framework-centric layout into layers. Routes Python to coding-python-clean-architecture, Rust to coding-rust-clean-architecture and Bash to coding-bash-clean-architecture.
---

# Clean Architecture (any language)

## Overview

Framework-agnostic architecture optimized for **change**, **testability**, and **clear boundaries**.
Inner layers never depend on outer layers. The domain stays pure.

**Primary goal:** Keep the cost of change low over the lifetime of the system. Business logic
should be easy to understand, test, and evolve independently of infrastructure choices.

This skill holds the method every language shares. How to express it - the interface mechanism,
the folder or crate layout, the tool that enforces the dependency rule - is in the companion for
the language; see "Route by language".

## Route by language

Invoke the companion for the language as well; it holds that language's part only.

| Language | Companion                                   | A port is                            | The dependency rule is enforced by                       |
|----------|---------------------------------------------|--------------------------------------|----------------------------------------------------------|
| Python   | `bitranox:coding-python-clean-architecture` | a `typing.Protocol`                  | `import-linter` contracts                                |
| Rust     | `bitranox:coding-rust-clean-architecture`   | a trait owned by the application     | the Cargo dependency graph between the layer crates      |
| Bash     | `bitranox:coding-bash-clean-architecture`   | a documented function-name parameter | review: no external command in a domain or core function |

**Any other language** (Go, TypeScript, Java, C#, ...) has no companion: map each part by its role.
The port is the language's interface or abstract type, declared in the inner layer that uses it.
The enforcement is whatever makes an outward dependency fail a build or a check: one build
module or project per layer whose declared dependencies leave out the outer layers, or a test or
linter that reads the import graph and fails on an outward edge. A visibility rule that only
limits who may import a package from OUTSIDE its tree does not stop the domain importing an
adapter beside it. Prove whichever check you use by planting one violation and watching it go
red, then remove it.

**Capability check (REVIEW / judgment).** Spotting architecture/layer violations and the
true-vs-accidental-duplication call is capability-sensitive - a weaker model misjudges it. Run REVIEW
mode on a pinned `opus` subagent at effort `medium` (review dispatch, see
bitranox:process-agents-subagent-driven-development "Review dispatches"); pin both per
dispatch, never inherit the session model. If you keep it inline and the session is on a lesser tier,
offer switch-model-or-continue.

## Layers & Dependency Rule

**Inner layers never import from outer layers.** Source code dependencies point inward only, toward more stable and abstract code.

Inner layers change less frequently and for more important reasons. Outer layers (I/O, formatting, frameworks) are plugins to the inner layers.

```
+------------------------------------------------------------+
|  Composition Root (outermost)                               |
|  main entrypoints, framework wiring                         |
|  +------------------------------------------------------+  |
|  |  Adapters                                             |  |
|  |  Route handlers, database repositories, boundary      |  |
|  |  parsers, message consumers, CLI parsers, HTTP clients|  |
|  |  +------------------------------------------------+  |  |
|  |  |  Application                                    |  |  |
|  |  |  Use cases, ports (interfaces),                  |  |  |
|  |  |  request/response types                          |  |  |
|  |  |  +------------------------------------------+   |  |  |
|  |  |  |  Domain                                   |   |  |  |
|  |  |  |  Immutable entities, Value Objects,        |   |  |  |
|  |  |  |  Domain Services, Domain Events            |   |  |  |
|  |  |  +------------------------------------------+   |  |  |
|  |  +------------------------------------------------+  |  |
|  +------------------------------------------------------+  |
+------------------------------------------------------------+
```

You may need more or fewer layers depending on complexity. The dependency rule always applies: dependencies point inward, abstraction increases inward.

| Layer                | Contains                                 | Rules                                                                       |
|----------------------|------------------------------------------|-----------------------------------------------------------------------------|
| **Domain**           | Entities, Value Objects, Domain Services | Pure, sync, no I/O, no logs, no frameworks                                  |
| **Application**      | Use Cases, Ports (interfaces), DTOs      | Orchestrates domain + ports; no framework types                             |
| **Adapters**         | Transport, Persistence, Messaging        | Implements ports; maps DTOs <-> external formats                            |
| **Composition Root** | Wiring                                   | Binds adapters to ports per process; the only place that imports everything |

### Data Crossing Boundaries

Data passed across a boundary must always be in the form most convenient for the **inner** layer. Never pass ORM row structures or framework request models inward -- adapters convert to domain types at the boundary.

### Bounded and Sanitized Inputs at the Boundary

Adapters/edges are the only place external data enters, so two rules are enforced there:

> Full per-sink escaping rules (SQL parametrization, HTML/XSS, shell, path traversal, deserialization)
> and the boundary-vs-internal-libs scope live in `bitranox:coding-input-sanitization`. Sanitize at the
> app/facing-API edge, NOT in the libraries between boundaries.

- **Sanitize and bound every external input.** Validate type and shape, enforce length limits
  (guard overflow/underflow), and handle arbitrary bytes/characters safely - non-ASCII, emoji,
  CJK, control characters, and binary data are rejected, normalized, or escaped, never trusted
  raw. The boundary parser owns this, and it is covered by tests with adversarial and edge
  inputs.
- **Keep memory bounded on large or unbounded data.** When an adapter reads big files, huge
  database result sets, or huge log files, stream/iterate/chunk/paginate - never load the whole
  thing into memory or accumulate an unbounded collection. Ports expose iterators/pagination, not
  fully-materialized lists. Materialize only when the dataset is provably and safely bounded.
  Decide this at design time, beside the layering: a use case over caller-sized input takes and
  yields an iterable and holds one item at a time, so peak memory does not grow with the input.
- **Never trust structured input.** Structured data crossing the boundary (a dict, JSON, an
  API/IPC payload, a deserialized object) is parsed into a typed model at the edge, then into a
  domain type - never consumed raw on the assumption its keys, types, or shape are correct.
  Exception: only where the user has deliberately chosen to skip the check. How to type data
  end to end is in `bitranox:coding-data-architecture`.

### Domain vs Use Cases

|                  | Domain                                         | Use Cases                                                          |
|------------------|------------------------------------------------|--------------------------------------------------------------------|
| **Scope**        | Core business rules (exist without automation) | Application-specific workflows (exist because system is automated) |
| **Change rate**  | Slowest                                        | Faster (new features, workflow changes)                            |
| **Dependencies** | Know nothing about use cases                   | Depend on domain, never the reverse                                |

Use case request/response models must be **independent** -- no framework types, no entity references, no knowledge of delivery mechanism.

## Domain-Centric Project Structure

Your top-level directory structure should tell readers about the **system**, not the **framework**. When new developers look at the project, their first impression should be "This is a lending platform" -- not "This is a FastAPI app."

| Question                                                    | Good answer                               |
|-------------------------------------------------------------|-------------------------------------------|
| Can you tell what the system *does* from top-level folders? | Yes -- bounded contexts visible           |
| Can you tell what *framework* is used?                      | No -- hidden in adapters/composition      |
| Can you unit-test all use cases without any framework?      | Yes -- plain data types + port interfaces |
| Could you swap the delivery mechanism (web -> CLI)?         | Yes -- add adapter, zero core changes     |

## Design Principles

**One actor per module.** Each use case serves one stakeholder group. If two different teams need changes to the same module, split it. Use a Facade if callers need a single entry point.

**Extend by adding, not by modifying.** New behavior should mean new adapters implementing existing ports, not editing use cases. New output format? New adapter -- zero changes to the use case.

**Honor port contracts.** All adapters implementing a port must satisfy the same behavioral contract. Verify via **contract tests** -- a single parameterized test suite run against every adapter implementation (in-memory, PostgreSQL, Redis). If any adapter needs special handling, the port contract is wrong.

**Keep ports narrow.** A `UserRepository` port with `find`, `save`, `delete`, `search`, `bulk_import`, `export_csv` serves too many consumers. Split into focused ports: `UserReader`, `UserWriter`. Each use case depends only on the port slice it needs.

**Depend on abstractions for volatile code.** Domain and application layers depend only on port interfaces and plain data types. Stable things (the standard library, well-established libraries) are fine to depend on directly. The composition root is the only place that imports concrete adapter classes.

**No concrete paths, URLs, or hostnames in the domain.** Filesystem paths, endpoint URLs, hostnames, and external-service strings live ONLY in config passed from the composition root into adapters. The domain/application layers never read an env var or hardcode a path. This is testable: a unit test that instantiates an adapter with explicit values and reads NO env var proves the layer is pure -- if a test needs an env var or a real path constant, a config value leaked into the wrong layer.

**Keep the domain immutable.** Entities and value objects are immutable values. Push mutable state to adapters where it belongs, protected by the Unit of Work pattern. This is not a preference: "no mutable state in the domain" is a non-negotiable below.

**Invert dependencies with a port.** When the natural direction of a function call opposes the desired dependency direction, introduce an interface in the inner layer and implement it in the outer layer. This is what makes the dependency rule possible.

## Engineering practices around the layers

- **Add an extension point only with two real variants.** A strategy, plugin hook or registry
  that chooses between implementations earns its place when two exist or one is scheduled; with
  one, write the concrete code and extract the seam when the second arrives. A port that keeps an
  outer dependency (a provider SDK, a database) out of the inner layers is not such a choice: the
  dependency rule requires it, and its in-memory test adapter is the second implementation.
- **State the assumptions and the alternative you rejected.** A design or refactor proposal names
  what it assumes about missing context and the option it turned down, with the reason.
- **A deliberate violation is recorded.** A layer rule broken on purpose (a framework constraint,
  a measured performance need) gets a comment or decision-log entry naming the rule, the reason
  and a date to review it; an unrecorded violation is a defect.
- **Keep ports narrow by count too:** a port past about seven methods serves several clients and
  splits.
- **Time is timezone-aware UTC** in the domain and in storage; local time appears only where a
  person reads it.
- **Contract and schema changes are reversible.** A schema migration ships with its down step and
  a test that runs both; a change to a public contract (API, CLI output, file format) ships with a
  rollback or migration note.
- **A risky production change sits behind a switch:** behind a feature flag or kill switch, with
  the monitoring that would show the harm and a rollback that takes minutes.
- **Least privilege and data minimisation:** each adapter gets the narrowest credential that
  works; data is encrypted in transit and at rest; personal data is kept only as long as a stated
  purpose needs it.
- **A cache states its invalidation rule** next to the cache, before it ships.
- **Review output is actionable.** Each finding carries a severity (Blocker, High, Medium, Low),
  the principle it breaks and `file:line` evidence; each fix step is at most a day of work,
  independently safe, with its test, its risk and how to undo it. Flag a type switch (an
  `isinstance` chain, a `match` on a type tag) that a new variant would extend, and a visibility
  widened (a private name made public) without a caller that needs it.

## Core Patterns

### Ports (application-owned interfaces)

Ports are interfaces in the application layer. Adapters implement them. The business rules own
the interface; adapters are **plugins**.

### Unit of Work

- Runs callable inside transaction scope
- Supplies transaction-bound repos/adapters
- Never pass raw connections/locks into core

### Reliability Patterns

| Pattern           | Rule                                                                           |
|-------------------|--------------------------------------------------------------------------------|
| **Lock ordering** | Sort IDs before acquiring locks (prevents deadlocks)                           |
| **Outbox**        | Persist events within same transaction; publish after commit                   |
| **Idempotency**   | `run_once(key, fn)` with uniqueness guard                                      |
| **Timeouts**      | Bound every wait on an external resource; let cancellation propagate, unmasked |

For resilience/self-healing at the adapter boundary (retry+backoff, health-check/evict/replace,
circuit breaker, graceful degradation), see `bitranox:coding-resilience`.

## Non-Negotiables Checklist

- [ ] Dependencies point inward only, enforced by a check that fails the build
- [ ] Domain pure (no I/O, logs, frameworks, mutable state)
- [ ] No concrete paths, URLs, hostnames, or env-var reads in domain/application (config passed in from the composition root)
- [ ] Use cases free of framework/driver types
- [ ] Request/response DTOs independent of entities and framework types
- [ ] UoW binds transaction-scoped repos
- [ ] Deterministic lock ordering for multi-aggregate ops
- [ ] Outbox + Idempotency implemented
- [ ] Boundary validation (a typed parser at the edges)
- [ ] Boundary input sanitized and length-bounded (types, encoding; non-ASCII/emoji/CJK/binary handled safely) and tested
- [ ] Large/unbounded reads (big files, huge DB results, huge logs) stream/paginate; no full materialization unless provably bounded
- [ ] Money as integer minor units (cents)
- [ ] Observability hooks at boundaries (`trace_id` threaded through each request)
- [ ] In-memory unit tests + contract test outline
- [ ] Top-level folders reveal the domain, not the framework
- [ ] Testing API with superpowers (seed, freeze time, bypass auth)
- [ ] No framework base classes in domain entities
- [ ] Package dependency graph is acyclic

Each companion adds the items its language needs.

## Boundaries, packaging and decoupling

These live in `references/boundaries-and-decoupling.md`; use the Read tool to load it when the task
draws or reviews a boundary, splits packages, connects bounded contexts, decides between a monolith
and services, or needs a term defined. It holds:

- **Boundaries:** the plugin architecture, the four boundary crossing modes (source-level,
  deployment component, local process, service) and when to escalate, partial boundaries (skip the
  last step, strategy, facade) and the signals for drawing one.
- **Package Organization:** group by change reason, no import cycles, stable packages abstract,
  and the four packaging approaches.
- **Cross-Bounded-Context Communication:** domain events, application service, shared kernel,
  anti-corruption layer; never import one context's domain from another.
- **Independence & Decoupling:** horizontal and vertical decoupling, decoupling modes, and true
  versus accidental duplication (verify before unifying).
- **Deployment vs Architecture** and **Details (What Is NOT Architecture):** microservices are a
  deployment choice; the database, the web and frameworks are details.
- **Glossary.**

## I/O Boundary Isolation

Split behaviors that are **hard to test** from behaviors that are **easy to test** into two modules. The I/O-facing module contains hard-to-test behavior stripped to its barest essence; the logic module contains all extracted testable logic.

| Boundary              | I/O Side (thin)                      | Logic Side (testable)          |
|-----------------------|--------------------------------------|--------------------------------|
| **UI**                | View (template/renderer)             | Presenter (formats View Model) |
| **Database**          | Repository adapter (SQL/ORM)         | Use case + repository port     |
| **External services** | HTTP client adapter                  | Use case + service port        |
| **Message queues**    | Consumer adapter (deserialize + ack) | Use case + event handler       |

A presenter turns domain values into a view model of display strings and booleans; the view
just renders it, with zero logic.

**Principle:** At every architectural boundary, look for the opportunity to isolate I/O. Extract testable behavior into a module that works with simple data structures and port interfaces.

## Error Handling

| Layer               | Style                                                                                       |
|---------------------|---------------------------------------------------------------------------------------------|
| Domain/Application  | Raise (or return) domain errors                                                             |
| Adapters/Boundaries | Catch -> map to result envelope `{"ok": False, "error": {"code": "...", "message": "..."}}` |
| Transport           | Map -> HTTP status / exit codes                                                             |

**Never** let raw exceptions leak to external consumers.

## Testing Strategy

| Type            | Purpose                                                     |
|-----------------|-------------------------------------------------------------|
| **Unit**        | Domain + use cases with in-memory adapters                  |
| **Contract**    | Same suite against all port implementations (parameterized) |
| **Integration** | Real infra via composition root                             |
| **E2E**         | Public surface (HTTP/CLI)                                   |

Contract tests are complemented by a property-based test for an invariant, a golden file for a
rendered output.

### The Test Boundary

Tests sit in the outermost layer -- nothing depends on them, but they depend inward. Tests that mirror production structure 1:1 (test class per production class) are structurally coupled and fragile. Refactoring production code breaks hundreds of tests.

**Solution:** Test through a **Testing API** -- a dedicated API that hides the structure of the application from tests.

### Testing API

The Testing API has **superpowers**: seed data directly, freeze time, bypass auth, force testable states. It is a superset of the application's use cases. Tests exercise business rules through it, by behavior, not by structure.

Keep the Testing API and its fakes/builders in a separate `testing/` package that is never included in production builds.

## Framework Isolation

### Keep Frameworks at the Edge

Frameworks want deep integration. Protect your core by keeping them in outer layers only.

| Risk                     | Description                                                             |
|--------------------------|-------------------------------------------------------------------------|
| Architecture pollution   | Framework asks you to inherit base classes into your entities/use cases |
| Outgrowing the framework | As your product matures, the framework's design fights you              |
| Evolution divergence     | Framework deprecates features you depend on                             |
| Lock-in                  | A better alternative appears, but you're stuck                          |

### The Solution: Constrain Framework Imports

| Principle                                          | Meaning                                                                         |
|----------------------------------------------------|---------------------------------------------------------------------------------|
| Keep at arm's length                               | Framework imports only in adapters and the composition root, never in the core  |
| Don't derive business objects from framework bases | Entities are plain types, never an ORM model or a framework base class          |
| Use proxies in outer layers                        | Adapter types wrap framework behavior and implement your ports                  |
| Let only composition root know the framework       | The composition root wires the framework; it's the dirtiest module -- that's OK |

**Frameworks you must depend on** (the standard library, its typing and data facilities): that's fine -- but it should be a *decision*, not an accident.

## Composition Root

The composition root is the outermost wiring point. Nothing depends on it -- it depends on everything.

**Responsibilities:** Create factories/strategies, wire concrete adapters to abstract ports, hand control to the application.

You can have multiple composition roots for different environments: production wires the real
database and cache adapters, tests wire in-memory ones, development an embedded database.

**The composition root is deliberately dirty.** It imports every concrete class so the rest of the system stays abstract. Keep it thin: parse config, construct, wire, start. No business logic.

## Observability & Security

- **Structured logging** at adapter boundaries; thread a `trace_id` through each request
- **Health** (`/health`) and **readiness** (`/ready`) checks when transport exists
- **RED metrics** (Rate, Errors, Duration) per use case/adapter
- Centralize config in one module; **never** read the environment outside it
- AuthN/Z in adapters; pass a `RequestContext` (claims/roles) to use cases
- PII/PHI boundary mappers **redact by default**

## Operating Modes

| Mode         | Output                                       |
|--------------|----------------------------------------------|
| **GENERATE** | Full domain-first project with tests         |
| **REVIEW**   | Violations + PR-ready fix checklist          |
| **LIBRARY**  | Small public API, versioning policy, plugins |
| **SCRIPT**   | Single file with logical layer sections      |

Each companion holds the worked example and checklists for its language.

### Selecting a Mode

The agent selects the mode based on context:

| Signal                                         | Mode     |
|------------------------------------------------|----------|
| "Create a new project/service/feature"         | GENERATE |
| "Review this code for architecture violations" | REVIEW   |
| "Build a reusable library/SDK/package"         | LIBRARY  |
| Deliverable is a single file; no project setup | SCRIPT   |

If ambiguous, ask the user. A project may use multiple modes over its lifecycle (GENERATE initially, REVIEW on changes, LIBRARY if extracted).

## Refactoring Path (framework-centric -> layered architecture)

1. Extract domain to its own module or package
2. Move orchestration to use cases in the application layer
3. Define ports (interfaces) for external needs
4. Wrap framework/infra as adapters
5. Add composition root and wire
6. Write contract tests for ports/adapters
7. Route handlers to use cases
8. Remove direct framework/ORM calls from core
9. Add the check that enforces the inward-only dependency rule and run it clean - the checklist
   calls that rule non-negotiable

## Common Mistakes

| Mistake                                  | Fix                                                                                         |
|------------------------------------------|---------------------------------------------------------------------------------------------|
| Importing ORM models in domain           | Domain uses plain types; adapters map to/from ORM                                           |
| Use case returns framework response      | Use case returns DTO; adapter maps to HTTP/CLI response                                     |
| Raw DB connections in use cases          | Use UoW pattern; use case receives transaction-bound repos                                  |
| Logging in domain entities               | Domain stays pure; observability hooks at adapter boundaries                                |
| Reading the environment in core          | Centralize config parsing; inject via composition root                                      |
| Framework types leaking into ports       | No framework/driver types in ports; your own domain types and DTOs are fine                 |
| Unifying accidentally similar DTOs       | Each use case gets its own request/response -- they serve different actors and will diverge |
| Passing entities across boundaries       | Use separate DTOs; entities and view models change for different reasons                    |
| Folder structure reveals framework       | Organize by bounded context, not by framework convention                                    |
| Starting with microservices              | Start monolith with clean boundaries; extract services when proven need exists              |
| Tests structurally coupled to production | Test through a Testing API that hides internal structure                                    |
| Premature boundary elimination           | Verify duplication is real before unifying; similar code often serves different actors      |
| Trusting an enforcement check unproven   | Plant one violation and watch the check go red before relying on a green run                |

