"""The chain of changes of one model setting, and which change stands (D-832, D-841).

Experts change a setting on their own computers, and each change supersedes the change that its
author saw (D-265). Models and datasets derives the value in force from the chain. Annotation reads
the same chain to tell which detection threshold was in force when a sequence was first answered
(UC-26 V3.4), so the rule lives here once (C14 of D-1066).
"""

import datetime as dt
import enum
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from pacha.shared_kernel.identifiers import RecordId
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
