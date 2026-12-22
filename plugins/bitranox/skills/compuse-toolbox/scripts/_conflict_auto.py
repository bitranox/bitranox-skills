# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Decide whether one diff3 conflict hunk has a resolution that follows from its three sides.

Not a tool: conflict_resolve's `auto` rules import it. PURE, no I/O. `judge` returns the shape it
recognised and the lines, or no shape and the reason.

    identical   both sides are the same lines
    subset      nothing in base, and one side is the other plus whole items around it
    add-add     nothing in base, and each side adds whole items the other neither defines nor uses

An ITEM is a line this module recognises as complete in itself together with the deeper lines
below it: a definition, an import, a plain assignment or key, a list entry, a Markdown bullet or
table row, or a section when both sides open with one.

Decisions, each pinned by a test in test_conflict_resolve_auto.py:

- Recognition is POSITIVE: a line that is not a known item refuses the hunk. A list of known-bad
  lines was tried first and let through `else:`, `finally:`, a second `return`, `#ifdef` and `/*`,
  each of which attached itself to the other side's code. Reopen if: never widen by exclusion; add
  the item form that was refused needlessly.
- Only a plain diff3 hunk may be judged. git's `merge` and `zdiff3` styles move lines both sides
  share out of the hunk, so two added tests under one `#[test]` line read as two bare functions,
  and keeping both leaves the second without its attribute. The caller proves the style.
- subset needs the smaller side as one unbroken block and the rest as items: `go()` against
  `#ifdef DEBUG / go() / #endif` holds every line in order and is still a different change.
- A side may not start in the middle of a block, end in a decorator, attribute or comment, or end
  in a line that opens a block: the neighbour would take what belongs elsewhere.
- Both sides must define different names, share no item, and not use each other's names, since the
  order the two are written in would then matter. A name counts as used inside a string or a
  comment too (`"$HOME"`, a forward reference): telling those apart needs a parser per language.
- An import defines the names it BINDS, not its module: `from a import x` against `from b import x`
  is one name bound twice. `import *` binds names nobody can list, so it is refused.
- A list entry, table row, bold bullet or release heading is named by its KEY (`DEBUG=1` and
  `DEBUG=2` are one variable, `my_pkg` and `my-pkg` one package), or both values are kept.
- Two different kinds of entry (`- a: 1` beside `- b`), a member without its closing comma, and a
  field without a default beside one with a default are refused: each half is valid, the sum is not.
- The same number given to two macros, enum members or CONSTANTS is refused. Measured: a merge had
  each side add a flag as `(1u << 4)`, and the committed merge had to renumber one of them. A
  lower-case `retries = 1` shares numbers all the time. Numbers are compared by value, so `0x10` and
  `(1 << 4)` are the same.
- A hunk with a base is refused unless both sides made the same change. Merging edits of different
  base lines was tried: over 47 repositories it placed 2 of about 137 resolvable hunks, and three
  reviews kept finding wrong merges in it (one number for two names, a lost comma, a key added
  twice, a line under another parent). Reopen if: a language's own parser compares the result.
- Only the file types in `_SUFFIXES` are judged by items. A stylesheet, a query or a template read
  by the rules for data files lost the separator between two additions.
- `struct foo *get(` defines `get`; an `impl` is named without its paths, a Go method without the
  `*` of its receiver; names in data files are compared without case. Each let one name in twice.
- Two hunks that add one top-level name, one on each side, are refused (`clash`).
- Accepted limits. git may have merged a definition of the same name outside every hunk. A line one
  side moved and the other deleted reads as a plain addition. Two added assignments that read one
  stream (`a = f.read(1)`, `b = f.read(2)`) are kept in the order the rule names. Reopen if
  `judge` is ever given the whole three versions.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from enum import StrEnum

__all__ = ["Shape", "Verdict", "clash", "judge", "language_of"]


class Shape(StrEnum):
    """A hunk whose resolution follows from its sides."""

    IDENTICAL = "identical"
    SUBSET = "subset"
    ADD_ADD = "add-add"


@dataclass(frozen=True)
class Verdict:
    """`shape` with the resolved lines in `parts` (two parts for add-add: ours, theirs), or no
    shape and the `reason` it was refused."""

    shape: Shape | None
    parts: list[list[str]] = field(default_factory=list)
    reason: str = ""


class _Kind(StrEnum):
    """What a recognised line is."""

    DEFINE = "define"
    VALUE = "value"  # an assignment, a macro, a key, a requirement: one line that keeps its key
    IMPORT = "import"
    ENTRY = "entry"  # a list entry, a bullet, a table row


@dataclass(frozen=True)
class _Item:
    """`name` identifies the item; `key` is what an edit of the line must keep; `value` is its
    number when that is an identity; `binds` are the names it brings into scope. `form` is how it
    is separated from its neighbours, and `default` whether an annotated name has a value."""

    kind: _Kind
    name: str
    key: str
    value: str = ""
    binds: frozenset[str] = frozenset()
    form: str = ""
    default: bool | None = None


@dataclass(frozen=True)
class _Side:
    """One addition, read into its items; `level` is the heading level when it is whole sections."""

    indent: str
    items: list[_Item]
    text: str
    level: int | None = None


class _NotItems(Exception):
    """A side that is not a run of whole items; the message says why."""


_SUFFIXES = {
    "py": (".py", ".pyi"),
    "rs": (".rs",),
    "md": (".md", ".markdown", ".mdx"),
    "c": (".c", ".h", ".cc", ".cpp", ".cxx", ".hh", ".hpp", ".java", ".js", ".jsx", ".mjs", ".ts",
          ".tsx", ".go", ".cjs", ".mts", ".cts"),
    "": (".yml", ".yaml", ".toml", ".json", ".ini", ".cfg", ".env", ".sh", ".bash", ".txt",
         ".lock"),
}


def language_of(suffix: str) -> str:
    """The `lang` for `judge` from a file's extension; "" for data files and shell, "other" for a
    type whose items this module does not know.

    Examples:
        >>> language_of(".PY"), language_of(".toml"), language_of(".css")
        ('py', '', 'other')
    """
    return next((lang for lang, known in _SUFFIXES.items() if suffix.lower() in known), "other")


# Per language: what to skip whole, so a bracket or a name inside it is not counted. An opener
# these leave behind (_UNCLOSED) means the side is cut inside a string or comment.
_ONE_LINE_STRING = r'"(?:\\.|[^"\\\n])*"' + r"|'(?:\\.|[^'\\\n])*'"
_SKIP = {
    "py": re.compile(r'"""(?:\\.|[^\\])*?"""' + r"|'''(?:\\.|[^\\])*?'''|" + _ONE_LINE_STRING
                     + r"|#[^\n]*", re.DOTALL),
    "rs": re.compile(r'//[^\n]*|/\*.*?\*/|r(#*)".*?"\1|"(?:\\.|[^"\\])*"'
                     + r"|'(?:\\[^\n]{1,10}?|[^'\\\n])'", re.DOTALL),
    "c": re.compile(r"//[^\n]*|/\*.*?\*/|`(?:\\.|[^`\\])*`|" + _ONE_LINE_STRING, re.DOTALL),
    "": re.compile(_ONE_LINE_STRING + r"|(?:(?<=\s)|^)#(?!\s*define\b)[^\n]*", re.MULTILINE),
}
_UNCLOSED = {"py": re.compile("[\"']"), "rs": re.compile(r'"|/\*|\*/'), "c": re.compile(r"/\*|\*/|`"),
             "": re.compile(r"\"|(?<!\w)'|'(?!\w)")}  # `don't` in a plain YAML value opens nothing
_PAIRS = {")": "(", "]": "[", "}": "{"}

# A word that makes its line part of a flow of statements, whatever follows it.
_FLOW = frozenset(
    "if else elif for while with try except finally case default switch match catch do return raise "
    "throw break continue goto yield pass del assert await new delete go defer then fi done esac "
    "loop unless until end begin when in".split())
_WORD = re.compile(r"([A-Za-z_]+)\b")
_MODIFIERS = (r"(?:(?:pub(?:\([^)]*\))?|async|unsafe|export|default|static|abstract|final|public"
              r"|private|protected|extern(?:\s+\"[^\"]*\")?)\s+)*")
_DEFINES = re.compile(
    _MODIFIERS + r"(?:(?:def|class|fn|struct|enum|union|trait|mod|function|interface|macro_rules!)"
    r"\s+([\w$]+)|(?:type|const|static|let|var)\s+(?:mut\s+)?([\w$]+)\s*(?=[:=<]))")
_GO_FUNC = re.compile(r"func\s*(?:\(\s*(?:\w+\s+)?([^)]*)\)\s*)?(\w+)\s*[\[(]")
# `struct foo *get(`, `enum mode m = ...`: a type in use, not its definition.
_TYPED = re.compile(r"(?:\w+\s+)*(?:struct|enum|union|class)\s+[\w:]+(?:\s*[*&]+\s*|\s+)"
                    r"(?!(?:extends|implements|final|permits)\b)[\w*&]")
_GO_TYPE = re.compile(r"type\s+(\w+)\s+(?:struct|interface)\b")
_LISTS_NOTHING = re.compile(r"\*\s*(?:[;,}]|$)|\bnamespace\b")  # an import of names nobody can list
_IMPL = re.compile(r"(?:unsafe\s+)?impl\b[^;]*\{")
# `int f(void) {`, `static T *f(int a,`: at least one type word, then the name and its bracket.
_C_FUNC = re.compile(r"(?:[\w:<>,*&\[\]~$]+\s+)+[*&]*([\w:~$]+)\s*\(")
_BARE_FUNC = re.compile(r"([\w$-]+)\s*\(\)\s*\{")  # shell, and a method with no parameters
_MACRO = re.compile(r"#\s*define\s+(\w+)")
_ASSIGNS = re.compile(r"[\"']?([\w.$-]+)[\"']?\s*(?::(?![:=])|=(?![=>~]))\s*(.*)")
_REQUIRES = re.compile(r"([A-Za-z0-9][\w.-]*)\s*(?:\[[^\]]*\])?\s*(?:[<>~!=]=|[<>@])")
_STRING_ENTRY = re.compile(r"([\"'])([^\"']*)\1,$")
_BARE_ENTRY = re.compile(r"[\w.:$-]+,$")
_VARIANT = re.compile(r"[A-Z]\w*\s*(?:\(.*\)|\{.*\}),$")
_IMPORT = {
    "py": re.compile(r"import\s+\w|(from\s+[\w.]+)\s+import\b"),
    "rs": re.compile(r"(?:pub(?:\([^)]*\))?\s+)?use\s+[\w:{]"),
    "c": re.compile(r"#\s*include\b|(?:import|using)\s+[\w{*\"'].*"),
}
_BULLET = {"md": re.compile(r"[-*+]\s+\S|\|(?!\s*:?-+:?\s*\|).*\|$"), "": re.compile(r"-\s+\S")}
_ATTACHES = {
    "py": re.compile(r"[@#]"),
    "rs": re.compile(r"#!?\[|//|/\*.*\*/$"),
    "c": re.compile(r"@|//|/\*|\*/|\*(?:\s|$)|\[\[?\w[^=]*\]$"),
    "": re.compile(r"#|//"),
}
_HEADING = {"md": re.compile(r"(#{1,6})\s+\S"), "": re.compile(r"()\[\[?[\w.\"' :/-]+\]\]?\s*(?:#.*)?$")}
_FENCE = re.compile(r"\s*(?:```|~~~)")
_CLOSES = re.compile(r"[)\]}]")
_USED_WORD = re.compile(r"\w+")
# What a line cannot end in without going on in the next one.
_GOES_ON = {"": re.compile(r"(?:&&|[|\\:=>])$"), "py": re.compile(r"[\\:=+*/%&|^<>.,-]$|\b(?:and|or|not|in|is)$"),
            "rs": re.compile(r"[)=+*/%&|^<>?:.-]$"), "c": re.compile(r"[)=+*/%&|^<>?:.\\-]$")}
_DECLARES = re.compile(r"(?:\w+\s+)*(?:let|const|var|static|type)\s")
_OBJECT_METHOD = re.compile(r"(?:async|get|set)\s+(?!function\b)")
_DEFAULT_EXPORT = re.compile(r"export\s+default\b")
_NOT_BOUND = frozenset("import from use pub crate super as type typeof static using namespace include mut".split())
# `DEBUG=1`, `httpx>=2`, `8080:80`, `uses: a@v1`: the part before the value names the entry.
_ENTRY_KEY = re.compile(r"(.+?)\s*(?:[<>~!=]=?|@|:(?![\s/])).*")
_VERSION = re.compile(r"\d+\.\d+[\w.+-]*")
_SHIFT = re.compile(r"(\w+)<<(\w+)")


def _skipped(text: str, lang: str) -> str:
    return _SKIP[lang].sub(" ", text) if lang in _SKIP else text


def _bare(line: str, lang: str) -> str:
    """`line` without its comments: a trailing one must not hide a comma or a number."""
    if lang not in _SKIP:
        return line
    return _SKIP[lang].sub(lambda m: "" if m[0][0] == "#" or m[0][:2] in ("//", "/*") else m[0], line).strip()


def _balanced(text: str, lang: str) -> bool:
    if lang == "md":
        return sum(1 for line in text.splitlines() if _FENCE.match(line)) % 2 == 0
    rest = _skipped(text, lang)
    if _UNCLOSED[lang].search(rest):
        return False
    stack: list[str] = []
    for ch in rest:
        if ch in "([{":
            stack.append(ch)
        elif ch in _PAIRS and (not stack or stack.pop() != _PAIRS[ch]):
            return False
    return not stack


def _indent(line: str) -> str:
    return line[:len(line) - len(line.lstrip(" \t"))]


def _integer(text: str) -> int | None:
    try:
        return int(re.sub(r"(?i)(?<=[0-9a-f])(?:u|l|ul|ll|ull|[ui](?:8|16|32|64|128|size))$", "", text), 0)
    except ValueError:
        return None


def _number(text: str) -> str:
    """`text` as one spelling per number, so `(1u << 4)`, `0x10` and `16` are the same; "" for none."""
    text = "".join(text.split()).rstrip(",;")
    while text.startswith("(") and text.endswith(")"):
        text = text[1:-1]
    shift = _SHIFT.fullmatch(text)
    parts = [_integer(x) for x in (shift.groups() if shift else (text,))]
    if None not in parts and (len(parts) == 1 or parts[1] < 1024):
        return str(parts[0] << parts[1] if shift else parts[0])
    return text if re.search(r"\d", text) else ""


def _bound(text: str, lang: str) -> frozenset[str]:
    """The names the import `text` brings into scope."""
    if lang == "py":
        if "*" in text:
            raise _NotItems("imports every name of a module")
        _module, _import, names = text.rpartition("import") if text.startswith("from") else ("", "", text)
        text = re.sub(r"\w+(?:\.\w+)*\s+as\s+", "", names)
        text = re.sub(r"\.\w+", "", text)
    elif _LISTS_NOTHING.search(text):
        raise _NotItems("imports every name of a module")
    elif "self" not in text:
        text = re.sub(r"\w+\s*(?:::|\.)|\w+\s+as\s+", " ", _SKIP["c"].sub(" ", text))
    return frozenset(_USED_WORD.findall(re.sub(r"#\s*include.*", "", text))) - _NOT_BOUND


def _defined(line: str, lang: str, deep: bool) -> _Item | None:
    """`line` as a definition. `deep`: it is indented, where C code also holds calls."""
    m = (_GO_TYPE.match(line) if lang == "c" else None) or _DEFINES.match(line)
    if m and lang != "md" and not (lang == "c" and _TYPED.match(line)):
        name = next(x for x in m.groups() if x)
        if _DECLARES.match(line) and line.endswith(","):
            return None  # `let a = 1,` goes on in the next line
        if m.group(1) is None and name.isupper():
            return _Item(_Kind.VALUE, name, name, _number(line.partition("=")[2]))
        only = {"export default"} if _DEFAULT_EXPORT.match(line) else set()
        return _Item(_Kind.DEFINE, name, "", binds=frozenset({name} | only))
    if lang == "rs" and _IMPL.match(line):
        return _Item(_Kind.DEFINE, " ".join(re.sub(r"(?:\w*::)+|\bunsafe\b", "", line).split()), "")
    if lang == "c":
        go = _GO_FUNC.match(line)
        if go:
            return _Item(_Kind.DEFINE, ".".join(x.lstrip("*") for x in go.groups() if x), "")
        if deep and (_OBJECT_METHOD.match(line) or _BARE_FUNC.match(line)):
            return None  # in an object literal it needs a comma that a class forbids
        func = _C_FUNC.match(line)
        if func and func.group(1) not in _FLOW and (line.endswith("{") or not deep):
            return _Item(_Kind.DEFINE, func.group(1), "")
    if lang in ("", "c") and (m := _BARE_FUNC.match(line)):
        return _Item(_Kind.DEFINE, m.group(1), "")
    return None


def _assigned(line: str, lang: str) -> _Item | None:
    macro = _MACRO.match(line)
    if macro and lang in ("", "c"):
        return _Item(_Kind.VALUE, macro.group(1), macro.group(1), _number(line[macro.end(1):]))
    if lang == "rs":
        line = re.sub(r"^pub(?:\([^)]*\))?\s+", "", line)  # a field
    m = _ASSIGNS.match(line)
    if m is None or lang == "md":
        return None
    # `label:` in C and `lambda:`-like openers in Python carry no value; a YAML key may.
    if not m.group(2) and lang != "":
        return None
    return _assignment(m, line, lang)


def _assignment(m: re.Match[str], line: str, lang: str) -> _Item:
    name, comma = m.group(1), line.endswith(",")
    annotated = lang == "py" and line[m.end(1):].lstrip().startswith(":") and line[0] not in "\"'"
    unseparated = not comma and (line[0] == '"' or (lang == "c" and line[-1] != ";")
                                 or (lang == "py" and line[0] == "'"))
    numbered = name.isupper() or (comma and "=" in line)
    return _Item(_Kind.VALUE, name, name, _number(line.partition("=")[2]) if numbered else "",
                 form="comma" if comma else "open" if unseparated else "",
                 default="=" in m.group(2) if annotated else None)


def _package(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _entry_name(text: str, lang: str) -> str:
    """What identifies a list entry: two entries with one name and two values are one setting."""
    if lang == "md":
        if text.startswith("|"):
            return text.split("|")[1].strip()
        bold = re.match(r"[-*+]\s+(\*\*.+?\*\*)", text)
        return bold.group(1).replace(":", "") if bold else " ".join(text.split())
    text = re.sub(r"^-\s+", "", text).strip("\"'")
    keyed = _ENTRY_KEY.fullmatch(text)
    return keyed.group(1).strip("\"' ") if keyed else " ".join(text.split())


def _entry(line: str, lang: str) -> _Item | None:
    m = _STRING_ENTRY.match(line)
    if m:
        package = _REQUIRES.match(m.group(2))
        name = _package(package.group(1)) if package else _entry_name(m.group(2), lang)
        return _Item(_Kind.VALUE if package else _Kind.ENTRY, name, name if package else "", form="string")
    if _BARE_ENTRY.match(line) or (lang == "rs" and _VARIANT.match(line)):
        return _Item(_Kind.ENTRY, re.split(r"[\s({,]", line)[0], "", form="name")
    bullet = _BULLET.get(lang)
    if bullet and bullet.match(line):
        return _Item(_Kind.ENTRY, _entry_name(line, lang), "", form="row" if line[0] == "|" else "bullet")
    return None


def _item(line: str, lang: str, deep: bool = False, below: str = "") -> _Item | None:
    """What a stripped line is, or None when it is nothing this module can place. `below`: the
    deeper lines under it, which hold the names of an import written over several lines."""
    line = _bare(line, lang)
    imports = _IMPORT.get(lang)
    if imports and (m := imports.match(line)):
        name = " ".join(line.split())
        return _Item(_Kind.IMPORT, name, (m.group(1) or "") if m.groups() else "",
                     binds=_bound(line + " " + "".join(_bare(x, lang) + " " for x in below.splitlines()), lang) | {name})
    word = _WORD.match(line)
    if lang != "md" and word and word.group(1) in _FLOW:
        # `default` and `new` also start a definition or name a key.
        return _defined(line, lang, deep) if word.group(1) == "default" else None
    if lang == "" and (m := _REQUIRES.match(line)):
        return _Item(_Kind.VALUE, _package(m.group(1)), _package(m.group(1)))
    return _defined(line, lang, deep) or _assigned(line, lang) or _entry(line, lang)


def _section_name(line: str, lang: str) -> str:
    line = " ".join(_bare(line, lang).split())
    version = _VERSION.search(line) if lang == "md" else None
    return version.group(0) if version else line


def _sections(top: list[str], lang: str) -> tuple[int, list[_Item]] | None:
    """The level and the sections a side consists of, or None when it holds none."""
    heading = _HEADING.get(lang)
    found = [(m.group(1), line) for line in top if heading and (m := heading.match(line))]
    if not found:
        return None
    if heading is None or not heading.match(top[0]):
        raise _NotItems("opens a section after other lines")
    if any(len(mark) < len(found[0][0]) for mark, _line in found):
        raise _NotItems("closes the section it starts in")
    return len(found[0][0]), [_Item(_Kind.ENTRY, _section_name(line, lang), "") for _mark, line in found]


def _read_side(side: list[str], lang: str) -> _Side:
    """`side` as a run of whole items; _NotItems when it is not one."""
    text = "".join(side)
    lines = [line for line in side if line.strip()]
    if not lines:
        return _Side("", [], text)
    if not _balanced(text, lang):
        raise _NotItems("is not self-contained (its brackets or quotes do not close)")
    first = _indent(lines[0])
    if any(not line.startswith(first) for line in lines):
        raise _NotItems("starts in the middle of a block")
    blocks: list[tuple[str, str]] = []
    for line in lines:
        if _indent(line) == first:
            blocks.append((line.strip(), ""))
        else:
            blocks[-1] = (blocks[-1][0], blocks[-1][1] + line)
    sections = _sections([line for line, _below in blocks], lang)
    if sections is not None:
        return _Side(first, sections[1], text, level=sections[0])
    items = _read_items(blocks, lang, deep=bool(first))
    last = _bare(lines[-1].strip(), lang)
    whole = (lang == "py" and last[-1] == ",") or (last.startswith("#") and last[-1] != "\\")
    if lang in _GOES_ON and _GOES_ON[lang].search(last) and not whole:
        raise _NotItems("ends in a line that belongs to what follows (%r)" % last[:80])
    return _Side(first, items, text)


def _read_items(blocks: list[tuple[str, str]], lang: str, *, deep: bool) -> list[_Item]:
    items: list[_Item] = []
    attached = ""
    opened = False
    attaches = _ATTACHES.get(lang)
    for line, below in blocks:
        item = None if len(line) > 1000 else _item(line, lang, deep, below)
        if item is not None:
            items.append(item)
            attached, opened = "", True
        elif attaches and attaches.match(line):
            attached, opened = line, True
        elif not (opened and (_CLOSES.match(line) or line == "{") and not _FLOW & set(re.findall(r"\w+", line))):
            raise _NotItems("holds a line that is not a whole item (%r)" % line[:80])
        elif items and items[-1].form in ("", "open") and _bare(line, lang)[-1:] in (",", ";"):
            items[-1] = replace(items[-1], form="comma" if _bare(line, lang)[-1] == "," else "")
    unseparated = next((x.name for x in items if x.form == "open"), None)
    if unseparated is not None:
        raise _NotItems("holds %r with no comma after it" % unseparated)
    if attached:
        raise _NotItems("ends in a line that belongs to what follows (%r)" % attached[:80])
    return items


def _names(items: list[_Item]) -> set[str]:
    return {name for x in items for name in (x.binds or {x.name})}


def _shared(one: _Side, other: _Side, lang: str) -> set[str]:
    """The names both sides define; data files are read by parsers that may ignore case."""
    names = [{x.casefold() if lang == "" else x for x in _names(side.items)} for side in (one, other)]
    return names[0] & names[1]


def _uses(items: list[_Item], text: str, lang: str) -> str:
    """The name in `items` that `text` mentions, in a string or comment too; empty when none."""
    if lang == "md":
        return ""
    words = set(_USED_WORD.findall(text))
    for name in sorted(_names(items)):
        # The set answers for nearly every name, so two long lists do not cost their product.
        parts = _USED_WORD.findall(name)
        if parts and words.issuperset(parts) and re.search(r"(?<!\w)%s(?!\w)" % re.escape(name), text):
            return name
    return ""


def _why_not_both(one: _Side, other: _Side, lang: str) -> str:
    """Why two runs of items cannot simply both be kept; empty when they can."""
    if not one.items or not other.items:
        return ""
    if one.indent != other.indent:
        return "the two additions sit at different indentation"
    if (one.level is None) != (other.level is None):
        return "one side opens a section, and the other side's lines would land in it"
    shared = _shared(one, other, lang)
    if shared:
        return "both sides add %r" % min(shared)
    values = {x.value for x in one.items if x.value} & {x.value for x in other.items if x.value}
    if values:
        return "both sides give the same number to different names (%r)" % min(values)
    if one.level is not None:
        return "" if one.level == other.level else "the two sections are of different levels"
    if len({x.form for x in one.items + other.items}) > 1:
        return "the two sides add different kinds of entry"
    if {x.default for x in one.items + other.items} >= {True, False}:
        return "a name without a default would follow one with a default"
    used = _uses(one.items, other.text, lang) or _uses(other.items, one.text, lang)
    return "one side uses %r, which the other side adds" % used if used else ""


def _why_not_kept(pieces: list[tuple[str, list[str]]], lang: str) -> str:
    """Why these additions cannot be written one after the other; empty when they can."""
    sides: list[_Side] = []
    for who, lines in pieces:
        try:
            sides.append(_read_side(lines, lang))
        except _NotItems as exc:
            return "%s %s" % (who, exc)
    for i, one in enumerate(sides):
        for other in sides[i + 1:]:
            if reason := _why_not_both(one, other, lang):
                return reason
    return ""


def _around(outer: list[str], inner: list[str]) -> tuple[list[str], list[str]] | None:
    """The lines of `outer` before and after `inner`, when it holds that as one block."""
    for at in range(len(outer) - len(inner) + 1):
        if outer[at:at + len(inner)] == inner:
            return outer[:at], outer[at + len(inner):]
    return None


def _added(ours: list[str], theirs: list[str], lang: str) -> Verdict:
    for big, small in ((theirs, ours), (ours, theirs)):
        around = _around(big, small)
        if around is not None:
            reason = _why_not_kept([("the longer side", around[0]), ("the shared part", small),
                                    ("the longer side", around[1])], lang)
            return Verdict(None, reason=reason) if reason else Verdict(Shape.SUBSET, [big])
    reason = _why_not_kept([("ours", ours), ("theirs", theirs)], lang)
    return Verdict(None, reason=reason) if reason else Verdict(Shape.ADD_ADD, [ours, theirs])


def judge(ours: list[str], base: list[str], theirs: list[str], lang: str = "") -> Verdict:
    """The resolution of one plain-diff3 hunk that follows from its sides, or why there is none.

    Args:
        ours: The `<<<<<<<` side's lines, terminators kept.
        base: The `|||||||` section's lines; empty when both sides only added.
        theirs: The `>>>>>>>` side's lines.
        lang: What `language_of` gives for the file.

    Examples:
        >>> judge(["b\\n"], ["a\\n"], ["b\\n"]).shape.value
        'identical'
        >>> judge(["x = 2\\n"], ["x = 1\\n"], ["x = 3\\n"]).reason
        'both sides changed the base lines'
    """
    if ours == theirs:
        return Verdict(Shape.IDENTICAL, [ours])
    if base:
        return Verdict(None, reason="both sides changed the base lines")
    if lang == "other":
        return Verdict(None, reason="what a whole item is in this file type is not known")
    return _added(ours, theirs, lang)


def clash(hunks: list[tuple[list[str], list[str]]], lang: str) -> tuple[int, int, str] | None:
    """Two add-add hunks (indexes into `hunks`, each `(ours, theirs)`) that add one top-level name
    from different sides, with that name; None when there are none."""
    seen: tuple[dict[str, int], dict[str, int]] = ({}, {})
    for at, sides in enumerate(hunks):
        if lang == "md" or any(_indent(line) for side in sides for line in side[:1]):
            continue
        for which, lines in enumerate(sides):
            for name in _names(_read_side(lines, lang).items):
                if seen[1 - which].get(name, at) != at:
                    return seen[1 - which][name], at, name
                seen[which].setdefault(name, at)
    return None
