"""The operations that write each record type, which the arrival check of acts reads (D-370).

A record carries its type and its author, never the operation that made it. Every computer
therefore judges a record by the operations that the contracts let write its type: the author must
hold the roles of at least one of them when the record arrives (UC-10 E23). This module reads the
«records» list of each contract and writes the table as a Python module of the core.
"""

from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Final

WRITERS_FILE: Final = Path("src/pacha/synchronisation/act_writers.py")


def writers_of(contracts: Iterable[Mapping[str, object]]) -> dict[str, tuple[str, ...]]:
    """Name the operations that write each record type, from the contracts' «records» lists.

    Args:
        contracts: The contracts of every module.

    Returns:
        For each record type, sorted by name, the operations that write it, sorted by name.
    """
    found: dict[str, set[str]] = {}
    for contract in contracts:
        records = contract.get("records")
        if not isinstance(records, list):
            continue
        for entry in records:
            if isinstance(entry, dict):
                found.setdefault(str(entry["type"]), set()).add(str(contract["op"]))
    return {kind: tuple(sorted(found[kind])) for kind in sorted(found)}


def render_writers(writers: Mapping[str, tuple[str, ...]]) -> str:
    """Write the table as the Python module that the arrival check imports.

    Args:
        writers: The operations of each record type.

    Returns:
        The module's text, before Ruff formats it.
    """
    rows = "\n".join(f'"{kind}": {_names(operations)},' for kind, operations in writers.items())
    return _TEMPLATE.format(rows=rows)


def _names(operations: tuple[str, ...]) -> str:
    # A tuple of one name needs its trailing comma, so every name carries one.
    return "(" + " ".join(f'"{operation}",' for operation in operations) + ")"


_TEMPLATE: Final = '''"""The operations that write each record type, as the contracts say (D-370).

tools/role_matrix writes this file from the «records» list of every contract. The arrival check
of acts reads it: a record counts only when its author holds, at its arrival, the roles of one
operation that writes its type, and a type that no operation writes is one that PACHA cannot read
(UC-10 E23).
"""

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

RECORD_WRITERS: Final[Mapping[str, tuple[str, ...]]] = MappingProxyType(
    {{
{rows}
    }},
)
"""The operations of each record type, by the record type's name."""
'''
