---
name: coding-use-modern-libraries
description: Use when choosing a library, crate or package for a task in any language, adding a dependency, pulling a heavyweight library into a build for one narrow job, making a heavy dependency optional for consumers who do not need it, checking whether a package can be trusted or is a typo-squat, forking or patching an upstream library, writing a subagent brief or design that names a library API, or reviewing a project's dependencies for dated or unmaintained picks. Routes Python to coding-python-use-modern-libraries and Rust to coding-rust-use-modern-libraries.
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

- **Vet a library before you add it:** trustworthy (a reputable maintainer or community, and not a
  typo-squat: compare the package name with the one the project's own site or repository gives),
  common (widely adopted) and modern (actively maintained, current releases). This comes before
  size: a package that fails one of the three is no pick, however small. A library that a
  companion's table recommends in its `Use` column has passed it.
- **Pick the minimal purpose-specific library over the heavyweight general one** when you need one
  narrow thing: smaller compile or install time, a smaller binary or environment, a smaller attack
  surface. Measure the difference with the package manager's own dependency tree and the package
  pages, not with a number someone wrote down.
- **Make an optional heavy dependency opt-in**, so a lightweight consumer does not pull a web
  framework or a rich-CLI library into every build.
- **Forking or extending an upstream library: keep changes at the edges** (new files, additive
  methods, existing extension points) rather than editing its core types, to keep the
  merge-conflict surface small.
- **A subagent brief or design that names a library API passes it on as fact.** The agent reading
  the brief trusts the name (a class, an import path, a flag) and may build on a removed or
  renamed API. Check every library API a brief names against the installed package, at the version
  the project uses, or the companion's table before sending it. Compare the installed version with
  the lockfile first: a checkout keeps its old environment when a merge changes the lock, so sync
  it before you read the package.

## See also

`bitranox:coding-resilience` (the retry and timeout patterns a client library has to support),
`bitranox:coding-input-sanitization` (the parser at an untrusted boundary).
