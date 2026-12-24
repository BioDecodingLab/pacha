"""The groups of the acts that arrived too late to count and that wait for a coordinator.

An act arrives too late when a change that reached the cloud store first no longer allows it: its
author's access or role ended, or her assignment closed (CE-7). The act stays in the history, not
counted, and the coordinators see it in a group of one author, one batch and one reason. Two
modules know such acts. This one keeps the acts that the arrival check refused, and Annotation
keeps the answers that it does not count. ``late_act_groups`` joins them for the coordinators'
home.

The home shows only what waits. The list of late acts must also keep the answers that a
coordinator discarded and the groups that she left (CE-7), so the task that builds the list adds
both to these groups.
"""

import datetime as dt
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Final

from pacha.shared_kernel.enumerations import NotCountedReason
from pacha.shared_kernel.identifiers import BatchCode, PersonId, RecordId
from pacha.shared_kernel.values import ArrivalKey, UncountedAnswer
from pacha.synchronisation.domain import LateActGroup

_WAIT_FOR_A_COORDINATOR: Final = frozenset(
    {
        NotCountedReason.ASSIGNMENT_CLOSED,
        NotCountedReason.FAILED_THE_CONSISTENCY_RULES,
        NotCountedReason.GIVEN_AFTER_HER_ANSWERS_CLOSED,
        NotCountedReason.ROLE_OR_ACCESS_ENDED,
    }
)
"""The reasons for which an answer fails at its arrival, which a coordinator may set aside (D-370).

Two reasons come later and ask nothing of her. A coordinator discarded the answer (D-967), or the
species of the animal changed, so the answer names an individual of another species, and counting it
would be wrong (UC-48 E2)."""


@dataclass(frozen=True, slots=True)
class LateAct:
    """An act that the arrival check refused only because its author's access or role had ended.

    Attributes:
        record: The act's record.
        author: Its author.
        arrived_at: The instant at which it arrived (D-371).
    """

    record: RecordId
    author: PersonId
    arrived_at: dt.datetime


def late_act_groups(
    refused: Iterable[LateAct],
    uncounted: Iterable[UncountedAnswer],
    reassigned_at: Mapping[RecordId, dt.datetime],
) -> list[LateActGroup]:
    """Group the acts that wait for a coordinator to count or leave, by author, batch and reason.

    A refused answer reaches both modules, and it enters once, with the batch that Annotation
    knows and the reason of the arrival check. An answer that arrived after a coordinator replaced
    its author stays out, since another person now answers that batch (UC-02 E4). An answer whose
    text a coordinator blanked waits like any other, because the folder of the field's readers
    keeps its value and the answer can still count (UC-43 E8, D-953).

    Args:
        refused: The refused acts that a coordinator may count.
        uncounted: Every answer that Annotation keeps as not counted.
        reassigned_at: The instant at which each reassignment that replaced an author arrived, by
            its record. A reassignment that it lacks has not arrived, so it keeps no answer out.

    Returns:
        The groups, the one with the earliest arrival first.
    """
    answers = {answer.answer: answer for answer in uncounted}
    grouped: defaultdict[
        tuple[PersonId, BatchCode | None, NotCountedReason], list[tuple[dt.datetime, RecordId]]
    ] = defaultdict(list)
    for act in refused:
        answer = answers.pop(act.record, None)
        if answer is None or not _came_after_her_replacement(answer, reassigned_at):
            batch = None if answer is None else answer.batch
            key = (act.author, batch, NotCountedReason.ROLE_OR_ACCESS_ENDED)
            grouped[key].append((act.arrived_at, act.record))
    for answer in answers.values():
        if answer.reason in _WAIT_FOR_A_COORDINATOR and not _came_after_her_replacement(
            answer, reassigned_at
        ):
            key = (answer.author, answer.batch, answer.reason)
            grouped[key].append((answer.arrived_at, answer.answer))
    groups = [
        LateActGroup(author, batch, reason, tuple(record for _, record in acts), acts[0][0])
        for (author, batch, reason), acts in ((key, sorted(held)) for key, held in grouped.items())
    ]
    return sorted(groups, key=lambda group: (group.since, group.acts))


def _came_after_her_replacement(
    answer: UncountedAnswer, reassigned_at: Mapping[RecordId, dt.datetime]
) -> bool:
    # The two arrivals decide, never the time that the reassignment carries, since a coordinator
    # may have made it before an answer that reached the cloud store first (UC-10 E19). Two
    # records with one stamp take the order of their identifiers, as everywhere (D-1091).
    if answer.replaced_by is None or answer.replaced_by not in reassigned_at:
        return False
    replaced = ArrivalKey(reassigned_at[answer.replaced_by], answer.replaced_by)
    return ArrivalKey(answer.arrived_at, answer.answer) > replaced
