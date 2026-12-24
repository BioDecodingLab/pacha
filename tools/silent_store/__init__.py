"""Write what each operation does while the cloud store does not answer, from the contracts.

A silent store is a cloud store that does not answer. The contract of each operation that meets
one lists a boundary failure, a failure outside PACHA's control, that begins with the words «The
cloud store does not answer». The words after that beginning say what then happens to the act,
and they fall into the three kinds of ``ActWhileStoreSilent``. The contract of ``take_batch`` goes
on with «so the act cannot be recorded», so the operation refuses.

The contracts stay outside the repository. The command therefore keeps the failure texts in
tools/silent_store/failures.json, and the tests check the committed table against that extract. A
text that names no kind, or two, gives its operation no row: the command names the operation, whose
behaviour stays as its own service gives it (D-1114).

Run it from the repository's root::

    python -m tools.silent_store --design ~/claude-tmp/pacha/src
"""

import json
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Final

from pacha.synchronisation.store_silence import ActWhileStoreSilent

ACTS_FILE: Final = Path("src/pacha/synchronisation/silent_store_acts.py")
EXTRACT: Final = Path("tools/silent_store/failures.json")

_BEGINNING: Final = "The cloud store does not answer"
_REFUSES: Final = ActWhileStoreSilent.REFUSES
_WAITS: Final = ActWhileStoreSilent.WAITS
_ANSWERS: Final = ActWhileStoreSilent.ANSWERS

# The words by which the contracts say what a silent store does to an act. A contract with new
# words needs one more row here (C13 of D-1066).
_KIND_OF_WORDS: Final[Mapping[str, ActWhileStoreSilent]] = {
    "cannot be recorded": _REFUSES,
    "cannot be shared": _REFUSES,
    "cannot be written": _REFUSES,
    "cannot be kept": _REFUSES,
    "cannot reach the other computers": _REFUSES,
    "cannot take a batch": _REFUSES,
    "no file is deleted": _REFUSES,
    "nothing is saved": _REFUSES,
    "never accepted offline": _REFUSES,
    "needs it, like every hand-back": _REFUSES,
    # «her doubt does not wait in the outbox» of escalate_fields says the opposite, so each row
    # names what waits.
    "the records wait in the outbox": _WAITS,
    "the files copied wait in the outbox": _WAITS,
    "cannot be fetched": _ANSWERS,
    "are not on this computer": _ANSWERS,
    "cannot be read": _ANSWERS,
    "cannot read whether": _ANSWERS,
    "that other computers": _ANSWERS,
    "cannot tell": _ANSWERS,
    "stays unknown": _ANSWERS,
}


def failures_of(contracts: Iterable[Mapping[str, object]]) -> dict[str, str]:
    """Take from the contracts the text of each failure of a silent store.

    Args:
        contracts: The contracts, each with its ``op`` and its ``boundary_failures``.

    Returns:
        The failure's text by the operation's name, sorted by name.
    """
    found: dict[str, str] = {}
    for contract in contracts:
        failures = contract.get("boundary_failures")
        for failure in failures if isinstance(failures, list) else []:
            text = str(failure["text"])
            if text.startswith(_BEGINNING):
                found[str(contract["op"])] = text
    return dict(sorted(found.items()))


def kind_of(failure: str) -> ActWhileStoreSilent | None:
    """Read from a failure's text what the operation does while the store does not answer.

    Args:
        failure: The text of the boundary failure.

    Returns:
        The one kind that the text names, or None when it names none or more than one.
    """
    kinds = {kind for words, kind in _KIND_OF_WORDS.items() if words in failure}
    return kinds.pop() if len(kinds) == 1 else None


def kinds_of(failures: Mapping[str, str]) -> dict[str, ActWhileStoreSilent]:
    """Give each operation the kind that its failure names.

    Args:
        failures: The failure's text by operation.

    Returns:
        The kind by operation, without the operations whose text names no single kind.
    """
    kinds = {operation: kind_of(text) for operation, text in failures.items()}
    return {operation: kind for operation, kind in kinds.items() if kind is not None}


def read_extract(root: Path) -> dict[str, str]:
    """Read the failure texts that the repository keeps.

    Args:
        root: The repository's root.

    Returns:
        The failure's text by operation.
    """
    extract: dict[str, str] = json.loads((root / EXTRACT).read_text(encoding="utf-8"))
    return extract


def render(kinds: Mapping[str, ActWhileStoreSilent]) -> str:
    """Write the kinds as the Python module that the table of acts joins.

    Args:
        kinds: The kind of each operation.

    Returns:
        The module's text, before Ruff formats it.
    """
    rows = "\n".join(f'"{operation}": _{kind.name},' for operation, kind in kinds.items())
    return _TEMPLATE.format(rows=rows)


_TEMPLATE: Final = '''\
"""What each operation does while the cloud store does not answer, as its contract says (CE-4).

tools/silent_store writes this file from the boundary failures of the contracts that begin «The
cloud store does not answer». ``STORE_ACTS`` joins these rows, so the enforcement point reads one
table for a store that refuses writes and for a silent one (C13 of D-1066). An operation without
a row here runs as its own service gives it, unless ``store_room`` gives its kind.
"""

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from pacha.synchronisation.store_silence import ActWhileStoreSilent

_REFUSES: Final = ActWhileStoreSilent.REFUSES
_WAITS: Final = ActWhileStoreSilent.WAITS
_ANSWERS: Final = ActWhileStoreSilent.ANSWERS

SILENT_STORE_ACTS: Final[Mapping[str, ActWhileStoreSilent]] = MappingProxyType(
    {{
{rows}
    }},
)
"""The kind of each operation, by the catalog's name of the operation."""
'''
