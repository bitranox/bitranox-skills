# Two annotation traps: runtime type hints and `@contextmanager`

Part of `bitranox:coding-python-data-architecture` (see SKILL.md, "Define the types; never
suppress or exclude the checker"). Checked with pyright 1.1.414 strict and Python 3.10 and 3.14.

## `typing.get_type_hints` and names imported only under `TYPE_CHECKING`

With `from __future__ import annotations`, or Python 3.14's deferred annotations, an annotation is
resolved only when something asks. `typing.get_type_hints(obj)` resolves it in the globals of
`obj`'s module, and a name imported only under `if TYPE_CHECKING:` is not there at run time, so
the call raises `NameError: name 'Decimal' is not defined`. pyright and the test suite stay green,
because nothing resolves the hints until a caller (a serializer, a CLI builder, a plugin
registry, a shim walking another module's classes) does.

```python
from __future__ import annotations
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
```

On 3.14, `annotationlib.get_annotations(obj, format=annotationlib.Format.FORWARDREF)` also returns
an unresolvable name as a `ForwardRef` instead of raising, for a caller that can work with it.
Where you own the declaring module and its hints are read at run time on purpose, import those
names at run time instead, as SKILL.md says for `TypeAdapter`.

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
