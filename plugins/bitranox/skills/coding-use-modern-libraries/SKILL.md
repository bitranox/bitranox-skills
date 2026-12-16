---
name: coding-use-modern-libraries
description: Use when choosing a library, crate or package for a task in any language, adding a dependency, pulling a heavyweight library into a build for one narrow job, making a heavy dependency optional for consumers who do not need it, forking or patching an upstream library, or reviewing a project's dependencies for dated or unmaintained picks. Routes Python to coding-python-use-modern-libraries and Rust to coding-rust-use-modern-libraries.
---

# Choosing libraries (any language)

Default to a current, well-maintained library over a dated or unmaintained one when the better
option is clear. These are general defaults: a project's own conventions win. This skill holds
the rules every language shares; the pick per task is in the companion for the language.

## Route by language

| Code needing a dependency | Load as well                                                                                        |
|---------------------------|-----------------------------------------------------------------------------------------------------|
| Python                    | `bitranox:coding-python-use-modern-libraries` (the pick per task, `uv`, the JSON and HTTP defaults) |
| Rust                      | `bitranox:coding-rust-use-modern-libraries` (crate size, Cargo features, std over old crates)       |
| anything else             | nothing: this skill alone; map each part by its role, as below                                      |

**Any other language** (Go, TypeScript, Java, ...) has no companion: map each part by its role.
The pick per task starts from the language's standard library, then a package that is widely used
and has current releases; whether a package is unmaintained or unsound comes from that ecosystem's
advisory database and the package's release history; an optional dependency uses the package
manager's opt-in mechanism (what Cargo features and Python extras are for Rust and Python).

## Rules

- **Pick the minimal purpose-specific library over the heavyweight general one** when you need one
  narrow thing: smaller compile or install time, a smaller binary or environment, a smaller attack
  surface. Measure the difference with the package manager's own dependency tree and the package
  pages, not with a number someone wrote down.
- **Make an optional heavy dependency opt-in**, so a lightweight consumer does not pull a web
  framework or a rich-CLI library into every build.
- **Forking or extending an upstream library: keep changes at the edges** (new files, additive
  methods, existing extension points) rather than editing its core types, to keep the
  merge-conflict surface small.

## See also

`bitranox:coding-resilience` (the retry and timeout patterns a client library has to support),
`bitranox:coding-input-sanitization` (the parser at an untrusted boundary).
