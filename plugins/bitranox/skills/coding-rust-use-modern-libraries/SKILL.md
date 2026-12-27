---
name: coding-rust-use-modern-libraries
description: Use when choosing or reviewing Rust crates and Cargo dependencies - a heavyweight crate such as image pulled in for one narrow job, an optional heavy dependency every consumer has to build, a Cargo feature and cfg(feature) gating, cargo tree to size a dependency, lazy_static, once_cell or atty still in Cargo.toml, a RUSTSEC advisory marking a crate unmaintained, or forking an upstream crate. Loads alongside bitranox:coding-use-modern-libraries.
---

# Crate choices in Rust

Rust mechanisms for the library rules. The rules every language shares (the minimal library,
opt-in heavy dependencies, forking at the edges) live in `bitranox:coding-use-modern-libraries`:
load it alongside this skill. It ships no scripts.

Every behaviour stated as measured here ran on rustc 1.95.0; the advisories were read from the
RustSec advisory database.

## Dependencies

- **Pick the minimal purpose-specific crate over the heavyweight general one** when you need one
  narrow thing (e.g. `jpeg-encoder` against `image` for JPEG-only encoding - roughly a 40x
  source-size difference when this was written; check the current figures with `cargo tree` plus
  the crate pages rather than trusting a number here). Smaller compile time, binary, and attack
  surface.
- **Feature-gate optional heavy deps** so a lightweight consumer can opt out (`[features]` +
  `#[cfg(feature = "...")]`), rather than pulling a web framework or rich-CLI crate into every
  build.
- **Declare every dependency feature a crate uses in that crate's own `Cargo.toml`.** Cargo builds
  a dependency once, with the union of the features the selected crates ask for. A crate that uses
  a feature it never declared therefore compiles in `cargo check --workspace`, because a sibling
  enables it, and fails alone (measured, E0425). After a dependency change, or
  when code starts to use a feature-gated item, run `cargo check -p <crate>` for each touched
  crate, one call per crate, beside the workspace gate. Read the declaration too: the single-crate
  check also passes when another dependency of that crate enables the feature (measured).
- Forking/extending an upstream crate: keep changes at the edges (new files, additive methods,
  existing extension points) rather than editing core types, to keep the merge-conflict surface
  small.

## std over old crates

| Use                                | Avoid                      | Why                                                                                                |
|------------------------------------|----------------------------|----------------------------------------------------------------------------------------------------|
| `std::sync::LazyLock` / `OnceLock` | `lazy_static`, `once_cell` | in std since Rust 1.80 (`LazyLock`) and 1.70 (`OnceLock`)                                          |
| `std::io::IsTerminal`              | `atty`                     | in std since Rust 1.70; `atty` is unmaintained (RUSTSEC-2024-0375) and unsound (RUSTSEC-2021-0145) |

All three std items compiled and ran on rustc 1.95.0 (measured). A row joins this table only when
the old crate is unmaintained or replaced by std, with the source of that fact in its `Why` cell.

## See also

`bitranox:coding-use-modern-libraries` (the rules these choices serve),
`bitranox:coding-rust-data-architecture` (`thiserror` and `anyhow`, serde at the boundary),
`bitranox:coding-rust-clean-architecture` (`cargo-deny` keeping a crate out of an inner layer).
