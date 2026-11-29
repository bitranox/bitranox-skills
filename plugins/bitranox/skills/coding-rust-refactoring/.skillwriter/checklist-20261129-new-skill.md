# checklist - new skill: coding-rust-refactoring

Rust mechanisms for the refactoring rules: clippy lint groups and `--fix`, `pub` signatures of a
published crate, moves behind `pub use`, serde wire names, `cfg`-gated code, derive and drop
order, cargo proof commands.

Decisions: d-20261129-484ae1b4, d-20261129-59099026, d-20261129-68491e31

## RED

- [x] Baseline shared with the router: opus knew the `&Vec` to `&[u8]` caller breaks and drop
      order from memory and marked them unverified; haiku called `too_many_arguments` pedantic.

## GREEN

- [x] Every stated behaviour ran first in two scratch crates (cargo 1.95.0, clippy 0.1.95, serde
      1.0.229, serde_json 1.0.154, Linux): lint groups (8 and 9 parameters warn by default, 7 not;
      `needless_pass_by_value` only pedantic; `ptr_arg` on a `pub fn`); `clippy --fix` changed no
      line by default and rewrote casts under pedantic; four downstream call shapes against
      `&[u8]` (3 failed); serde rename; a `cfg(feature)` call passing `cargo check` and failing
      with `--all-features`; derived `Ord` on reordered variants and fields; drop order.
- [x] Retrieval probes, two rounds, opus and haiku (4 cells): round two 0 NONE answers.

## REFACTOR

- [x] Closed: what to do after finding the `#[allow]` (report, leave it); never `--allow-dirty`;
      a coverage command (`cargo llvm-cov`, marked not measured: not installed on the host).
- [x] Declined: whether `cargo semver-checks` flags the parameter change (not installed; stated as
      unmeasured in the text).
