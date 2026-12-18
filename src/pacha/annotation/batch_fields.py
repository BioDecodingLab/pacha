"""The fields that an open annotation batch asks, and when a sequence of it is complete.

An annotation batch asks the fields that its record names, and a field leaves the batch when a
retirement or a deletion of it arrives (UC-43 Update step 4 and Delete step 2, D-904). When the
fields that a field depends on change, the batch asks the new ones too, wherever they are not
Final, and stops asking an old one that it asked only because that field depended on it (UC-43
Update step 4, D-805). A sequence whose asked fields are all Final is complete, and its batch
frees it (D-269, D-904).

The rules here read no file and no clock, so a test checks them on any history of fields. They
take the fields that the batch's record names and what the arrived versions of each field say,
and never the order in which the versions arrived, so every computer that holds the same records
asks the same fields (D-370, C52 of D-1079).
"""

from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass

from pacha.shared_kernel.enumerations import FieldState
from pacha.shared_kernel.identifiers import ObservationFieldId


@dataclass(frozen=True, slots=True)
class FieldHistory:
    """What the arrived versions of one field say about its dependencies and its end.

    Attributes:
        ended: Whether a retirement or a deletion of the field arrived and counts, or the version
            in force restricts it, which asks the field of no open batch (UC-43 V5).
        first: The fields that it depended on when it was made, or when PACHA gave it.
        now: The fields that its version in force depends on.
        ever: Every field that any version of it depended on, the first ones included.
    """

    ended: bool
    first: frozenset[ObservationFieldId]
    now: frozenset[ObservationFieldId]
    ever: frozenset[ObservationFieldId]

    def __post_init__(self) -> None:
        """Refuse a history whose first or current dependencies are missing from the whole.

        Raises:
            ValueError: When ``ever`` lacks a field of ``first`` or of ``now``, since a version
                that named a field is part of the history that names every field.
        """
        if not (self.first | self.now) <= self.ever:
            message = "the dependencies that ever were must hold the first and the current ones"
            raise ValueError(message)

    @property
    def former(self) -> frozenset[ObservationFieldId]:
        """The fields that some version depended on and the version in force no longer does."""
        return self.ever - self.now

    @property
    def added(self) -> frozenset[ObservationFieldId]:
        """The fields that the field depends on now and did not when it was made."""
        return self.now - self.first


HistoryOf = Callable[[ObservationFieldId], FieldHistory]
"""Reads the history of a field, which the caller backs with the versions that arrived."""


def asked_fields(
    recorded: frozenset[ObservationFieldId], history_of: HistoryOf
) -> frozenset[ObservationFieldId]:
    """Give the fields that an open annotation batch asks, from the fields its record names.

    The rules, each from the use case:

    - A field that ended is not asked (UC-43 Update step 4 and Delete step 2).
    - A field that an asked field depended on and no longer does is not asked, unless another
      asked field still leads to it (UC-43 Update step 4). The record does not tell the fields
      that the coordinator chose from those that PACHA added for their dependencies, so a field
      that no asked field leads to any more counts as asked only as a dependency.
    - A field that an asked field depends on now and did not when it was made is asked, with the
      fields it depends on in turn (D-805).

    Args:
        recorded: The fields that the batch's first record names.
        history_of: Reads the history of each field.

    Returns:
        The fields that the batch asks.
    """
    live = frozenset(field for field in recorded if not history_of(field).ended)
    stale = frozenset(field for each in live for field in history_of(each).former)
    kept = live - stale
    leaving = stale - _reached(kept, history_of)
    asked = live - leaving
    new = frozenset(field for each in asked for field in history_of(each).added)
    return asked | _reached(new, history_of)


def is_complete(
    asked: Collection[ObservationFieldId],
    states: Mapping[ObservationFieldId, Collection[FieldState]],
) -> bool:
    """Tell whether a sequence is complete, that is, whether every field its batch asks is Final.

    A field answered per animal has one state for each track, and it is Final only when every
    one is. A field with no state has no answer yet, so it is not Final (D-269).

    Args:
        asked: The fields that the batch asks.
        states: The states of each field's rows on the sequence.

    Returns:
        True when every asked field has a state and all of them are Final; True for no field.
    """
    return all(
        bool(states.get(field)) and all(state is FieldState.FINAL for state in states[field])
        for field in asked
    )


def _reached(
    start: frozenset[ObservationFieldId], history_of: HistoryOf
) -> frozenset[ObservationFieldId]:
    # The fields that start names and the fields they depend on, directly or in turn, through the
    # dependencies in force; a field that ended is neither named nor followed. A circle cannot
    # exist (UC-43 E9), yet the visited set keeps the walk finite if one ever did.
    found: set[ObservationFieldId] = set()
    pending = list(start)
    while pending:
        field = pending.pop()
        if field in found or history_of(field).ended:
            continue
        found.add(field)
        pending.extend(history_of(field).now)
    return frozenset(found)
