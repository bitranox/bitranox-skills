---
name: coding-rust-refactoring
description: Use when restructuring Rust code without changing behaviour - acting on a clippy finding (too_many_arguments, ptr_arg, needless_pass_by_value), running cargo clippy --fix or cargo fix, changing a pub fn signature such as &Vec<u8> to &[u8] in a published crate, moving or renaming an item behind pub use, reordering enum variants or struct fields that derive PartialOrd or Ord, renaming a serde field, merging match arms, reordering let bindings, changing a shared type in one crate of a workspace, or proving with cargo test that a refactor changed nothing. Loads alongside bitranox:coding-refactoring.
---

# Refactoring in Rust

Rust mechanisms for the refactoring rules. When to refactor, keeping refactors apart from
behaviour changes and the proof steps live in `bitranox:coding-refactoring`: load it alongside
this skill. This skill adds what rustc, clippy and cargo prove about a Rust refactor and what they
miss. It ships no scripts.

Every behaviour stated as measured here ran on cargo 1.95.0 and clippy 0.1.95 (serde 1.0.229,
serde_json 1.0.154) on Linux.

## Clippy findings

- **`too_many_arguments` is a default (complexity) lint, limit 7.** Measured: functions with 8 and
  9 parameters warn without any extra lint group, 7 do not. A gate with `-D warnings` that is green
  on a 9-parameter `pub fn` has an `#[allow]` or a raised limit somewhere (`clippy.toml`
  `too-many-arguments-threshold`): find it, report it, and leave it unless the task is about it.
- **`needless_pass_by_value` is pedantic**: it fires only with `-W clippy::pedantic`.
- **`ptr_arg` fires on a `pub fn`.** Measured: `pub fn checksum(data: &Vec<u8>)` warned exactly like
  a private function. The warning is not permission to change a published signature (next section).
- **What `clippy --fix` rewrites.** Measured on the same crate: with the default lints it changed no
  line (`ptr_arg` and `too_many_arguments` carry no automatic fix); with `-W clippy::pedantic` it
  rewrote every `x as u32` from `u8` into `u32::from(x)`. It implies `--all-targets`, refuses a
  dirty tree unless given `--allow-dirty`, and never touches code behind a feature or `cfg` that
  was not built. Commit or stash your own work first and never pass `--allow-dirty`, so the diff
  holds only the fixer's rewrite; review it and commit it apart from hand edits.
- **When the refactor is the task,** "Find the work" in the router's `references/refactoring-job.md`
  holds the commands with targets: clippy `too_many_lines`, `cognitive_complexity` and
  `excessive_nesting` with their `clippy.toml` threshold keys, `lizard`, and `jscpd` for clones.

## A `pub` signature is behaviour

Changing a `pub` item of a published crate is an API change for every downstream caller, even when
the runtime result is identical. Measured, `pub fn checksum(&Vec<u8>)` changed to `&[u8]`, with a
downstream test file of four call shapes:

| Caller                                   | After the change                    |
|------------------------------------------|-------------------------------------|
| `checksum(&v)` with `v: Vec<u8>`         | still compiles                      |
| `let f: fn(&Vec<u8>) -> u32 = checksum;` | E0308 mismatched types              |
| `checksum(&Default::default())`          | E0277 `[u8]: Default` not satisfied |
| `checksum(&(1u8..3).collect())`          | E0277 size of `[u8]` not known      |

So a `pub` signature change waits for the crate's next major version or goes in as a new function
beside the old one (`#[deprecated]` on the old). Prove what callers still compile with a
downstream test file like the one above. `cargo semver-checks` reports API breaks where it is
installed; whether it flags this parameter change was not measured here.

## Moving or renaming an item

- Keep the old path with `pub use new::path::Item;` in the old module, and `#[deprecated]` on a
  renamed function that forwards to the new one, until a major release removes it.
- **A renamed serde field changes the wire key.** Measured: `struct S { user_id: u32 }` serializes
  as `{"user_id":1}`, renamed to `uid` as `{"uid":1}`. Keep the wire name with
  `#[serde(rename = "user_id")]`, or treat the rename as a behaviour change.
- **Code behind a feature or `cfg` is not compiled by default.** Measured: a function under
  `#[cfg(feature = "extra")]` calling a name that no longer exists passed `cargo check` and failed
  only with `--all-features` (E0425). Check every feature combination the crate ships and each
  target platform it supports: `cargo check --all-targets --all-features`, and `--target` per
  platform where `cfg(target_os)` code exists. Run these for a rename or move even when the
  project's gate does not.

## Reordering is not free

- **Derived `PartialOrd`/`Ord` follow declaration order.** Measured: `enum A { Low, High }` gives
  `Low < High` true; declared `{ High, Low }` it is false. A struct deriving `Ord` compares its
  fields in declaration order: `P { a: 1, b: 9 } < P { a: 2, b: 0 }` is true with fields `a, b` and
  false with fields `b, a`. Reordering variants or fields changes every sort, `BTreeMap` order and
  comparison that uses the derive.
- **Locals drop in reverse order of declaration.** Measured: `let _x = D("x"); let _y = D("y");`
  drops `y` then `x`. Swapping two `let` lines, or extracting one into a function, changes when a
  `MutexGuard`, file handle or temporary is released.
- **Merging identical `match` arms with `|`** is safe only when no arm between them can catch the
  same input first (an overlapping pattern or a guard). Pin each arm with a test before merging.

## Proving the refactor changed nothing

- Same tests before and after: `cargo test -- --list > before.txt` on the base and again after,
  then `diff`: only a deleted helper's own tests may be missing (the router's test-edit rule);
  then the full gate (`cargo fmt --check`, `cargo clippy --all-targets -- -D warnings`,
  `cargo test --all-targets --all-features`).
- In a workspace, `cargo build -p foo` is not enough when the change touches a shared or `pub`
  type: build and test the whole workspace (`cargo test --workspace --all-targets`) before
  pushing, or a downstream crate breaks silently.
- What the suite exercises: `cargo llvm-cov` (where installed; it was not installed on the
  measuring host, so its output is not quoted here), or a deliberate mutation of each arm.
- Characterization tests first, in their own commit, passing on the unchanged code; mutate the line
  you will restructure (`mutation_arm.py --mutate ... --cmd "cargo test"`, as the router says) and
  require a red test.
- Old against new: keep the old body as a `#[cfg(test)]` function and assert both agree over every
  input of a small enum domain, or over generated inputs (`proptest`) for a large one.

## Checklist (Rust)

- [ ] No `pub` signature of a published crate changed; or a new item beside a deprecated old one
- [ ] Moved items re-exported with `pub use`; serde wire names kept with `rename`
- [ ] `cargo check --all-targets --all-features` green, and per target where `cfg` code exists
- [ ] No reorder of derived-`Ord` variants or fields, or of `let` bindings holding guards
- [ ] `cargo test -- --list` identical before and after, less a deleted helper's tests; full gate
      green

## See also

`bitranox:coding-refactoring` (the rules these mechanisms serve),
`bitranox:coding-rust-consistency` (two copies that compute the same value differently),
`bitranox:coding-rust-data-architecture` (newtypes, enums, serde boundaries),
`bitranox:coding-rust-use-modern-libraries` (crate choices).
