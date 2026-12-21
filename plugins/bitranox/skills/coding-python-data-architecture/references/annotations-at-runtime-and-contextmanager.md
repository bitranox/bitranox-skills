# Two annotation traps: runtime type hints and `@contextmanager`

Part of `bitranox:coding-python-data-architecture` (see SKILL.md, "Define the types; never
suppress or exclude the checker"). Checked with pyright 1.1.414 strict and Python 3.10 and 3.14;
the run-time behaviour of the signature and removal sections also on 3.13 and 3.15.

## `typing.get_type_hints` and names imported only under `TYPE_CHECKING`

With `from __future__ import annotations`, or Python 3.14's deferred annotations, an annotation is
resolved only when something asks. `typing.get_type_hints(obj)` resolves it in the globals of
`obj`'s module, and a name imported only under `if TYPE_CHECKING:` is not there at run time, so
the call raises `NameError: name 'Decimal' is not defined`. pyright and the test suite stay green,
because nothing resolves the hints until a caller (a serializer, a CLI builder, a plugin
registry, a shim walking another module's classes) does.

```python
from __future__ import annotations
import typing
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from decimal import Decimal

class Record:
    amount: Decimal

typing.get_type_hints(Record)        # NameError: name 'Decimal' is not defined
```

Fix it where the hints are read: pass the DECLARING module's namespace plus the missing names.

```python
import decimal, sys, typing

ns = {**vars(sys.modules[Record.__module__]), "Decimal": decimal.Decimal}
typing.get_type_hints(Record, globalns=ns)   # with the __future__ import: resolves, 3.10 and up
```

Deferred annotations (3.14, a module WITHOUT the `__future__` import) are evaluated in their own
module first and still raise; ask for forward references so the namespace gets its turn.
`annotationlib` exists only on 3.14, so import it inside that branch:

```python
if sys.version_info >= (3, 14):
    import annotationlib  # noqa: PLC0415 - stdlib module added in 3.14
    hints = typing.get_type_hints(Record, globalns=ns, format=annotationlib.Format.FORWARDREF)
else:
    hints = typing.get_type_hints(Record, globalns=ns)
```

On 3.14, `annotationlib.get_annotations(obj, format=annotationlib.Format.FORWARDREF)` also returns
an unresolvable name as a `ForwardRef` instead of raising, for a caller that can work with it.
Where you own the declaring module and its hints are read at run time on purpose, import those
names at run time instead, as SKILL.md says for `TypeAdapter`.

## Reading a signature or an annotation without resolving it

On 3.14, in a module without `from __future__ import annotations`, `inspect.signature(f)`
evaluates the annotations too, so a test that wants only a parameter's default raises the same
`NameError` for a `TYPE_CHECKING`-only name. When you need the signature but not the types, ask
for forward references:

```python
sig = inspect.signature(f, annotation_format=annotationlib.Format.FORWARDREF)
sig.parameters["n"].default        # the default; an unresolvable annotation is a ForwardRef
```

To assert an annotation as written, read it as source text and resolve nothing, so no namespace is
needed:

```python
written = annotationlib.get_annotations(f, format=annotationlib.Format.STRING)["key"]
assert written == "Mapping[int, str | bytes]"
```

Compare it with the exact string, and prove the test can fail: change the annotation (to `object`,
say) and watch the test go red. Both calls need 3.14, so import `annotationlib` inside a version
branch, as above, when the project supports older Pythons.

**Before removing `from __future__ import annotations`** from a module, grep the code base for
`inspect.signature`, `typing.get_type_hints` and `annotationlib.get_annotations`. With the import,
annotations stay strings: `inspect.signature` never evaluates them and a `get_type_hints` call
fixed with `globalns` resolves. Without it, on 3.14 all three raise `NameError` for a
`TYPE_CHECKING`-only name in an annotation they read, so give each such hit the
`Format.FORWARDREF` (or `Format.STRING`) form shown above, or keep the import in that module. On
3.10 to 3.13 the removal fails earlier: the module itself raises `NameError` at import, because
those versions evaluate annotations when the function or class is defined. Pick the form by what
the caller needs: `Format.FORWARDREF` when it uses the types and can live with an unresolved one,
`Format.STRING` when it compares source text. A project that still supports 3.10 to 3.13 keeps the
import (or imports those names at run time), since both forms exist only on 3.14.

## `@contextmanager` on a function annotated `-> Iterator[T]`

pyright strict reports `The function "contextmanager" is deprecated` with
`Annotating the return type as -> Iterator[Foo] with @contextmanager is deprecated. Use
-> Generator[Foo] instead. (reportDeprecated)`. Annotate the generator with
`collections.abc.Generator`: `Generator[T, None, None]`, or the one-argument `Generator[T]` the
message suggests (both pass pyright strict at `pythonVersion` 3.10 and evaluate at run time on
3.10). Do not silence `reportDeprecated`: the annotation is the fix.

```python
from collections.abc import Generator
from contextlib import contextmanager

@contextmanager
def opened() -> Generator[int, None, None]:
    yield 1
```
