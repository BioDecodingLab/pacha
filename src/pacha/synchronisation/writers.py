"""The operations that write each record type, as the arrival check of acts reads them (D-370).

A record carries its type and its author, never the operation that made it. The check therefore
starts from every operation that writes the type and keeps those that can have written the record
(``record_acts``). The record counts only when one of these admits the author's roles at its
arrival (UC-10 E23). The table joins the types that the contracts name (``act_writers``) with
those that the modules write under names of their own (``written_types``).
"""

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from pacha.synchronisation.act_writers import RECORD_WRITERS
from pacha.synchronisation.written_types import WRITTEN_AS


def _writers(names: tuple[str, ...]) -> tuple[str, ...]:
    found = {operation for name in names for operation in RECORD_WRITERS.get(name, ())}
    return tuple(sorted(found))


WRITERS: Final[Mapping[str, tuple[str, ...]]] = MappingProxyType(
    {**RECORD_WRITERS, **{kind: _writers(names) for kind, names in WRITTEN_AS.items()}}
)
"""The operations that write each record type, under the contracts' name or the module's own."""
