# Boundaries, packaging and decoupling

The detail behind the "Boundaries, packaging and decoupling" section of
`bitranox:coding-clean-architecture`. Language mechanics are in the companion for the language.

## Boundaries

### Plugin Architecture

The database and UI are *plugins* to the business rules. Core business rules are kept separate from, and independent of, components that are either optional or implemented in many different forms. All dependency arrows point inward.

The boundary sits at the port. Business rules know nothing about which adapter is plugged in:
an in-memory repository for development and tests, a flat-file one, a PostgreSQL one in
production all implement the same port.

### Boundary Crossing Modes

| Mode                        | Mechanism                                 | Cost       |
|-----------------------------|-------------------------------------------|------------|
| **Source-level** (monolith) | Function calls, same process              | Negligible |
| **Deployment component**    | Separate packages or crates, same process | Negligible |
| **Local process**           | Sockets / IPC                             | Moderate   |
| **Service**                 | Network (HTTP/gRPC/messaging)             | High       |

**Recommended approach:** Start at source-level. Push decoupling to where a service *could* be formed, but keep components in the same process. Escalate to deployment-level or service-level only when development, deployment, or operational issues demand it.

At runtime, boundary crossing is just a function call. The trick is managing *source code dependencies* so they always point toward the inner layer. Use a port to invert dependencies when control flow opposes the desired dependency direction.

### Partial Boundaries

Full boundaries are expensive. When the cost is too high, use a partial strategy:

| Strategy               | Inverted?     | When to use                                                                        |
|------------------------|---------------|------------------------------------------------------------------------------------|
| **Skip the Last Step** | Yes           | Full interface design, but keep both sides in same package. Expect to split later. |
| **Strategy Pattern**   | One direction | Single port with one concrete implementation. The most common partial boundary.    |
| **Facade**             | No            | Thin class grouping service calls. Unlikely to ever need full boundary.            |

**When to draw boundaries:** Watch for friction. Implement boundaries at the inflection point where the cost of implementing becomes less than the cost of ignoring. Review boundary decisions as the system evolves.

| Signal                                         | Action                                    |
|------------------------------------------------|-------------------------------------------|
| Two modules change for different reasons/rates | Draw boundary                             |
| You want to swap an implementation             | Draw boundary (introduce a port)          |
| Cross-team ownership                           | Draw boundary (independent deployability) |
| Single developer, no swap foreseeable          | Skip or use partial boundary              |

## Package Organization

Keep packages cohesive and their dependency graph clean:

- **Group by change reason.** Modules that change together belong in the same package. A requirement change should ideally touch only one package.
- **Split to reduce coupling.** If consumers only use a fraction of your package, split it. Don't force dependents to pull in modules they never import. Break fat `common/` packages into focused ones: `common_types`, `common_testing`, `common_infra`.
- **No cycles in import graphs.** Cycles make independent testing and reasoning impossible. Break cycles by introducing a port in the inner layer or extracting shared types into a new package.
- **Stable packages should be abstract.** Packages with many dependents are hard to change -- protect them by making them mostly interfaces and base types. Packages with few dependents can be concrete and change freely.
- **Enforce the boundaries.** Organization without encapsulation is just folder structure, not
  architecture: each companion names the mechanism its language has.

Four packaging approaches from least to most robust:

| Approach                                     | Encapsulation | Recommended?                  |
|----------------------------------------------|---------------|-------------------------------|
| **By Layer** (web/, service/, data/)         | Weak          | No -- prototype only          |
| **By Feature** (orders/, billing/)           | Moderate      | Small projects                |
| **Ports & Adapters** (domain/, adapters/)    | Strong        | **Default choice**            |
| **By Component** (single facade per feature) | Best          | Monolith-to-microservice path |

## Cross-Bounded-Context Communication

Bounded contexts must not share domain internals. Choose one integration style per boundary:

| Style                     | When                                        | Mechanism                                                   |
|---------------------------|---------------------------------------------|-------------------------------------------------------------|
| **Domain Events**         | Eventual consistency acceptable             | Outbox -> message broker -> consumer adapter                |
| **Application Service**   | Synchronous query needed                    | Context A's adapter calls Context B's use case via port     |
| **Shared Kernel**         | Tight coupling justified (e.g., `Money` VO) | Shared `kernel/` package; both contexts depend inward on it |
| **Anti-Corruption Layer** | Integrating legacy/external systems         | Adapter translates external model to local domain model     |

**Rules:**
- Never import directly between `context_a.domain` and `context_b.domain`
- Shared kernel must be minimal and change-controlled
- Event contracts are owned by the publisher; consumers maintain their own projections
- Enforce context independence mechanically, with the same tool that enforces the layers

## Independence & Decoupling

### Decoupling Layers (horizontal)

Separate things that change for different reasons: UI concerns change independently from business rules, which change independently from persistence details.

### Decoupling Use Cases (vertical)

Use cases are **narrow vertical slices** through all layers. Each use case changes at a different rate, for different reasons. Keep them separate: one module per use case.

### Decoupling Modes

| Mode                        | Communication                   | When to escalate                           |
|-----------------------------|---------------------------------|--------------------------------------------|
| **Source-level** (monolith) | Direct calls                    | Default starting point                     |
| **Deployment-level**        | Same process, separate packages | When teams need independent release cycles |
| **Service-level**           | Network calls                   | When operational scaling demands it        |

Start source-level. A good architecture allows sliding up *and back down* this spectrum without rewriting.

### True vs Accidental Duplication

| Type           | Definition                                                 | Action                                |
|----------------|------------------------------------------------------------|---------------------------------------|
| **True**       | Every change to one requires the same change to the other  | Eliminate -- extract shared code      |
| **Accidental** | Code looks similar *now* but evolves along different paths | **Do not unify** -- they will diverge |

**Common traps:** Two use cases with similar DTOs (accidental -- each serves different actors). A DB record that looks like a view model (accidental -- keep layers decoupled). Two contexts with similar `User` types (accidental -- will evolve independently). **Rule:** When separating use cases or layers, similar code is usually accidental duplication. Verify before unifying.

## Deployment vs Architecture

Architecture is defined by boundaries and dependencies, not by process boundaries. Microservices are a **deployment choice**, not an architectural choice.

| Fallacy                                   | Reality                                                                |
|-------------------------------------------|------------------------------------------------------------------------|
| "Services are decoupled"                  | Still strongly coupled by shared data structures                       |
| "Services enable independent development" | Only if internal architecture is clean; monoliths can achieve the same |
| "Adding a new feature is easy"            | Cross-cutting features require coordinated changes across all services |

**Rule:** Start monolith with clean internal boundaries. Extract services only when you have a proven need for independent deployment. A well-structured monolith is architecturally superior to poorly structured microservices.

## Details (What Is NOT Architecture)

| Detail         | Why it's not architecture                                | Implication                                                      |
|----------------|----------------------------------------------------------|------------------------------------------------------------------|
| **Database**   | Just a mechanism to move data between disk and RAM       | Repository ports return domain types, never ORM models           |
| **Web / UI**   | An I/O device -- one of many delivery mechanisms         | Route handlers are thin adapters; no business logic in routes    |
| **Frameworks** | Tools for someone else's problems, not your architecture | Use in adapters/composition only; domain/application import none |

**Key distinction:** The *data* is architecturally significant. The *database* is not.

## Glossary

| Term                    | Definition                                                                                  |
|-------------------------|---------------------------------------------------------------------------------------------|
| **Adapter**             | Concrete implementation of a port (transport/persistence/messaging); a plugin to the core   |
| **Application Layer**   | Use cases + port contracts (no framework types)                                             |
| **Boundary**            | A line separating software elements; restricts knowledge between sides                      |
| **Composition Root**    | Process bootstrap wiring adapters to ports; the outermost wiring point                      |
| **Domain**              | Pure business logic (entities, value objects, domain services); the most stable layer       |
| **Outbox**              | Transactional event persistence for reliable publish-after-commit                           |
| **Partial Boundary**    | Lightweight boundary (strategy, facade) when full separation is too expensive               |
| **Plugin Architecture** | External details (DB, UI) are plugins to business rules via ports                           |
| **Port**                | Core-owned interface expressing an external dependency                                      |
| **Testing API**         | Test-only API with superpowers (seed, freeze time, bypass auth) hiding production structure |
| **UoW**                 | Port scoping a transaction, yielding tx-bound adapters to a work function                   |
