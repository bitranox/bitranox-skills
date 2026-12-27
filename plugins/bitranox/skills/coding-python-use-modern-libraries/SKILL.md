---
name: coding-python-use-modern-libraries
description: Use when choosing a Python library for a task (HTTP, JSON, XML, TOML, YAML, data models, enums, dates, compression, database, testing, linting and formatting, type checking, CLI parsing, retry/backoff, text encoding, layered configuration, MCP servers), writing new Python code that needs a dependency, or reviewing imports for dated defaults. For building/editing JSON/XML/YAML files specifically, see bitranox:files-edit-json, bitranox:files-edit-xml, bitranox:files-edit-yml. Public, mainstream defaults; adjust per project. Loads alongside bitranox:coding-use-modern-libraries.
---

# Modern Python library choices

Invoke `bitranox:coding-use-modern-libraries` as well: it holds the rules every language shares
(vetting a library, the minimal one over the heavyweight, checking the API names in a brief).

Default to current, well-maintained libraries over dated stdlib or legacy packages when the
better option is clear. Install third-party deps via `uv` (a tool with `uvx`, or a script with
PEP-723 inline metadata run by `uv run`). Libraries on this list are pre-approved: just use
them and let `uv` fetch them, no need to ask. These are general public defaults, not absolutes:
a project's own conventions win.

## Adding an entry

Before adding a library here, vet it by the rule in `bitranox:coding-use-modern-libraries`
(trustworthy, common, modern). Each new row must carry: a short **description** of what it is for
(in the `Use` cell), the older library/libraries it **replaces** (in the `Avoid` cell), and -
**whenever the pick is not self-evident** - **why** it is better (the parenthetical note in the
`Use` cell). A swap that explains itself (`pathlib.Path` over `os.path`, `pytest` over `unittest`)
needs no parenthetical; a contested or trade-off pick (`isal` vs `deflate`, one MySQL driver over
another) always does. Keep rows one line; do not add anyone's private or in-house packages here.

If the new library overlaps in function with an existing entry, resolve it - never leave two
rows silently competing for the same job:
- **Both have a place:** keep both and make the distinction explicit - state when to use which
  and why (e.g. one streaming vs one one-shot, sync vs async, simple vs full-featured).
- **The new one supersedes the old:** only when you are sure, replace the old row with the new
  one, move the now-obsolete library into the new row's `Avoid` cell, and say why it was
  replaced.

## Quick reference

`Use` names the pick with a brief why; `Avoid` names what it replaces.

| Task | Use | Avoid |
|---|---|---|
| HTTP / REST | `httpx2` (HTTP/2; the new Pydantic-org successor to httpx) or httpx | `requests` |
| JSON | `pydantic_core.from_json` / `pydantic_core.to_json`, through a dependency on `pydantic` (Rust, fast, and it ships free-threaded 3.14t/3.15t wheels, so one code path serves every build; adapter in Notes below) | `orjson` (no free-threaded build: installing it on 3.14t fails, and no dependency marker can tell 3.14t from 3.14; unpatched advisories PYSEC-2026-4403..4406), `json` stdlib for hot paths |
| Large JSON array read one element at a time (memory must not grow with the record count) | stdlib `json.JSONDecoder().raw_decode(buf, i)` only to FIND where each element ends, then `pydantic_core.from_json(buf[i:end], allow_inf_nan=False)` to parse it, reading the file in chunks (recipe in Notes below; pydantic-core has no streaming API, only `from_json`/`to_json`); or `ijson.items(f, "item", use_float=True)` when a dependency is fine (without `use_float` numbers come back as `Decimal`) | `pydantic_core.from_json` / `json.load` of the whole array (holds every record); a hand-rolled byte or regex scanner that tracks strings, escapes and depth to find each element's end (slow, and a `(?:\\.[^"\\]*)*` string pattern costs memory per escape that tracemalloc cannot see; stepping over the `[`, `,` and `]` between elements is fine) |
| TOML | `rtoml` | `tomllib`, `tomli` |
| YAML | `ruamel.yaml` (round-trips comments) | `PyYAML` |
| XML | `lxml` (XPath, schema validation, fast C parser) | `xml.etree`, `minidom`, `xmltodict` |
| Structured data (pure / internal layers) | `dataclasses` (stdlib, lightweight; trusted internal data) | bare `dict`, `attrs`, hand-rolled classes |
| Structured data at boundaries (parse input) | `pydantic` (validates + parses untrusted input at the edge) | bare `dict`, `attrs`, hand-rolled parsing |
| Enums | `IntEnum` / `StrEnum` (`StrEnum` is 3.11+) | plain `Enum`, magic strings |
| Terminal output | `rich` | `colorama` (fallback only) |
| TUI | `textual` | `curses` |
| Paths | `pathlib.Path` | `os.path` |
| Date / time | stdlib `datetime` + `zoneinfo` (tz-aware) | `pytz`, naive datetimes |
| Compression (streaming / web / high speed) | `isal` (igzip) - speed tuned, bigger files | `gzip` stdlib for throughput |
| Compression (archival, high ratio) | `deflate` (libdeflate bindings, high ratio, smaller files, C-extension dependency) | `gzip` stdlib |
| .env files | `python-dotenv` | manual parsing |
| Database (ODBC) | `pyodbc` | raw ODBC bindings |
| Database (MySQL) | `mysql-connector-python` or `SQLAlchemy` | `PyMySQL`, `mysqlclient` |
| ORM / complex queries | `SQLAlchemy` | custom ORM, raw SQL for complex apps |
| Testing | `pytest` | `unittest` |
| Lint / format | `ruff` (`ruff check` + `ruff format`; one Rust-fast tool replacing the whole flake8/black/isort stack, single config in pyproject) | `flake8`, `black`, `isort`, `pylint`, `pyupgrade`, `autoflake` |
| Type checking | `pyright` in strict mode (fast, no plugin setup, same engine as the editor's Pylance, narrows better on `TypedDict`/`Protocol`/generics) | `mypy`, untyped code, blanket `# type: ignore` |
| CLI args / parsing | `rich-click` (Click-based, rich-formatted --help; drop-in for click) | `argparse`, `optparse`, `getopt`, bare `click` |
| Subprocess | `subprocess.run([...])` (argv list) | `os.system`, `shell=True` |
| PowerShell / Windows + OS admin objects | `pwshpy` (typed records + lazy pipeline over native OS bindings, real exceptions, memory-bounded; use over the Subprocess row when the job is querying/mutating OS objects - services, registry, event log, ACLs, tasks, accounts - not launching a program; see bitranox:coding-python-pwshpy) | shelling out to `pwsh.exe` / `powershell` / `wevtutil` / `sc`; raw `pywin32` / `wmi` + manual text parsing |
| Retry / backoff | `tenacity` (declarative retry, exponential backoff + jitter; see bitranox:coding-resilience) | hand-rolled `while`/`sleep` retry loops |
| .gitignore parse / file filtering | `igittigitt` (git-exact, include mode, memory-bounded; see bitranox:coding-python-gitignore) | hand-rolled `fnmatch`/`glob`/`re`; `gitignore_parser`; `pathspec` |
| Text encoding / mojibake repair | `ftfy` (repairs mixed / double-encoded mojibake, e.g. `Ã¼`->`ü`; leaves already-correct text untouched) | blanket `.encode('latin-1').decode('utf-8')` round-trips; manual char swaps |
| MCP server / client (Model Context Protocol) | the official `mcp` SDK 2.x `MCPServer` (`from mcp.server.mcpserver import MCPServer`: decorator API for tools/resources/prompts, stdio and streamable HTTP, bearer auth via a `TokenVerifier`, `custom_route`, middleware, in-memory testing with `mcp.client.client.Client(server)`); `fastmcp` where you need its ready-made auth providers, server proxying or OpenAPI generation | hand-rolled JSON-RPC; the SDK's low-level server API; `mcp.server.fastmcp` (removed in `mcp` 2.x: the import raises `ModuleNotFoundError` naming `MCPServer`) |
| ICMP ping / reachability / traceroute / port scan / MAC / ARP / routes / interfaces | `ipscout` (in-process, no subprocess; unprivileged ICMP via the ping socket on Linux/macOS and iphlpapi on Windows, so no root or Administrator; also port scanning, neighbour and route lookup, subnets, wake-on-LAN and path MTU; see bitranox:coding-python-network-probe) | `icmplib` (forces raw sockets on Windows, needs Administrator), `scapy`, `python-nmap`, `netifaces` (unmaintained, needs a C build), `subprocess` around `ping`/`tracert`/`arp`/`ip` |
| Layered / cross-platform app config | `lib_layered_config` (merges defaults/app/host/user/.env/env into one immutable object with per-key provenance and profiles; resolves Linux/macOS/Windows paths; library + CLI; see bitranox:coding-python-layered-config) | ad-hoc `os.environ` reads plus scattered file loads with hand-rolled precedence |

## Structured data: pydantic at the edges, dataclasses inside

For any structured data in a Python app, parse untrusted/external input into `pydantic` models at
every boundary, and use `dataclasses` for pure internal layers. Do NOT use `attrs`, hand-woven
classes, or raw `dict`s for structured data. For the full end-to-end discipline (parse once at the
boundary, typed models throughout, Enums for fixed values, minimal conversions), use the
`bitranox:coding-python-data-architecture` skill.

## HTTP example (httpx2)

    import httpx2 as httpx          # API-compatible with httpx
    with httpx.Client(timeout=30.0, proxy="http://user:pass@host:port") as client:
        r = client.get("https://api.example.com/data")
        r.raise_for_status()
        data = r.json()

Use a `Client` for many requests (connection reuse), and `AsyncClient` under asyncio. Both
support `proxy=` (one proxy), `mounts=` (per-scheme proxy transports), `timeout=`, and HTTP/2.
There is no `proxies=` kwarg - httpx dropped it in 0.28 and httpx2 never had it, so passing it
raises `TypeError: Client.__init__() got an unexpected keyword argument 'proxies'`.

`httpx2` (`github.com/pydantic/httpx2`) is the legitimate Pydantic-org-stewarded successor to httpx
and a drop-in replacement. Some security scanners flag it as a typosquat - that is a FALSE POSITIVE
(verified: Pydantic org + Trusted Publisher + Sigstore). If a scanner re-flags it, re-verify the
publisher independently and surface it to the user rather than auto-dismissing; do not silently
swap it out.

## Notes

- **JSON through pydantic-core** (the table's JSON row). Declare both `"pydantic>=2.14.4"` and
  a bare `"pydantic-core"` with no version in `[project].dependencies`. The code imports
  `pydantic_core`, so it names that distribution, and a check that every imported module comes
  from a declared dependency refuses the project without it. It takes no version because
  pydantic pins its pydantic-core exactly (2.14.4 pins pydantic-core 2.50.5, the release measured
  here on CPython 3.10, 3.14 and free-threaded 3.14t; its PyPI wheel list has cp314t and cp315t):
  a pydantic-core floor raised by a dependency updater to the newest release can outrun that pin
  and make the project unresolvable, while bmk leaves a requirement with no version as written.
  It is a drop-in for orjson only with these settings:

  ```python
  import json
  import math
  from pathlib import Path

  import pydantic_core


  def loads_strict(text: str | bytes) -> object:
      """Parse JSON, refusing NaN, Infinity and a number that overflows to infinity."""
      value = pydantic_core.from_json(text, allow_inf_nan=False)
      pending = [value]  # allow_inf_nan=False still reads 1e400 as inf, so refuse that here
      while pending:
          item = pending.pop()
          if isinstance(item, float) and math.isinf(item):
              raise ValueError("number overflows to infinity")
          if isinstance(item, dict):
              pending.extend(item.values())
          elif isinstance(item, list):
              pending.extend(item)
      return value


  def _sorted(value: object) -> object:  # to_json has no sort_keys
      if isinstance(value, dict):
          return {key: _sorted(value[key]) for key in sorted(value)}
      if isinstance(value, list):
          return [_sorted(item) for item in value]
      return value


  def _nan_to_null(value: object) -> object:  # json.dumps would write NaN and Infinity
      if isinstance(value, float) and not math.isfinite(value):
          return None
      if isinstance(value, dict):
          return {key: _nan_to_null(item) for key, item in value.items()}
      if isinstance(value, (list, tuple)):
          return [_nan_to_null(item) for item in value]
      return value


  def write_json(path: Path, data: object) -> None:
      value = _sorted(data)
      try:
          body = pydantic_core.to_json(value, indent=2, inf_nan_mode="null")
      except pydantic_core.PydanticSerializationError as error:
          if "Maximum serialization depth exceeded" not in str(error):
              raise
          # to_json writes at most 98 levels on Windows (254 on Linux); stdlib json goes deeper
          text = json.dumps(
              _nan_to_null(value), indent=2, ensure_ascii=False, allow_nan=False,
              default=pydantic_core.to_jsonable_python,  # datetime, Decimal, set as to_json
          )
          body = text.encode()
      path.write_bytes(body + b"\n")  # bytes, UTF-8, non-ASCII kept as is
  ```

  Every pydantic-core error is a `ValueError` (a parse error, and `PydanticSerializationError`, a
  `ValueError` subclass, for a type it cannot write or a lone surrogate in a `str`), so catch
  that, not `orjson.JSONDecodeError`; `_sorted` raises `TypeError` for a dict mixing key types,
  so sort only string-keyed data. `inf_nan_mode="null"` writes NaN and infinity as `null`, as
  orjson does; a writer that must refuse them checks the data first. Where it differs from
  orjson: it writes a UTC datetime with `Z` (Python 3.10's `datetime.fromisoformat` refuses `Z`, so a 3.10
  reader parses it with pydantic or replaces the `Z` first), a `Decimal` as a string, a set as a
  list, and a non-string dict key as a string; it reads integers of any size exactly, and refuses
  nesting deeper than 200 levels, a lone surrogate escape and trailing text.

  Writing has its own depth limit, and it depends on the OS: `to_json` writes at most 98 levels on
  Windows and 254 on Linux (levels count containers: 98 levels is a value inside 98 nested lists or
  dicts), then raises `PydanticSerializationError` with `Maximum serialization depth exceeded`. The
  limit is a constant compiled into pydantic-core, lower on Windows (measured on 2.50.5, CPython
  3.10, 3.12, 3.14 and 3.15). Reading refuses more than 200 levels on both, with a `ValueError` such
  as `recursion limit exceeded at line 1 column 202`, so a value 201 to 254 levels deep writes on
  Linux and does not read back. Without a fallback, a test with 99 to 254 levels passes on Linux and
  fails only on a Windows runner, so a Linux-only check never sees it. That is why `write_json`
  falls back to stdlib `json` on exactly that message, mapping NaN and infinity to `null` first and
  converting a datetime, `Decimal` or set with `to_jsonable_python`: for the same string-keyed data
  it writes the same text as `to_json`, apart from some float exponents (`1e-07` for `1e-7`). Its
  own ceiling is the recursion limit (`RecursionError` past about 500 levels on 3.10 and 3.11, about
  1000 on 3.12 to 3.15, measured on Linux), above the read limit. Pin the fallback with a test that
  writes 300 levels and reads the file back with `json.loads`: it reaches the fallback on every OS,
  so a reworded message fails on Linux too.

- **Reading a large JSON array one element at a time without a new dependency** (the table row
  above): open the file in binary mode and read chunks through
  `codecs.getincrementaldecoder("utf-8")()` into a `str` buffer, so a character split across two
  chunks still decodes; pass `final=True` on the read that hits end of file, or a file cut inside a
  character ends without an error. `raw_decode` skips neither leading whitespace nor the array's
  `[`, `,` and `]`, so step over those yourself (JSON whitespace is space, tab, LF and CR only, not
  `str.isspace()`) and refuse anything else there. At each element call
  `json.JSONDecoder().raw_decode(buf, i)` for its `end`: a `JSONDecodeError` before end of file
  means the element is not complete yet (read more, doubling the read size, and retry), at end of
  file it is a real error; an element ending exactly at the buffer's end before end of file may be a
  cut number, so read more first. A MALFORMED element raises the same `JSONDecodeError`, so without
  a limit the reader keeps reading to the end of the file before it refuses: set a maximum element
  size (a setting, counted in characters) and refuse once `len(buf) - i` exceeds it while the
  element is still incomplete. Deep nesting raises `RecursionError`, not `JSONDecodeError`: catch
  it and refuse with its own message (it is not malformed input). `raw_decode` stops near the
  recursion limit (997 levels at the default 1000 on Python 3.10 and 3.11, 5000 and more from
  3.12), well past pydantic-core's own limit of 200, so the depth to promise is 200 on every minor:
  pydantic-core refuses deeper elements, and its `ValueError` is the refusal. Invalid UTF-8 raises
  `UnicodeDecodeError` from the decoder: map it to the same refusal. Then yield
  `loads_strict(buf[i:end])` (the adapter in the note above) and advance `i`; drop the consumed
  prefix only when reading the next chunk (`buf = buf[i:] + new`), never per element, which would
  copy the buffer once per record. A value `raw_decode` accepts but the adapter refuses (`NaN`,
  `Infinity`, `1e400`, a lone surrogate) raises from it, as a whole-document parse would. Peak
  memory is the buffer, bounded by the maximum element size, whatever the record count; prove it
  with peak RSS at two file sizes, plus one file whose FIRST element is malformed. Holding the
  whole file as one `str` instead grows with the file. Each element is parsed twice (stdlib, then
  pydantic-core): that buys pydantic-core's exact records, not speed.

- Prefer a library over an external command-line tool: `httpx2` instead of shelling out to
  `curl`, stdlib/`pydantic_core` instead of `jq`, `re`/stdlib instead of `grep`/`sed`. Libraries are
  the same on every OS; external commands may be missing or take different flags on Windows.
- Reach for stdlib when no third-party library is warranted (small glue, no hot path): the
  point is "best tool", not "most dependencies".
- Logging and CLI framework are deliberately left to each project's own conventions rather
  than prescribed here.
- **When a project uses click, declare an OUTPUT path as
  `click.Path(..., writable=True, readable=False)`** (the same under `rich-click`). `readable`
  defaults to `True`, and for a target that already exists click runs `os.access(path, os.R_OK)`
  and exits 2 with `Path '...' is not readable.` (`File '...'` when `dir_okay=False`), so a target
  the user may write but not read is refused. macOS answers that check for `/dev/stdout` from the
  descriptor's open mode, so `-o /dev/stdout` with stdout on a pipe is refused there (observed in
  macOS CI) while Linux passes, and a Linux-only test never sees it. Pin it with a test that runs
  on every POSIX cell: create the target, `chmod` it to `0o200`, invoke the command with `-o` on it
  and assert exit 0; skip as root (root passes the check) and on Windows (`chmod` cannot make a file
  write-only there). Before a release note says a command works on a platform, confirm the command
  runs there at all.
- **`subprocess` raises a DIFFERENT exception type per OS for the same condition, so never branch
  on which one you got.** A missing `cwd` raises `FileNotFoundError` on POSIX but
  `OSError [WinError 267] "The directory name is invalid"` on Windows, so a
  `FileNotFoundError -> 127 / OSError -> 126` mapping returns two different exit codes for one
  condition - and the POSIX run stays green because POSIX happens to raise the type the code
  expected. Pre-check the path yourself (`Path(cwd).exists()` / `.is_dir()`) and decide the result
  explicitly, then run the missing-path test on Windows before trusting its exit code. Pick the
  pre-check by the code you want for a `cwd` that exists but is a FILE: after `exists()` it still
  reaches `subprocess` and raises `NotADirectoryError` (the 126 path), while `is_dir()` sends it to
  the missing-directory result.
- **On 3.14+, `except A, B:` without parentheses is VALID (PEP 758) and catches both** (so does
  `except* A, B:`). On 3.13 and earlier the same line is a `SyntaxError` under the old Python-2
  `except E, name:` grammar, so it reads like an obvious bug. Check `requires-python` or the
  interpreter and probe with `python -c` before "fixing" it; on 3.14+ adding parentheses is a style
  choice, not a correction.
- **Before importing a stdlib name added after the project's floor, read its own `requires-python`
  in `pyproject.toml`.** `tomllib`, `enum.StrEnum` and `ExceptionGroup` (with `except*`) arrived
  in 3.11 and `typing.override` in 3.12. Such an import passes every local gate on a newer
  interpreter and fails only in the oldest CI cell, often as unrelated-looking pyright-strict
  "partially unknown" errors. Take the version from the docs' "Added in version", not from memory.
  New projects start at `>=3.11`; an existing project's declared floor binds its CI. A name missing
  from an existing module raises plain `ImportError`, not `ModuleNotFoundError` (`from typing import
  override` on 3.11, `from enum import StrEnum` on 3.10), so guard with `except ImportError`, or use
  `typing_extensions.override`; `ExceptionGroup` is a builtin and needs the `exceptiongroup`
  backport; `except*` is syntax no guard can catch, so it means raising the floor. For TOML the
  floor is moot: `tomllib` is read-only and `tomli_w` is third-party, so `rtoml` stays the choice.
  The same floor reaches code you did not write for the project: a test that EXECUTES a CI
  workflow's inline script (extracts a step's `run:` block and runs it with `sys.executable`) runs
  it on the TEST interpreter, the oldest matrix cell included, while CI runs that step on whatever
  its `setup-python` names (often `3.x`). A script importing `tomllib` passes locally and fails
  every 3.10 cell with `ModuleNotFoundError`. Mark such a test
  `pytest.mark.skipif(sys.version_info < (3, 11), reason=...)` with the reason naming the step's
  interpreter, or run the script on an interpreter matching that `setup-python`.
- **Prefixing a docstring with `r` to satisfy ruff D301 changes EVERY escape in it at once.** Written
  non-raw, `\\` is one backslash and `\t`, `\n`, `\u2713` are real escapes; after `r"""` each is
  literal, and only some of the damage is loud. A doctest written for the non-raw form fails
  (`count("a\\tb")` now passes a backslash and a `t`, not a tab). Prose changes silently:
  `%APPDATA%\\vendor` renders with two backslashes, `\u2713` as six characters instead of a check
  mark. And an example can stay green on an input nobody meant: `"a\\nb".split("\\n")` still gives
  `['a', 'b']`, now splitting on a literal backslash-n. So after any conversion, rewrite each escape
  into its raw spelling - halve every `\\`, put the character itself in place of a `\u`/`\N{}`/`\x`
  escape (or reword, where the project bans non-ASCII source). Then prove nothing moved: the
  function's `__doc__` imported from the old source and from the new must be EQUAL, apart from any
  deliberate rewording - a mechanical check that catches all three kinds of damage and scales to
  a sweep of many hits - and run the doctests. Escaping only the offending backslash (`\d` to
  `\\d`) silences Python's invalid-escape warning but NOT D301, which fires on any backslash
  except a `\u`/`\N{}` escape or a line continuation (so a docstring whose only backslashes are
  those needs no `r` at all). ruff offers the `r` prefix only as an UNSAFE fix; never bulk-apply it
  with `--unsafe-fixes`.
- **Pass a computed `re.sub` replacement as a function, not a string.** `re` parses a string
  replacement as a template, so a backslash in dynamic text (file content, a Windows path,
  regex-like prose) raises `re.error` 'bad escape' (`re.PatternError` is its name on 3.13+), or
  silently turns `\1` / `\g<0>` into group references. Write `re.sub(rx, lambda m: text, s)`
  (`Pattern.sub` the same); a literal replacement is fine as a string. Do not run the data through
  `re.escape` to make it a safe template: that escapes punctuation and spaces, which the
  replacement then keeps as stray backslashes. If it must stay a string, double only the
  backslashes (`text.replace("\\", "\\\\")`). A batch loop over many files doing this should be
  idempotent, so a mid-loop crash can simply be re-run.
- **`click.Choice` matches an Enum member by its NAME, not its value**, a `StrEnum` member too:
  `click.Choice(list(Fmt))` with `JSON_OUT = "json"` refuses `json` and takes `JSON_OUT`. Pass the
  values, `click.Choice([m.value for m in Fmt])`, convert with `Fmt(value)` in the command, and pin
  the accepted values in a test. `case_sensitive=False` hides this only where every name equals its
  value apart from case. Measured on click 8.5.1.
- **The `mcp` SDK is heavy to import and pins `pywin32` on Windows.** Importing
  `mcp.server.mcpserver` takes about 0.35 s warm (measured with `mcp` 2.3.0; about 0.8 s cold), more
  than many CLIs need to start. A CLI that adds an `mcp` subcommand loads it lazily, with a click
  group that keeps a table of name, module path and help line. `list_commands` returns the names.
  `get_command` must not import: click calls it for every listed command to print `--help`. So let
  it return a stub, `click.Command(name, help=line)`, or `None` for an unknown name, and let
  `resolve_command`, which click calls only for the command being run, call
  `super().resolve_command(ctx, args)` and swap the stub for the imported command. Overriding
  `format_commands` instead works in plain click only: `rich-click` never calls it. Test in a fresh
  interpreter that `--help` leaves `mcp` out of `sys.modules`. A Nuitka-compiled CLI must include
  that module explicitly, since a computed import is not followed. On Windows `mcp` 2.x requires
  `pywin32>=311; sys_platform == "win32"`, and pywin32 312 ships no free-threaded wheel (no
  `cp314t`/`cp315t`, and no sdist), so a package depending on `mcp` cannot be installed on
  free-threaded CPython on Windows: a CI matrix with Windows x 3.14t/3.15t cells fails at
  resolution. Leave those cells out, or make `mcp` an optional extra.
