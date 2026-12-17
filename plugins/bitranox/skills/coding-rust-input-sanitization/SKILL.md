---
name: coding-rust-input-sanitization
description: Use when Rust code handles untrusted input or writes it into a sink - str::parse on form or query text, f64 parse accepting inf or NaN, a regex with \d or is_match used as a whole-value check, serde Deserialize without deny_unknown_fields, an unbounded String field, serde_json::Value read after another parser checked it, std::process::Command arguments, Path::join or starts_with on a user-supplied name, sqlx or askama output, a host check on the url crate, a secret or token compared non-constant-time, or an inline --password. Loads alongside bitranox:coding-input-sanitization.
---

# Input sanitization in Rust

Rust mechanisms for the input-sanitization rules. Where the boundary is, the two directions
(validate on the way in, escape at the sink), the differential-parser rule and the common
mistakes live in `bitranox:coding-input-sanitization`: load it alongside this skill. This skill
adds what Rust's own parsers accept and refuse, and the call for each sink. It ships no scripts.

Every behaviour stated as measured here ran as a test on cargo 1.95.0 with regex 1.13.2,
serde 1.0.229, serde_json 1.0.154, url 2.5.9, sqlx 0.8.6 and askama 0.14.0. The file-path and
`Command` results ran on Linux only.

## On the way IN

- **The boundary parser is a serde type or a `TryFrom`/`FromStr` newtype.** Parse into it at the
  edge and pass the typed value inward (`bitranox:coding-rust-data-architecture`).
- **`#[derive(Deserialize)]` accepts unknown fields.** `{"name":"a","admin":true}` parses into a
  struct that has only `name`. Add `#[serde(deny_unknown_fields)]` to refuse it ("unknown field
  `admin`"). Keys are case-sensitive: `"Name"` is a missing field, not `name`.
- **A `String` field has no length bound.** A 1 MB value parsed into a plain `String`. Bound it in
  the type: a newtype with `#[serde(try_from = "String")]` whose `TryFrom` checks the length in
  characters (`s.chars().count()`; `len()` counts bytes, and one two-byte character has
  `len()` 2). Cap the request body before parsing as well; the field bound runs after the whole
  value was read.
- **A duplicate key is refused by a derived struct and silently resolved by `Value`.**
  `{"name":"a","name":"b"}` into a struct is an error ("duplicate field `name`"); into
  `serde_json::Value` it parses and keeps the LAST value. Any component in front that took the
  first one (a proxy, a gateway, a signature check) judged a different value: read a field another
  parser checked from a typed struct, never from `Value`. `#[serde(flatten)]` is not covered by
  the measurement.
- **serde_json refuses nesting deeper than 128.** 200 nested arrays fail with "recursion limit
  exceeded". Leave `disable_recursion_limit` alone on untrusted input.
- **Integer `str::parse` is strict; one sign and leading zeros pass.** `"1_0"`, `" 7 "`, `""`,
  `"1e3"`, `"0x10"`, a non-ASCII digit and a 5000-digit string are all refused for `i64` and
  `u32`. `"+2"` and `"007"` are accepted by both, `"-2"` is refused by `u32`. If the ORIGINAL
  string is forwarded or stored, `"+2"` and `"007"` travel with it: forward the parsed value, or
  check the text first.
- **`f64` parse accepts `inf`, `NaN` and exponents.** `"inf"`, `"INF"`, `"+inf"`, `"infinity"`
  and `"NaN"` parse, `"1e400"` parses to infinity, `".5"`, `"5."` and `"-0"` parse, and `"1e3"`
  is 1000. `p < 0.0` is false for both, so a "not negative" test lets them through: require
  `p.is_finite()` as well, and check the raw text against the format you mean
  (`[0-9]+(\.[0-9]+)?`) before parsing: `"-0"` is finite and not below zero, so only the text
  check refuses it.
- **Regex: `\d` is Unicode, and `is_match` searches.** `\d` matches an Arabic-Indic digit;
  `[0-9]` and `(?-u:\d)` do not. `is_match` returns true on a match anywhere in the text, so a
  whole-value check needs `^...$`. `^[0-9]+$` does NOT accept a trailing newline (unlike Python's
  `$`), unless `(?m)` is set, which makes `^` and `$` match per line: never put `(?m)` on a
  validation pattern.
- **Bytes and characters.** `String::from_utf8` returns an error for invalid UTF-8;
  `from_utf8_lossy` replaces it with U+FFFD and goes on, so use it only for display. NUL is valid
  UTF-8 and stays in a `String`. `char::is_control` is true for NUL, ESC and CR and FALSE for U+200B
  (zero-width space) and U+202E (right-to-left override): refuse those by an explicit list or an
  allowlist of what you accept. Upper-casing sharp s (U+00DF) with `to_uppercase()` is `"SS"`, so a
  "must be upper case" rule written as `s == s.to_uppercase()` refuses it; write the rule per
  character, as the generic skill says.

## On the way OUT

One heading per sink of the table in `bitranox:coding-input-sanitization`.

### SQL

Use `.bind()` (sqlx) or the driver's placeholders. Measured: after
`sqlx::query("SELECT $1").bind(value)`, the statement's `.sql()` text still holds only `$1`.
Never `format!` external data into the SQL string. An identifier (table or column name) cannot be
bound: map it through a fixed `match` of allowed names.

### HTML / templates

askama escapes by the template's extension: a `.html` template escapes `<`, `>`, `"`, `&` and `'`
in every `{{ value }}`; a `.txt` template escapes nothing, so never render HTML from one.
`{{ value|safe }}` opts one interpolation out: only for a value your own code built. Building HTML
with `format!` has no escaping at all.

### Shell / subprocess

`std::process::Command::new(prog).arg(value)` runs no shell: `$(id); \`id\` | cat` arrived as one
literal argument. Never `Command::new("sh").arg("-c")` with a line built from input. Two things
still pass: a value starting with `-` is read by the program as an option (`--version` ran as one),
so put `--` before user-supplied operands where the program's own documentation says it honours
`--`, and otherwise refuse a leading `-` (or pass the canonical absolute path, which starts with
`/`); and a NUL in an argument makes the spawn fail with "nul byte found in provided data", so
refuse NUL at the edge to get your own error instead.

### File path

`base.join(name)` does not confine. An absolute `name` REPLACES the base (`join("/etc/passwd")` is
`/etc/passwd`), and `starts_with` on the joined, unresolved path answers true for `base/../outside`.
Resolve first, then compare: `let p = base.join(name).canonicalize()?;` and keep it only if
`p.starts_with(&base.canonicalize()?)`. That also catches a symlink that points outside.
`canonicalize` fails for a path that does not exist yet ("entity not found"): for a file to be
created, canonicalize the parent directory and check that, refuse a `name` that is not exactly one
`Component::Normal` (`..`, `.`, `a/b`, an absolute path and `""` all fail that test), and open it
with `OpenOptions::new().write(true).create_new(true)`: a dangling symlink at that name makes
`canonicalize` fail the same way, a plain `File::create` then follows it and writes outside the
base, and `create_new` refuses it (`AlreadyExists`). Refuse NUL in `name` at the edge. Compare with
`Path::starts_with`, which is component-wise; a string prefix test says `/srv/base-evil` is inside
`/srv/base`.

### Deserialization

JSON through serde into a typed struct, with the three guards above (`deny_unknown_fields`,
bounded field types, a body size cap). Never pick the target type from the input itself (a
type name or tag the sender chooses) unless the set of types is a closed enum.

### Outbound URL (SSRF)

Parse with `url::Url::parse` and judge `url.host()`, never the string. Measured normalisation:
`http://2130706433/`, `http://0x7f.1/`, `http://127.1/` and `http://017700000001/` all yield
`Host::Ipv4(127.0.0.1)`; an IDNA host comes back as punycode; the default port is dropped and dot
segments are resolved. What the crate does NOT do for you:

- a trailing dot stays (`LOCALHOST.` becomes `localhost.`): strip one before comparing names;
- `http://[::ffff:127.0.0.1]/` stays `Host::Ipv6`, so an IPv4 loopback or private-range check
  misses it: map with `to_ipv4_mapped()` before the range checks, and run the range checks on
  IPv6 hosts too (`http://[::1]/` is `Host::Ipv6` with `is_loopback()` true);
- `http://0.0.0.0/` is not loopback (`is_loopback()` false, `is_unspecified()` true) and still
  reaches the local host on Linux: refuse the unspecified address as well;
- a backslash ends the authority: `http://192.0.2.10\@evil.example/` has host `192.0.2.10`,
  while another parser may read `evil.example`. Refuse a raw URL holding `\`, as the generic
  rule says;
- userinfo is kept, and `javascript:alert(1)` parses with no host: allowlist the scheme and
  require a host.

Check the resolved addresses too, and do not follow redirects without re-running the checks.

### Log / response header

No crate does this for you: strip or refuse CR, LF and other control characters before writing.
`char::is_control` covers CR, LF, NUL and ESC, not the zero-width and bidi characters above.

### Device command stream

No Rust-specific primitive: refuse the control bytes in every field, as the generic rule says
(`b.is_ascii_control()` on the bytes).

## Secrets at the boundary

- **Compare a secret in constant time** (password, token, HMAC or auth response). A
  short-circuiting `iter.zip(other).all(|(a, b)| a == b)` leaks length and prefix timing. Use an
  XOR fold, or a vetted constant-time crate such as `subtle`:

  ```rust
  let equal = expected.iter().zip(response)
      .fold(0u8, |acc, (a, b)| acc | (a ^ b)) == 0
      && expected.len() == response.len();
  ```

- **`--password-file PATH` is the primary CLI interface for a secret, `--password VALUE` only a
  convenience fallback.** An inline value is visible to every local user in `ps aux` and
  `/proc/<pid>/cmdline`.

## Checklist (Rust)

- [ ] Boundary structs carry `deny_unknown_fields`; text fields are bounded newtypes
- [ ] A value another parser checked is read from a typed struct, not from `serde_json::Value`
- [ ] Whole-value regex is anchored and uses `[0-9]`, never `\d`; no `(?m)`
- [ ] Float input passes `is_finite()`; forwarded numeric text is the parsed value or checked text
- [ ] `Command` with arguments, `--` before user operands, no `sh -c`
- [ ] Paths: `canonicalize` then `Path::starts_with` against the canonical base
- [ ] URL host checks on `Url::host()`, trailing dot stripped, IPv4-mapped IPv6 mapped back
- [ ] Secrets compared in constant time; taken from `--password-file`, `--password` only as a
      fallback

## See also

`bitranox:coding-input-sanitization` (the rules these mechanisms serve),
`bitranox:coding-rust-data-architecture` (boundary types, newtypes, serde),
`bitranox:coding-rust-use-modern-libraries` (crate choice),
`bitranox:process-test-design` (the adversarial input battery).
