"""Which change of a model setting stands, and what follows from the changes that stand (UC-26).

Experts change a job's current model, its comparison model and a detector's threshold, each on
their own computer and before any record of another arrives. Each change supersedes the change that
its author saw (D-265), so the changes of one setting form a chain that forks where two experts
changed it from one point. Every computer holds the same records and the same arrival keys, so
every computer walks the same chain: at each fork the first change to reach the cloud store stays,
and the others stay only in the history (D-832, D-841, D-1091). A change that still waits for its
arrival comes after every arrived one, in the order it was made.
"""

import datetime as dt
import enum
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from pacha.shared_kernel.identifiers import ModelId, RecordId
from pacha.shared_kernel.values import ArrivalKey


class SettingKind(enum.StrEnum):
    """The settings of models that an expert changes, each with its own chain of changes."""

    CURRENT_MODEL = "CurrentModel"
    COMPARISON_MODEL = "ComparisonModel"
    DETECTION_THRESHOLD = "DetectionThreshold"


@dataclass(frozen=True, slots=True)
class Change[V]:
    """One change of a setting, as one record made it.

    Attributes:
        record: The record that made the change.
        supersedes: The record of the change that its author saw, or None for the first change.
        made_at: When the change was made, by the trusted clock (D-371).
        arrived: The record's arrival key, or None while it waits.
        refused: Whether the arrival check refused the record, so it never sets the value (D-370).
        value: What the change sets the setting to.
    """

    record: RecordId
    supersedes: RecordId | None
    made_at: dt.datetime
    arrived: ArrivalKey | None
    refused: bool
    value: V


def standing_changes[V](changes: Iterable[Change[V]]) -> tuple[Change[V], ...]:
    """Give the changes that stand, from the first one to the one that sets the value now.

    A refused change never stands, and a change that follows a refused one counts from the change
    before the refused one, so a refusal drops no later change of another expert. A change whose
    predecessor has not arrived yet waits for it.

    Args:
        changes: Every change of one setting that this computer holds, in any order.

    Returns:
        The standing changes in their order, empty when none stands.
    """
    by_record = {change.record: change for change in changes}
    followers: dict[RecordId | None, list[Change[V]]] = {}
    for change in by_record.values():
        if not change.refused:
            followers.setdefault(_counted_predecessor(change, by_record), []).append(change)
    path: list[Change[V]] = []
    head: RecordId | None = None
    while head in followers:
        first = min(followers[head], key=_precedence)
        path.append(first)
        head = first.record
    return tuple(path)


def _counted_predecessor[V](
    change: Change[V], by_record: Mapping[RecordId, Change[V]]
) -> RecordId | None:
    """Give the record that a change follows, stepping over the refused ones (D-370)."""
    predecessor = change.supersedes
    stepped: set[RecordId] = set()
    # The set stops two refused records that supersede each other, which no honest computer
    # writes, from looping.
    while predecessor is not None and predecessor not in stepped:
        found = by_record.get(predecessor)
        if found is None or not found.refused:
            break
        stepped.add(predecessor)
        predecessor = found.supersedes
    return predecessor


def _precedence[V](change: Change[V]) -> tuple[bool, dt.datetime, str]:
    """Rank the changes that fork from one point: arrived first, then by time (D-1091)."""
    moment = change.made_at if change.arrived is None else change.arrived.stamp
    return (change.arrived is None, moment, str(change.record))


def comparison_in_force(
    current: Sequence[Change[ModelId]], comparison: Sequence[Change[ModelId | None]]
) -> ModelId | None:
    """Give the comparison model of the species job that its standing changes leave.

    A model that an expert made current after it was set as the comparison model leaves the slot
    empty, and it stays empty when another model supersedes it (UC-26 V2.5). The current model is
    never its own comparison model (I-39), also when two experts set each one without seeing the
    other's change.

    Args:
        current: The standing changes of the job's current model, in their order.
        comparison: The standing changes of the job's comparison model, in their order.

    Returns:
        The comparison model, or None when the slot is empty.
    """
    if not comparison or comparison[-1].value is None:
        return None
    chosen, at = comparison[-1].value, comparison[-1].made_at
    taken = any(change.value == chosen and change.made_at >= at for change in current)
    is_current = bool(current) and current[-1].value == chosen
    return None if taken or is_current else chosen


def was_current(path: Sequence[Change[ModelId]], model: ModelId) -> bool:
    """Tell whether a model is or was the current one along a job's standing changes.

    A model that only a refused or a losing change named was never current.

    Args:
        path: The standing changes of the job's current model, in their order.
        model: The model.

    Returns:
        True when a standing change made it current.
    """
    return any(change.value == model for change in path)
