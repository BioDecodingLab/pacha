"""What no act may build on while PACHA cannot tell whether the cloud store holds an earlier act.

A connection or the power can go while the file of an act goes up. PACHA keeps the act then, and
the next exchange that reaches the store either confirms the act or takes it back (UC-01 E9). An
act of ``change_file_state`` stays instead and goes up again, whole (UC-10 E2). An act saved in
between could lose its ground. For example, the card of a retrieval that PACHA takes back would
name a visit that no computer holds. Until the earlier act is decided, the following holds, so
that no later act is lost (D-577):

- Every command that a silent store refuses says that it needs the store and saves nothing (CE-4).
  A second change of a camera would otherwise replace a change that PACHA takes back.
- An answer, a message, an import or another act that waits for the store does the same only when
  it names something that the earlier act made. An import also waits for a visit or a deployment
  that the earlier act changed. Any other such act saves and waits, as ever (CE-4).

A query builds nothing, so it answers. An act that writes no record for the store runs, the
exchange that decides the earlier act included.
"""

import re
from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING, Final, cast

import pydantic_core

from pacha.shared_kernel.records import Record
from pacha.shared_kernel.services import UndecidedAct
from pacha.synchronisation.card_changes import CARD_MEDIUM
from pacha.synchronisation.store_room import (
    ActWhileStoreRefuses,
    act_while_store_refuses,
    is_query,
    refuses_while_silent,
)

if TYPE_CHECKING:
    from pydantic import JsonValue

_LETS_THE_STORE_ANSWER: Final = "make_computer_key"
"""The one act that ends a standstill: no exchange decides anything before this computer has a new
key, once the store holds files of its key that it does not remember (UC-10 E12)."""

_IMPORTS: Final = frozenset({"import_archive", "import_card"})
"""The acts that wait and that write what a visit or a deployment says into their own records."""

_CHANGES_NAMED_BY_THEIR_COMMAND: Final = frozenset(
    {"record_backup_keeper", "record_backup_place_lost"}
)
"""The commands of Media whose records change a backup place and name no earlier record. The body
names the command under «act», since the record of a new place looks the same."""

_IDENTIFIER: Final = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")


def may_save(operation: str, arguments: Mapping[str, object]) -> bool:
    """Tell whether a call can save a record for the store.

    Args:
        operation: The catalog's name of the operation.
        arguments: The call's arguments by parameter name.

    Returns:
        False for a query and for an act that writes no such record.
    """
    behaviour = act_while_store_refuses(operation, arguments)
    return not is_query(operation) and behaviour is not ActWhileStoreRefuses.GOES_ON


def builds_on_undecided(
    operation: str, arguments: Mapping[str, object], undecided: Sequence[UndecidedAct]
) -> bool:
    """Tell whether what a call saves could be lost once PACHA takes an earlier act back.

    Args:
        operation: The catalog's name of an operation that may save.
        arguments: The call's arguments by parameter name.
        undecided: The acts that PACHA cannot say the store holds.

    Returns:
        True for a command that needs the store while any act is undecided, and for an act that
        waits when it names something that such an act made, or that it changed under an import.
    """
    if not undecided or operation == _LETS_THE_STORE_ANSWER:
        return False
    if refuses_while_silent(operation):
        return True
    named = frozenset(_IDENTIFIER.findall(pydantic_core.to_json(arguments).decode()))
    return any(not named.isdisjoint(_ground_of(act, operation, named)) for act in undecided)


def _ground_of(act: UndecidedAct, operation: str, named: frozenset[str]) -> frozenset[str]:
    """List the identifiers of what a call would lose if PACHA took an earlier act back.

    Args:
        act: The earlier act.
        operation: The catalog's name of the call's operation.
        named: The identifiers that the call names.

    Returns:
        The identifiers of what the act made and, for an import, of what the act changed.
    """
    if operation in _IMPORTS:
        lost, kept = act.records, frozenset[str]()
    else:
        # An object outlives a change that PACHA takes back, so an answer about it loses nothing.
        lost = tuple(record for record in act.records if not _changes_its_object(record))
        # The record for coordinators beside a changed object's record names no earlier record.
        kept = frozenset(
            str(record.body.get("id")) for record in act.records if _changes_its_object(record)
        )
    return frozenset().union(*(_made_by(record, operation, named) for record in lost)) - kept


def _changes_its_object(record: Record) -> bool:
    """Tell whether a record changes an object that an earlier act made.

    A record that names no earlier one counts as making its object. A sequence that a clock
    correction keeps has such a record, and so has a card whose photos are grouped again. An act
    that names either therefore waits as for a new one.

    The record of a photo or a clip always changes it here, since only an import makes the photo or
    the clip itself, and an import is never undecided. A message about a photo that she sent to
    repair or to «Papelera» therefore still saves (CE-4).
    """
    command = str(record.body.get("act"))
    return (
        record.superseded_record is not None
        or record.type == CARD_MEDIUM
        or command in _CHANGES_NAMED_BY_THEIR_COMMAND
    )


def _made_by(record: Record, operation: str, named: frozenset[str]) -> frozenset[str]:
    """List the identifiers by which a call may name what the record of an undecided act made."""
    body = record.body
    # A record names the object that it makes as «id», or its own identifier is the object's.
    made = [record.identifier, body.get("id")]
    if operation == "import_archive" and record.type == "Visit":
        # The archive's import finds each visit itself, among those of the deployments that the
        # coordinator confirmed (UC-14 V9.3).
        made.append(body["deployment"])
    if record.type == "BatchAssignment" and body["holder"] in named:
        # Some answers name only the sequence, and her take is what lets her answer it (UC-01 E9).
        made.extend(cast("list[JsonValue]", body["covered_sequences"]))
    return frozenset(map(str, made))
