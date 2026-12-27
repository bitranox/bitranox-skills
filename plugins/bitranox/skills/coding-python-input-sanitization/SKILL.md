---
name: coding-python-input-sanitization
description: Use when Python code handles untrusted input or writes it into a sink - a Pydantic int, Decimal or date field fed query or form text, re.match with $ or \d used as a whole-value check, str.isdigit before int, an upper-case-only rule, csv.reader on uploaded data, html.escape in hand-built HTML, subprocess with shell=True, a path joined from a user-supplied name, pickle or yaml.load, or a URL host check on urlsplit or HttpUrl. Loads alongside bitranox:coding-input-sanitization.
---

# Input sanitization in Python

Python mechanisms for the input-sanitization rules. Where the boundary is, the two directions
(validate on the way in, escape at the sink), the differential-parser rule and the common
mistakes live in `bitranox:coding-input-sanitization`: load it alongside this skill. This skill
adds what Python's own parsers accept that they look like they refuse, and the call for each
sink. It ships no scripts.

"Measured" marks behaviour seen in a run; the version it ran on stands beside it.

## On the way IN

- **The boundary parser is a Pydantic model.** Parse into it at the edge and pass the typed
  object inward (`bitranox:coding-python-data-architecture`).
- **A fast path for the unsafe-character walk.**
  A per-character Python stripper of C0/DEL/C1, Cf/Zl/Zp and default-ignorables can skip the walk
  when `value.isascii() and value.isprintable()` (below 0x80 the unsafe set is the C0 controls plus
  DEL, which is what `isprintable` refuses); pair it with a test comparing the shortcut to the walk
  on all 128 ASCII chars, so a char later added to the unsafe set cannot survive the shortcut.
- **A lax-mode model field is not a check on numeric or date TEXT.** Fed a query or form string, a
  Pydantic `int` field accepts `"1_0"` (as 10), `"+2"`, `" 7 "` and any run of leading zeros; a
  `Decimal` field also accepts `"1e3"` and Arabic-Indic digits, and its `max_digits` counts
  significant digits, not the text's length; a `date` field accepts a midnight datetime string
  with or without a UTC offset, and a `time` field an offset. Check the RAW string first (a
  `field_validator(mode="before")` with a length bound and `re.fullmatch(r"[0-9]{1,N}", s)`), or
  declare a constrained `str` field and convert after it, and pin those inputs as refusal tests.
  Two boundaries that read the same value must agree: a form parser checking `[0-9]` beside a
  link parser leaning on the model's lax coercion refuses and accepts different strings.
  Measured on pydantic 2.14.3.
- **Ask a `Decimal` itself whether it is finite.** `math.isfinite` converts to float first, so it
  calls the valid `Decimal("1E+999")` infinite, and raises `OverflowError` for the int `10**400`.
  Use `d.is_finite()` for a `Decimal` and `math.isfinite` for a float, and test that
  `Decimal("1E+999")` is kept.
- **Write a case rule per character.** "Upper case only" written as `s == s.upper()` refuses every
  character whose upper case is longer than one character: `chr(0xDF)` (German sharp s) becomes
  `"SS"`, and the ligatures U+FB00-U+FB06 to two or three letters, so such a value can
  never pass although the target system stores it unchanged. Refuse a character only when
  `len(c.upper()) == 1 and c != c.upper()`, and put `chr(0xDF)` and `chr(0xFB01)` on the ACCEPT
  side of the test, a lower-case ASCII letter on the refuse side.
- **Parse CSV strictly.** `csv.reader(f, strict=True)` plus `except csv.Error` at the boundary:
  without `strict`, one stray quote merges every following row into a single field and the loader
  exits 0. A field over 131072 characters also raises `csv.Error` ("field larger than field limit
  (131072)"), which is neither `ValueError` nor `OSError`.
- **A regex or `isdigit()` that reads as a complete check.** `re.match(r"...$", s)` accepts
  `"<valid>\n"`: `match` anchors only the start and `$` also matches just before a final newline,
  so `re.compile(r"(\d{4})-(\d{2})-(\d{2})$").match("2024-01-31\n")` passes and the caller then
  uses the original string, newline included - a "one entry per line" writer writes two lines.
  `\d` without `re.ASCII` also accepts non-ASCII digits such as U+0662, which `int()` converts.
  Validate a whole value with `pattern.fullmatch(s)` (no `$` needed) and `[0-9]` or `re.ASCII`.
  `str.isdigit()` is no `int()` guard either: `chr(0xB2).isdigit()` (superscript two) is `True`
  and `int(chr(0xB2))` raises `ValueError`, and so does an all-ASCII digit string past 4300
  characters (the `sys.set_int_max_str_digits` default); `isdecimal()` still accepts U+0662. An
  escaping `ValueError` can end a whole batch (a thread-pool map, a multi-host pass) with an exit
  code that reads as a normal result. Parse an untrusted integer with
  `re.fullmatch(r"[0-9]{1,N}", s)` (N sized to the field) and route a non-match to the
  malformed-input path. Test with `"<valid>\n"`, `chr(0x0662)`, `chr(0xB2)` and a 5000-digit
  string, and require each refused. To send a hostile header through an httpx mock transport, pass
  it as raw bytes (`headers=[(b"content-length", b"\xb2")]`): a `str` header with a non-ASCII
  character already fails while building the response (`UnicodeEncodeError`), which tests the
  fixture, not the parser.

## On the way OUT

One heading per sink of the table in `bitranox:coding-input-sanitization`.

### SQL

Use: parametrized query / bound parameters (driver placeholders or the ORM query API).
Never: string-concat or f-string external data into SQL.

### HTML / templates

Use: autoescape ON (`select_autoescape(default=True, default_for_string=True)`); a trusted
rich-text field opts out per-interpolation with `|safe`. Never: disable autoescape globally; mark
untrusted data `|safe`.

**HTML built by hand: pick the escape mode per location.** Python's `html.escape(s)` defaults to
`quote=True`, which also turns `"` and `'` into `&quot;` and `&#x27;`. Inside a quoted attribute
value (`title="..."`, `alt="..."`) that is required, so keep the default there (an `href` from
input also needs a scheme allowlist: escaping does not stop `javascript:`); in element text (a
paragraph, a table cell) use `html.escape(s, quote=False)`, which still escapes `<`, `>` and `&`.
A test that looks for a sentence with quotes or apostrophes in the rendered HTML fails on the
default mode although the browser shows the text correctly: fix the escape mode, not the test.
Compare element text against `html.escape(s, quote=False)` (the raw text itself when it holds no
`<`, `>` or `&`) and an attribute value against `html.escape(s)`.

### Shell / subprocess

Use: `subprocess.run([argv...])` no shell; `shlex.split` a user template into list elements.
Never: `shell=True` with untrusted input; f-string into a shell line. `shlex.split` builds an argv
from a string; it is not an escape for a shell line.

**A command printed for a person to paste is a shell sink too.** Quote an outside name in it (a file
name in a refusal or a hint) with `shlex.quote(name)`, never with `{name!r}`: for `a'$(touch x)`
repr picks double quotes, and pasted into bash it runs `touch x`. When `name.isprintable()` is
False, write the word for bash as `$'\xNN...'`, one `\xNN` per byte of `os.fsencode(name)`, so no
line feed or escape code reaches the terminal. Test the printed word through a real `bash -c`.

### File path

Use: confine to a base dir by resolving THEN checking: `p = Path(base, name).resolve()`, keep only
if `p.is_relative_to(base.resolve())`; reject NUL. Never: trust the join to confine -
`Path(base, "../../etc/passwd")` and `Path(base, "/etc/passwd")` both resolve OUTSIDE base.

**A root job that changes modes or owners in a tree other accounts can write** (`/var/log`, `/tmp`)
cannot check a path and then use it: an entry can become a symlink in between. `os.walk` works by
path, `os.fwalk` opens each directory before it checks it, and `os.chmod(name, mode, dir_fd=fd)`
follows a symlink. On Linux:

- open the root, then each directory relative to its parent's fd (`dir_fd=`), with
  `O_RDONLY | O_DIRECTORY | O_NOFOLLOW`, and list it with `os.scandir(fd)`;
- open each file with `O_PATH | O_NOFOLLOW`, and require of its `os.fstat` a regular file, the
  root's `st_dev` and `st_nlink == 1` (a hard link may name a file outside the tree);
- change it through that fd: `os.chmod(f"/proc/self/fd/{fd}", mode)`;
- count an entry that fails that check, vanished or changed kind (`ENOENT`, `ELOOP`, `ENOTDIR`) as
  skipped, not as a failure, or any account can fail the job, and cap the depth.

### Deserialization

Use: a safe format (JSON) parsed into a typed model. Never: `pickle` / `yaml.load` / `eval` on
untrusted data.

### Outbound URL (SSRF)

Run the range checks with `ipaddress.ip_address(host)` on the parsed host (brackets removed):
`is_loopback`, `is_private`, `is_link_local` and `is_unspecified`. Measured on Python 3.10 to
3.14: `::1` and `::ffff:127.0.0.1` are loopback, `169.254.169.254` is link-local, and `0.0.0.0`
is not loopback but `is_unspecified`, and still reaches the local host on Linux. A name that is
not an address raises `ValueError`; resolve it and check every address it resolves to.

**Outbound URL: judge the host the client will read, not a string split.** `urlsplit(url).hostname`
passes numeric IPv4 spellings (`http://2130706433/`, `http://0x7f.1/`), IDNA spellings and a
trailing dot, which the HTTP client and resolver then treat as the host they really are. Parse into
the typed model first and run every host check (allowlist, no loopback/private/link-local, must
match the configured host) on its normalised host: pydantic's `HttpUrl` turns both numeric
spellings into `127.0.0.1`, applies IDNA (`xn--...`) and lower-cases, but KEEPS a trailing dot
(`LOCALHOST.` becomes `localhost.`), so strip one yourself before comparing names. Parsers also
disagree on where an authority ends: a WHATWG parser (pydantic) ends it at a backslash, an RFC 3986
one (`urllib`, libcurl) splits userinfo at the last `@`, so `http://192.0.2.10:8000\@evil.example/`
is `192.0.2.10` to pydantic and `evil.example` to `urllib`. Where a second parser may read the URL,
refuse it when the authority holds a backslash, `@`, `%`, whitespace, a control character or a
non-ASCII character, or when the two parsers' hosts differ. Store the canonical
`scheme://host[:port]` you judged (default port omitted), or require the stored text to equal it:
a reader of the raw text may see another origin (empty userinfo, dot segments, a backslash, a
leading-zero port, a one-number address). This holds for a URL in the app's own settings too. Test
numeric, IDNA, trailing-dot and backslash/userinfo spellings of a forbidden host, each refused.

### Log / response header

No Python-specific primitive: strip CR/LF and control characters before writing, as the generic
rule says. `str.isprintable()` is False for a string holding any of them.

### Device command stream

No Python-specific primitive: refuse the control bytes in every field, as the generic rule says.

## Checklist (Python)

- [ ] Whole-value regex uses `fullmatch` with `[0-9]` or `re.ASCII`; no `isdigit()` before `int()`
- [ ] Numeric and date text from a query or form is checked on the raw string, not left to a
      lax-mode model field; a case rule is written per character
- [ ] Hand-built HTML: `html.escape(s, quote=False)` in element text, `html.escape(s)` in attributes
- [ ] Shell via argv, never `shell=True` on untrusted input; a command offered for pasting quotes
      its names with `shlex.quote`, not repr
- [ ] No `pickle` / `yaml.load` / `eval` on untrusted data
- [ ] `csv.reader(f, strict=True)` with `except csv.Error` at the boundary

## See also

`bitranox:coding-input-sanitization` (the rules these mechanisms serve),
`bitranox:coding-python-data-architecture` (boundary models),
`bitranox:coding-python-clean-architecture` (where the edge sits),
`bitranox:process-test-design` (the adversarial input battery).
