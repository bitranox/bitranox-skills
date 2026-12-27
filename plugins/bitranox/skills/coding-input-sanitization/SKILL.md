---
name: coding-input-sanitization
description: Use when handling untrusted or external input at an application or facing-API boundary, in any language - an HTTP/REST endpoint, web form, file upload, webhook, CLI taking user data, queue/broker message, or data from a third-party or legacy system - or when emitting into SQL, HTML, a shell, a file path, or another sink. Keywords - SQL injection, XSS, command injection, path traversal, deserialization, SSRF, unbounded-input DoS. Routes Python to coding-python-input-sanitization, Rust to coding-rust-input-sanitization and Bash to coding-bash-input-sanitization. For boundary-parsing architecture see coding-data-architecture.
---

# coding-input-sanitization

## Overview

Untrusted input is sanitized at the TRUST BOUNDARY - the edge of an application or a public/facing
API - in two directions: validate-and-bound on the way IN, escape-for-the-sink on the way OUT.

**Core principle: sanitize at the boundary, not in the libraries between boundaries.** A library
called by your own trusted code assumes its inputs were already validated at the edge; re-sanitizing
on every internal call is waste and false confidence. Two distinct defenses, both required: input
validation does NOT make output safe, and output escaping does NOT replace input validation.

## Where this applies (and where it does NOT)

APPLIES - an untrusted boundary, data from outside your control:
- HTTP request body / query params / headers / cookies; web form fields; multipart file uploads
- webhook payloads; queue / broker / pub-sub messages
- CLI arguments and stdin carrying user data
- responses from a third-party API; scraped data; rows from a foreign / legacy system
- any value a security check vouches for before a DIFFERENT component parses it (a URL, path or
  header handed to a driver, an HTTP client or a service in another language), the app's own
  configuration included - see "When a different parser reads the value"
- a stored copy of an outside value coming back in: a cache hit, an HTTP 304 served from an ETag
  cache, state or a next-page URL read back from disk. It skipped every check the live path runs
  unless the read-back is parsed through the same boundary model, so put the check in that model
  (bitranox:coding-data-architecture, Definition of Done)
- what an elevated process reads from the account that started it - see "Elevated code reads what
  the caller controls"

DOES NOT APPLY - internal seams between trusted code:
- a domain/application function called by your own validated code
- a library/package boundary between your own modules
- These rely on the TYPE CONTRACT (the edge already validated). At most assert/typecheck; do not
  re-run input sanitization. Sanitizing everywhere is the anti-pattern this skill prevents.

## Route by language

| Code at the boundary | Load as well                                                                                  |
|----------------------|-----------------------------------------------------------------------------------------------|
| Python               | `bitranox:coding-python-input-sanitization` (Pydantic lax mode, `re`, `html.escape`, URLs)    |
| Rust                 | `bitranox:coding-rust-input-sanitization` (serde, `str::parse`, `Command`, the `url` crate)   |
| Bash                 | `bitranox:coding-bash-input-sanitization` (arithmetic contexts, `psql` variables, `jq @html`) |
| anything else        | nothing: this skill alone; take each sink's primitive from that language's own library        |

The rules below hold in every language. Where one names "the language skill", it means the row
above: that skill gives the exact call, what the language's own parsers accept that they look
like they refuse, and the measured edge cases.

## On the way IN - validate at the edge

- **Parse into a typed model, never inspect a raw dict.** A boundary parser (the language skill
  names it) validates type and shape, coerces, and REJECTS what does not fit. Never pass a raw dict
  / JSON / ORM row inward; convert to a typed domain object immediately.
- **Bound length and size.** Max string length, collection size, numeric range, request-body size.
  Unbounded input is a DoS vector; stream or paginate large data, never materialize unbounded. A
  whole-document or request-body cap does NOT bound any single field inside it: one plain-string
  field can still carry megabytes into parsing, formatting or a per-character loop whose cost grows
  faster than its length. So give every text field on a boundary model its own `max_length` and
  every collection an item-count bound, at least where the field reaches parsing, formatting or
  allocation (a field only compared for equality needs none). For the wider self-healing/resource-guard patterns (bounding concurrency/memory, headroom checks), see
  `bitranox:coding-resilience`.
- **Handle arbitrary bytes/chars.** non-ASCII, emoji, CJK, control chars, NUL, binary: reject,
  normalize (e.g. Unicode NFC), or escape - never trust raw. Decide the allowed charset explicitly.
- **A parser that reads as strict is often lax on numeric, date and case text.** An integer field, a
  float parse and a digit class in a regex each accept strings their author would refuse (signs,
  separators, non-ASCII digits, `inf`, a trailing newline), a "must be upper case" test can refuse
  valid text, and which strings differs per language. Check the RAW string against an explicit
  pattern before converting, pin the surprising inputs as refusal tests, and take the list for your
  language from the language skill. Two boundaries that read the same value must agree: one checking
  an explicit digit pattern beside one leaning on a lax parser refuse and accept different strings.
- **Parse delimited text strictly.** A CSV reader in its default mode can merge every row after
  one stray quote into a single field and still exit 0; use its strict mode and treat its parse
  error as malformed input (the language skill names the call).
- **Compare a secret in constant time, and take it from a file or stdin.** A comparison that
  stops at the first differing byte tells an attacker through its timing how much of a guessed
  token was right: use a constant-time compare (`hmac.compare_digest` in Python; the Rust skill
  shows the XOR fold and the `subtle` crate). A secret on the command line is readable by every
  local user in the process list: read it from a file (`--password-file PATH`) or stdin, and keep
  an inline value only as a convenience fallback.

Test the edge with the adversarial input battery (UTF/emoji/CJK/binary/wrong-type/oversized) in
`bitranox:process-test-design`.

## When a different parser reads the value

**A check is only as strict as its agreement with the parser that CONSUMES the input.** When a
validator's verdict gates what a different component parses later (a password in a database URL
handed to a driver, a path, a header), two parsers routinely disagree on edge shapes, and the check
has holes exactly there. The usual cause is a refactor that centralises or "purifies" the predicate
onto a stdlib parser (`urllib.parse` in place of the driver library's own URL parser): its tests
stay green because they feed only shapes both parsers read alike, so nothing reports the loosening,
and a display masker built on the same predicate leaks the same inputs. So:

- keep a check on the consumer's own parse at the point of use, even when a shared predicate also
  runs earlier;
- make any shared predicate fail closed (refuse) on input it cannot parse;
- prove it with a differential table of adversarial shapes - fragments, a raw `@` in userinfo,
  unbalanced brackets, mixed-case and percent-encoded keys, repeated keys - fed to BOTH the
  predicate and the consumer's parser: every row the consumer reads as dangerous must be refused.
  Build the table first and run it against the pre-fix code for the RED.

**When the consumer is another language or a binary, fuzz against a replica of it.** It cannot be
imported into the test, so build the smallest program that runs its REAL routing and decoding code
from its source (the service repo, a vendored copy or a module cache): its router, path cleaning
and handler copied verbatim, driven with raw requests (Go: `http.ReadRequest`). Build it with the
toolchain the consumer declares (Go: the `go` / `toolchain` directive in `go.mod`, never whatever
Go is installed), since stdlib decoders change between releases. Generate a corpus from the edge
shapes (case, encodings, repeated keys, padding, path cleaning), run every row through both sides,
and classify it: agree; fail-closed (the validator refuses what the consumer accepts - allowed if
documented); or dangerous (the validator reads a value the consumer does not). Require zero
dangerous rows. Put the replica's path and the fuzz script in the fix brief so the fixer re-runs
it, and keep both out of the repo unless that toolchain runs in CI. Typical mismatches between a
Python validator and a Go consumer: `urllib.parse.parse_qs` drops a blank value unless
`keep_blank_values=True`, so `k=&k=x` reads `x` where Go's `Query().Get` returns the empty first
value; Go's `encoding/json` v1 decoder matches object keys case-insensitively (with Unicode case
folding, so U+017F and U+212A match `s` and `k`) and the last duplicate key wins; a handler that
tries each base64 alphabet in turn reads a mixed blob differently from Python code that normalises
it first. Review rounds that probe one input at a time find these one mismatch per round: when
successive rounds keep finding one more, stop probing by hand and build the replica.

## Elevated code reads what the caller controls

A program that relaunches itself with more rights (UAC `runas`, `sudo`), or an installer run as
administrator, still takes input the unprivileged account can change, before its own checks run.
List every one and close it:

- **The program itself.** An interpreter, package or script the user can write is the user's code.
  Run the elevated copy from an installation only administrators can write.
- **Start folder.** With no folder given, Windows `ShellExecuteEx` starts the copy in the caller's
  folder (measured between two elevated processes, not through a real UAC prompt), where a loader
  that searches upward finds a planted `.env` or package. Start it in a folder only administrators
  can write.
- **Environment.** On Windows a user's own variables reach the elevated copy, so `PYTHONPATH` can
  run a planted `sitecustomize.py` first. Start `python.exe -I -m <pkg>` itself, not a launcher
  `.exe`, which still honours `PYTHONPATH` (measured on Windows with uv's launcher), and PowerShell
  with `-NoProfile`. Ignore the app's own override variables.
- **The user's configuration and arguments.** Read only the bundled defaults and the
  administrator-owned files. A command handed on for the elevated copy to run goes through as data
  that copy parses, never as extra switches, and never with a secret in it.
- **The programs it starts.** Ask the same of each child: it may load the account's profile or
  modules in its own way.

**Mark the relaunch.** Pass the copy a hidden flag, and when it is set and the rights are still
missing, stop with one error. Where elevation grants nothing (UAC switched off for a standard user)
an unguarded "not elevated, so relaunch" never ends.

**Creating a folder below one that users can write** (`%ProgramData%`, `/tmp`): a user may have put
a link or junction at that name first, so `mkdir -p` followed by setting rights by path changes the
rights of the link's target. Go down one component at a time, refuse a link or a foreign owner,
create a missing folder with its final rights in the create call, and set rights on an existing one
through a handle opened without following links. Files already inside keep their own rights: write
each file under a new name there and rename it into place.

## On the way OUT - escape at the SINK, for that sink's context

The same value is safe for one sink and dangerous for another, so escaping belongs at the sink, not
once at the edge.

| Sink                  | Rule                                                                                                           | Never                                                                                                      |
|-----------------------|----------------------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------------------------|
| SQL                   | bound parameters through the driver's placeholders or the query API                                            | build SQL text from external data by concatenation or interpolation                                        |
| HTML / templates      | the template engine's autoescape ON; a trusted rich-text value opts out per interpolation                      | switch autoescape off globally; mark untrusted data as safe                                                |
| Shell / subprocess    | an argument vector with no shell; a value that may start with `-` goes after `--` or is refused                | a shell line built from untrusted input                                                                    |
| File path             | resolve the joined path, THEN check it lies under the resolved base dir; reject NUL                            | trust the join to confine: a `..` segment and an absolute name both end up OUTSIDE the base                |
| Deserialization       | a data-only format (JSON) parsed into a typed model                                                            | a format that can build objects or run code (pickle, YAML object tags, `eval`) on untrusted data           |
| Outbound URL (SSRF)   | allowlist host + scheme; block internal/link-local ranges and redirects to them                                | fetch a user-supplied URL unrestricted                                                                     |
| Log / response header | strip CR/LF + control chars before writing                                                                     | write user data into a header/log line raw (injection/forging)                                             |
| Device command stream | refuse control bytes (SOH, STX, ESC) in every field of a print or label job, or allowlist printable characters | put a CSV or form value into a printer or device command raw (one value can reset it or clear its modules) |

The Python, the Rust and the Bash skill carry one heading per sink above, naming the call for
it; in another language take each sink's primitive from that language's own library.

**Outbound URL: judge the host the client will read, not a string split.** Numeric IPv4
spellings (`http://2130706433/`, `http://0x7f.1/`), IDNA spellings and a trailing dot pass a naive
host comparison, and the HTTP client and resolver then treat them as the host they really are.
Parse into a typed URL first and run every host check (allowlist, no loopback/private/link-local,
must match the configured host) on its normalised host, strip one trailing dot before comparing
names, and refuse a URL whose authority holds a backslash, `@`, `%`, whitespace, a control
character or a non-ASCII character wherever a second parser may read it: parsers disagree on
where an authority ends. Store the canonical `scheme://host[:port]` you judged. This holds for a
URL in the app's own settings too. The language skill says what its URL type normalises and what
it keeps.

## Quick checklist

- [ ] Every external input parsed into a typed model at the edge; raw dict/JSON never flows inward
- [ ] Secrets compared in constant time; read from a file or stdin, not only from the command line
- [ ] Length / size / range bounded; large data streamed, not fully materialized
- [ ] Allowed charset decided explicitly; arbitrary bytes/chars rejected, normalized (NFC), or escaped
- [ ] Numeric, date and case text is checked on the raw string against an explicit pattern, not
      left to a lax parser; the language skill's list of surprising inputs is pinned as tests
- [ ] SQL via bound parameters only; no string-built queries
- [ ] HTML autoescape ON; only trusted rich-text opts out, never a global disable
- [ ] Shell via an argument vector, never a shell line built from untrusted input
- [ ] File paths resolved first, then checked to lie under the resolved base dir
- [ ] No object-building or code-running deserializer on untrusted data
- [ ] Outbound URLs allowlisted (host + scheme); internal/link-local ranges and redirects to them blocked
- [ ] URL host checks run on the typed model's normalised host (one trailing dot stripped); a URL
      two parsers read differently is refused; the canonical origin you judged is what is stored
- [ ] A check gating what a different parser reads also runs on that parser's own parse, fails
      closed, and is proven by a differential table (by a replica for a consumer in another
      language)
- [ ] Every read-back of a stored outside value (cache hit, 304, state on disk) passes the same
      checks as the live input
- [ ] CR/LF + control chars stripped before writing user data to a log line or response header
- [ ] An elevated relaunch starts in an admin-only folder, ignores the caller's environment and user
      configuration, and carries a flag that stops a second relaunch
- [ ] Internal library calls NOT re-sanitized (type contract trusted)

## Common mistakes

- **Sanitizing everywhere.** Re-validating in internal libs between trusted callers. Validate once at
  the boundary; trust the typed value within.
- **"I validated the input, so output is safe."** No - a name validated as a string is still XSS in
  HTML and SQLi in a concatenated query. Escape at each sink.
- **Blocklist instead of allowlist.** Stripping `<script>` or quoting one metachar is bypassable.
  Validate what is ALLOWED (type, charset, range) and use the sink's real escaping primitive.
- **One global `sanitize()` that strips characters.** Context-free stripping corrupts valid data and
  still misses context-specific attacks. There is no universal sanitizer; escape per sink.
- **"It takes an argv, so there is no shell to inject into."** Removing the shell removes ONE sink,
  not the need to validate. `chpasswd` reads `user:password` one entry PER LINE from stdin, so a
  newline inside a password smuggles in a second entry - run as root, that sets root's password, with
  no shell anywhere. Likewise a name beginning with `-` is parsed as an OPTION by `useradd`/`gpasswd`
  rather than as a name. Reject `\n` in a password at the boundary and allowlist account names to a
  POSIX pattern. The sink here is a line-oriented parser; treat it like any other sink.
- **Redacting after you cut a text window.** A size cap is not a neutral step at a boundary that
  also scrubs. Run the redactor on the WHOLE text and cut the excerpt from the redacted result: a
  window that starts past a private key's `BEGIN` line leaves key material that a delimiter-anchored
  pattern cannot recognise.

## See also

Boundary-parsing architecture (where the edge is, typed models flowing inward):
`bitranox:coding-data-architecture` and `bitranox:coding-clean-architecture` (any language),
`bitranox:coding-python-clean-architecture` and `bitranox:coding-python-data-architecture` (Python). The adversarial input battery for the
edge's tests: `bitranox:process-test-design`. Resource guards around a boundary:
`bitranox:coding-resilience`.
