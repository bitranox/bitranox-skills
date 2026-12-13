# Import Enforcement (pyproject.toml)

Loaded from `SKILL.md` (Import Enforcement): the `import-linter` contracts that enforce the
layers, and the traps that make a green `lint-imports` run prove less than it seems.

```toml
[tool.importlinter]
root_package = "<pkg>"

[[tool.importlinter.contracts]]
name = "Clean layers"
type = "layers"
# HIGHEST first: a module may import only layers listed BELOW its own
layers = ["<pkg>.composition", "<pkg>.adapters", "<pkg>.application", "<pkg>.domain"]

[[tool.importlinter.contracts]]
name = "No cross-context imports"
type = "independence"
modules = ["<pkg>.orders", "<pkg>.billing", "<pkg>.shipping"]
```

Multi-context: add per-context layering + independence contracts. See `review-checklists.md`.

**A `layers` list runs from the HIGHEST layer to the lowest.** Written domain-first, the contract
forbids every adapter from importing the domain and lets the domain import adapters - the exact
inversion - and `lint-imports` reports correct code as broken
(`<pkg>.adapters is not allowed to import <pkg>.domain`). List `composition` too: nothing may
import it, and a contract that does not list it cannot see an adapter reaching it. A package with
no `composition` subpackage drops that entry: `lint-imports` refuses a layer that does not exist
("Missing layer").

**These contracts are `root_package`-scoped, so a THIRD-PARTY import into the domain is INVISIBLE to
them.** `layers` and `independence` reason only about modules under `root_package`; `myapp.domain`
importing `pydantic`, `sqlalchemy` or `httpx` violates nothing they can see, and `lint-imports`
passes. A green run is therefore NOT evidence that the domain is dependency-free - the check most
people believe they are making is the one it does not make. Add an explicit `forbidden` contract
naming the third-party packages the domain must stay clear of:

```toml
[[tool.importlinter.contracts]]
name = "Domain imports no frameworks"
type = "forbidden"
source_modules = ["<pkg>.domain"]
forbidden_modules = ["pydantic", "sqlalchemy", "httpx", "fastapi"]
```

Note also that an `independence` contract needs 2+ modules to assert anything: listed with a single
module it is vacuous and passes unconditionally. And none of these see a DYNAMIC import
(`importlib.import_module`, a string-keyed plugin registry). Prove any contract bites by injecting a
violation once and watching it go red.

A `forbidden` contract cannot name a SUBMODULE of an external package (import-linter refuses it:
"subpackages of external packages are not valid"). To ban part of a library from the domain, list
the library under `root_packages` beside your own package: its submodules are then internal, so a
`forbidden` contract can name one (`forbidden_modules = ["lib.web"]`) and goes red on a violation
(measured, import-linter 2.17, with a kept control arm). Where the library cannot be listed there,
a rule like "the domain may import only `lib.core` and `lib.*.model`" needs an AST test in the
consuming repo instead. Before banning a library from the domain to keep "own types", check
whether it already has a dependency-free model layer (one its own import-isolation test
enforces): banning it makes each app copy those types and map between them. Measured: such a ban
produced 2-3 identical copies of about 20 types and 3-4 conversion hops per flow, where the
decision had expected one small mapping per object, and it was reversed.
