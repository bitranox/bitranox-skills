---
name: coding-bash-input-sanitization
description: Use when a Bash script handles untrusted input or writes it into a sink - a file name from find or a glob that holds a newline or starts with a dash, a variable reaching (( )), $(( )), let or [[ -eq ]], read without -r, rm -rf on a path variable that may be empty, eval, bash -c or source built from a value, an unquoted expansion, a value in psql -c, HTML built with echo, curl on a user-supplied URL, or a value written to a log line or a device. Loads alongside bitranox:coding-input-sanitization.
---

# Input sanitization in Bash

Bash mechanisms for the input-sanitization rules. Where the boundary is, the two directions
(validate on the way in, escape at the sink), the differential-parser rule and the common
mistakes live in `bitranox:coding-input-sanitization`: load it alongside this skill. This skill
adds what Bash evaluates in a value that reads like plain data, and the call for each sink. Quoting
and expansion syntax: `bitranox:coding-bash-reference`. It ships no scripts.

Every behaviour stated as measured here ran on GNU bash 5.3.9, jq 1.8.1, curl 8.18.0 and psql 18.6
against PostgreSQL 18 on Linux (glibc).

## On the way IN

- **Check a number as text before any arithmetic context reads it.** `(( ))`, `$(( ))`, `let`,
  the `-eq`/`-lt`/`-gt` tests of `[[ ]]` and an array index evaluate their operand as an
  arithmetic expression, and an array subscript inside that expression runs command substitution:
  with `x='a[$(cmd)]'`, both `(( x > 0 ))` and `[[ $x -eq 1 ]]` run `cmd` (measured). Match the raw
  string first, cap its length (Bash integers wrap silently: `$(( 99999999999999999999 ))` printed
  7766279631452241919), and force base 10 (`08` is an error as octal):

  ```bash
  if [[ ! $count =~ ^[[:digit:]]{1,18}$ ]]; then
      printf 'error: count must be 1-18 digits\n' >&2; exit 2
  fi
  count=$(( 10#$count ))
  ```

- **A range in a `=~` pattern follows the locale.** Under `en_US.UTF-8` and `de_AT.UTF-8`,
  `^[0-9]{1,18}$` accepted Arabic-Indic digits, full-width digits and a superscript two, and
  `[a-z]` accepted an o with umlaut; under `C` and `C.UTF-8` neither did (measured), so a test run
  under `LC_ALL=C` does not show it. Write `[[:digit:]]` for a digit (ASCII only in all four), and
  run a check that needs any other range in a function that sets `local LC_ALL=C`.
- **A file name is untrusted input.** Read file lists NUL-separated, as the house rules in
  `bitranox:coding-bash-clean-architecture` require. A name can hold any byte but NUL, a newline
  included, and can start with `-`: a glob in a directory holding a file named `-n` yields `-n`
  (measured), which a command then reads as an option. Expand as `./*`, or put `--` before the
  operands. The body of a `find | while` loop runs in a subshell, so feed it with
  `done < <(find ... -print0)` when it must set a variable the script reads afterwards.
- **Read a line with `IFS= read -r`.** Without `-r`, `read` drops each backslash (`a\tb` arrives as
  `atb`, measured); without `IFS=` it strips leading and trailing blanks.
- **An empty path variable is the root.** Behind the house rule on guarded destructive operations
  (same skill), expand the path as `${dir:?}`, which aborts on an empty or unset variable, so
  `rm -rf -- "${dir:?}"/*` cannot become `rm -rf /*`.

## On the way OUT

### SQL

Feed the query to `psql` on stdin and pass each value as a psql variable, quoted by psql as
`:'name'`; never interpolate a value into the SQL text:

```bash
psql -X -v ON_ERROR_STOP=1 -v name="$name" <<'SQL'
select id from customer where name = :'name';
SQL
```

psql does not interpolate variables in a `-c` string: `-c "select :'n'"` failed with a syntax
error at `:`, while the same line on stdin returned the value `o'x; drop table t` intact
(measured). The quoted here-document delimiter (`<<'SQL'`) keeps Bash from expanding anything in
the query.

### HTML / templates

Bash has no autoescaping template. Escape each value with jq, never with a hand-written `sed`:
`jq -rn --arg v "$value" '$v|@html'` turned `<'"&>` into `&lt;&apos;&quot;&amp;&gt;` (measured).

### Shell / subprocess

- Quote every expansion (`"$var"`, `"${args[@]}"`) and build a command as an array, never as a
  string: `cmd=(curl --max-time 10 -- "$url"); "${cmd[@]}"`.
- Put `--` before operands that come from outside: `rm -- "$f"`, `grep -- "$pattern" "$file"`.
- Never run `eval`, `bash -c "$string"` or `source "$file"` on a value from outside. Dispatch from
  an allowlist instead: `case $action in start | stop) "uc__$action" ;; *) exit 2 ;; esac`.
- Hand a value to a child shell as an argument, not inside its script:
  `bash -c 'printf "%s\n" "$1"' _ "$value"`. `ssh` joins its arguments into one remote shell line,
  so quote each one with `printf '%q'` (`a b;c$(x)` became `a\ b\;c\$\(x\)`, measured); that
  quoting is valid for a Bash on the remote side only.

### File path

Resolve, then compare against the resolved base:

```bash
base=$(realpath -m -- "$base_dir")
target=$(realpath -m -- "$base/$name")
[[ $target == "$base"/* ]] || { printf 'error: %q leaves %s\n' "$name" "$base" >&2; exit 2; }
```

`realpath -m` resolves `..` without requiring the path to exist: `/srv/base/../../etc/passwd`
became `/etc/passwd` (measured with GNU coreutils 9.7 and uutils 0.10.0). `-m` is a coreutils
option: on macOS wrap it in the adapter the house rules in `bitranox:coding-bash-clean-architecture`
prescribe for GNU and BSD differences.

### Deserialization

Never `source` or `eval` a data file: a `config.env` that is sourced runs every command in it.
Read `key=value` lines with `while IFS='=' read -r key value` against an allowlist of keys, or
parse JSON with `jq` (`jq -r '.port' config.json`), and check each value as on the way in.

### Outbound URL (SSRF)

Bash has no URL type. Refuse every URL that does not match one strict pattern, then compare the
host against an allowlist:

```bash
url_host() {
    local LC_ALL=C url=$1 host
    [[ $url =~ ^https://([a-z0-9.-]+)(:[0-9]{1,5})?(/[^[:space:]]*)?$ ]] || return 1
    host=${BASH_REMATCH[1]}
    printf '%s\n' "${host%.}"
}
host=$(url_host "$url") || exit 2
```

The pattern refused `https://evil@good.example/`, `file:///etc/passwd`, a path with a space, an
upper-case host and a host with a non-ASCII letter, and accepted `https://good.example./` as
`good.example` (measured); without `LC_ALL=C` the non-ASCII host passed under `en_US.UTF-8`. Fetch
with `curl --proto '=https' --proto-redir '=https' --max-redirs 0`: `--proto '=https'` refused a
`file://` URL with "Protocol "file" disabled" (measured).

### Log / response header

Strip control characters, CR and LF included, before writing a value into a log line or a
header: `clean=${value//[[:cntrl:]]/}` turned `a\r\nb\x07c` into `abc` (measured).

### Device command stream

Refuse rather than strip: `[[ $field == *[[:cntrl:]]* ]] && exit 2` before a field reaches a
printer or device port, as the generic rule says.

## Checklist (Bash)

- [ ] A number matched against `^[[:digit:]]{1,18}$` before any arithmetic context; `10#` applied
- [ ] Any other range in a `=~` pattern checked under `local LC_ALL=C`
- [ ] File lists NUL-separated; globs as `./*` or after `--`; every line read with `IFS= read -r`
- [ ] Every expansion quoted; commands built as arrays; no `eval`, `bash -c "$x"` or `source` of
      data
- [ ] Destructive commands guarded, on `${var:?}` paths, with `--dry-run`
- [ ] SQL on stdin with psql variables (`:'name'`), never inside `-c`
- [ ] Paths resolved with `realpath -m`, then prefix-checked against the resolved base
- [ ] Outbound URLs matched, host allowlisted, fetched with `--proto '=https'` and no redirects
- [ ] Control characters stripped before a log line, refused before a device stream

## See also

`bitranox:coding-input-sanitization` (the rules these mechanisms serve),
`bitranox:coding-bash-reference` (quoting, expansions, `read`, `printf %q`),
`bitranox:coding-bash-clean-architecture` (where the boundary sits in a script: the CLI adapter),
`bitranox:process-test-design` (the adversarial input battery).
