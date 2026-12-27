#!/usr/bin/env python3
"""Compile a regex, or import a module, at its first use instead of when a hook starts.

Every hook event starts a fresh process that loads the scripts of that event, and most of them
decide "not mine" after one or two checks. Compiling every pattern and importing every module
those scripts might need was the larger part of what such a quiet event cost.

    from lazy_load import lazy_module, lazy_re

    _COMMIT = lazy_re(r"^git commit\b", re.MULTILINE)     # instead of re.compile(...)

    if TYPE_CHECKING:
        import subprocess
    else:
        subprocess = lazy_module("subprocess")

The `if TYPE_CHECKING` form keeps the module's types for a type checker; at run time the name is
always bound, so a forgotten local import cannot turn into a NameError.

Decisions:
- Only the binding line of a pattern or a module changes, never a call site, so a guard's logic
  reads and behaves as before. Pinned by
  `test_every_method_answers_as_the_eager_pattern_does`.
- A pattern copies its bound methods onto itself at the first use, so later calls cost the same
  as on an `re.Pattern`. Pinned by
  `test_after_the_first_use_the_pattern_answers_without_the_lazy_step`.
- A broken pattern would only show at its first use, which may be rare. The suite therefore
  resolves every one of them: `test_lazy_load_sweep.py`.
- Only modules from outside this directory are lazy. The hook server can outlive the plugin
  version it was started from, and a sibling imported late would be read from a deleted directory.
  Pinned by `test_no_module_of_this_directory_is_lazy`.
- A lazy module looks its attribute up on every access, so a test that patches the real module is
  still seen. Pinned by `test_a_module_patched_after_the_first_use_is_seen`.
- Rejected: `importlib.util.LazyLoader`. It puts the unloaded module into `sys.modules` for every
  other script in the process, and it cannot serve `urllib.request` through the name `urllib`.
- Rejected: `lazy import` (PEP 810). It needs Python 3.15 and the hooks run from 3.14 on.
- Rejected: a compiled (Rust) version of the slowest hook. The gain over this was small for a
  second toolchain and one binary per platform.
"""

import importlib
import re
from collections.abc import Callable, Iterator, Mapping
from types import ModuleType
from typing import Any, AnyStr, Generic

__all__ = ["LazyPattern", "lazy_module", "lazy_re"]

#: What a compiled pattern offers, except `pattern`, which is known without compiling.
_RESOLVED = ("search", "match", "fullmatch", "finditer", "findall", "split", "sub", "subn",
             "scanner", "flags", "groups", "groupindex")


class LazyPattern(Generic[AnyStr]):
    """A regex that is compiled when it is first used.

    The slots named in `_RESOLVED` stay empty until then; reading an empty one lands in
    `__getattr__`, which compiles the pattern and fills them all.
    """

    __slots__ = ("pattern", "_flags", *_RESOLVED)

    pattern: AnyStr
    search: Callable[..., re.Match[AnyStr] | None]
    match: Callable[..., re.Match[AnyStr] | None]
    fullmatch: Callable[..., re.Match[AnyStr] | None]
    finditer: Callable[..., Iterator[re.Match[AnyStr]]]
    findall: Callable[..., list[Any]]
    split: Callable[..., list[Any]]
    sub: Callable[..., AnyStr]
    subn: Callable[..., tuple[AnyStr, int]]
    flags: int
    groups: int
    groupindex: Mapping[str, int]

    def __init__(self, pattern: AnyStr, flags: int = 0) -> None:
        self.pattern = pattern
        self._flags = flags

    def __getattr__(self, name: str) -> Any:
        if name not in _RESOLVED:
            raise AttributeError(f"{type(self).__name__!r} object has no attribute {name!r}")
        # Two threads may both compile here. They store equal values, so no lock is needed.
        compiled = re.compile(self.pattern, self._flags)
        for each in _RESOLVED:
            setattr(self, each, getattr(compiled, each))
        return getattr(compiled, name)

    def __reduce__(self) -> tuple[Callable[..., Any], tuple[AnyStr, int]]:
        return lazy_re, (self.pattern, self._flags)

    def __repr__(self) -> str:
        return f"lazy_re({self.pattern!r}, {self._flags!r})"


def lazy_re(pattern: AnyStr, flags: int = 0) -> LazyPattern[AnyStr]:
    """`re.compile` that waits for the first use.

    Args:
        pattern: The regular expression.
        flags: The same flags `re.compile` takes.

    Returns:
        An object with the methods and attributes of `re.Pattern`. A mistake in the pattern
        raises `re.error` at the first use, not here.
    """
    return LazyPattern(pattern, flags)


class _LazyModule:
    """Stands in for a module and imports it when an attribute is first read, set or deleted."""

    __slots__ = ("_names", "_real")

    def __init__(self, names: tuple[str, ...]) -> None:
        object.__setattr__(self, "_names", names)

    def __getattr__(self, name: str) -> Any:
        if name == "_real":
            real = importlib.import_module(self._names[0])
            for submodule in self._names[1:]:
                importlib.import_module(submodule)
            object.__setattr__(self, "_real", real)
            return real
        # inspect, copy and doctest probe objects for dunders; that must not cost the import.
        if name.startswith("__") and name.endswith("__"):
            raise AttributeError(f"lazy module {self._names[0]!r} has no attribute {name!r}")
        return getattr(self._real, name)

    def __setattr__(self, name: str, value: object) -> None:
        setattr(self._real, name, value)

    def __delattr__(self, name: str) -> None:
        delattr(self._real, name)

    def __repr__(self) -> str:
        return f"lazy_module({', '.join(map(repr, self._names))})"


def lazy_module(name: str, *submodules: str) -> ModuleType:
    """Bind a module now and import it at the first use of one of its attributes.

    Args:
        name: The module to import, e.g. `subprocess`. For `import urllib.request` this is the
            package, `urllib`, because that is the name such an import binds.
        submodules: Full names of the submodules the caller reads through ``name``.

    Returns:
        A stand-in for the module. A module that does not exist raises at the first use.
    """
    return _LazyModule((name, *submodules))  # type: ignore[return-value]
