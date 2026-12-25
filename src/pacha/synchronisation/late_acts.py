"""The groups of the acts that arrived too late to count and that wait for a coordinator.

An act arrives too late when a change that reached the cloud store first no longer allows it: its
author's access or role ended, or her assignment closed (CE-7). The act stays in the history, not
counted, and the coordinators see it in a group of one author, one batch and one reason. Two
modules know such acts. This one keeps the acts that the arrival check refused, and Annotation
keeps the answers that it does not count. ``late_act_groups`` joins them, and ``late_acts_in``
reads this module's half from its file.

The coordinators' home and the list of late acts read the same groups, so the two never disagree
(D-1114). The list also keeps the answers that a coordinator discarded and the groups that she
left, since she may still count them (CE-7). Those groups carry ``left``, and the home, which
shows only what waits, passes over them.
"""

import datetime as dt
import json
import sqlite3
import uuid
from collections import defaultdict
from collections.abc import Iterable, Mapping
from collections.abc import Set as AbstractSet
from dataclasses import replace
from types import MappingProxyType
from typing import Final, Protocol

from pacha.shared_kernel.enumerations import FolderKind, LateActsChoice, NotCountedReason
from pacha.shared_kernel.identifiers import (
    BatchCode,
    ObservationFieldId,
    PersonId,
    RecordId,
    SequenceId,
)
from pacha.shared_kernel.records import Verdict
from pacha.shared_kernel.values import ArrivalKey, UncountedAnswer
from pacha.synchronisation.domain import (
    COORDINATORS_FOLDER,
    SHARED_FOLDER,
    THIRD_FOLDER,
    LateAct,
    LateActGroup,
)
from pacha.synchronisation.records import LATE_ACTS_DECISION, MESSAGE
from pacha.synchronisation.restricted_fields import ANSWER

_COORDINATOR_MAY_COUNT: Final = frozenset(
    {
        NotCountedReason.ASSIGNMENT_CLOSED,
        NotCountedReason.DISCARDED_BY_A_COORDINATOR,
        NotCountedReason.FAILED_THE_CONSISTENCY_RULES,
        NotCountedReason.GIVEN_AFTER_HER_ANSWERS_CLOSED,
        NotCountedReason.ROLE_OR_ACCESS_ENDED,
    }
)
"""The reasons that a coordinator may set aside for an answer that arrived (D-370, D-967).

The one reason left out is that the species of the animal changed. Such an answer names an
individual of another species, so counting it would be wrong (UC-48 E2)."""

# A counted act has left the refusals, so only what a coordinator may still decide comes back.
_REFUSED: Final = (
    "SELECT record.id, record.author, record.type, record.arrived_at,"
    " json_extract(message.body, '$.sequence'), json_extract(message.body, '$.field')"
    " FROM refused_act JOIN record ON record.id = refused_act.id"
    " LEFT JOIN record AS message ON message.id = record.id AND message.type = ?"
    " WHERE refused_act.coordinator_may_count = 1 AND record.verdict = ?"
)
_LEFT: Final = (
    "SELECT DISTINCT named.value FROM record, json_each(record.body, '$.records') AS named"
    " WHERE record.type = ? AND record.verdict = ? AND json_extract(record.body, '$.choice') = ?"
)
_ARRIVALS_OF: Final = (
    "SELECT id, arrived_at FROM record WHERE id IN (SELECT value FROM json_each(?))"
)
# An answer to a field whose readers changed lies in the folder of its copy too (UC-10 V7).
_FOLDERS_OF: Final = (
    "SELECT record.id, received_file.folder FROM record"
    " JOIN received_file ON received_file.fingerprint = record.file"
    " WHERE record.id IN (SELECT value FROM json_each(?1))"
    " UNION SELECT carried.identifier, received_file.folder FROM carried_answer AS carried"
    " JOIN record AS copy ON copy.id = carried.copy AND copy.verdict = ?2"
    " JOIN received_file ON received_file.fingerprint = copy.file"
    " WHERE carried.identifier IN (SELECT value FROM json_each(?1)) ORDER BY 1"
)
_KIND_OF_FOLDER: Final[Mapping[str, FolderKind]] = MappingProxyType(
    {
        SHARED_FOLDER: FolderKind.SHARED_FOLDER,
        THIRD_FOLDER: FolderKind.THIRD_FOLDER,
        COORDINATORS_FOLDER: FolderKind.COORDINATORS_FOLDER,
    }
)
"""Each folder's kind, from the folder that most people read to the one that fewest read (D-955)."""


class UncountedAnswersSource(Protocol):
    """Gives the answers that do not count, as Annotation's ``AnswerView`` does (C12 of D-1066)."""

    def uncounted_answers(self) -> list[UncountedAnswer]:
        """Give every answer that Annotation keeps as not counted."""


def late_acts_in(
    connection: sqlite3.Connection, uncounted: Iterable[UncountedAnswer]
) -> list[LateActGroup]:
    """Read the groups of late acts that this computer holds now (CE-7).

    Args:
        connection: The module's own file, open for reading.
        uncounted: Every answer that Annotation keeps as not counted, from its view (D-1038).

    Returns:
        The groups, the one with the earliest arrival first.
    """
    answers = list(uncounted)
    refused = [
        LateAct(
            record=RecordId(uuid.UUID(record)),
            author=PersonId(uuid.UUID(author)),
            record_type=record_type,
            arrived_at=dt.datetime.fromisoformat(arrived),
            sequence=None if sequence is None else SequenceId(uuid.UUID(sequence)),
            field=None if field is None else ObservationFieldId(uuid.UUID(field)),
        )
        for record, author, record_type, arrived, sequence, field in connection.execute(
            _REFUSED, (MESSAGE, Verdict.NOT_COUNTED.value)
        )
    ]
    left = {
        RecordId(uuid.UUID(record))
        for (record,) in connection.execute(
            _LEFT, (LATE_ACTS_DECISION, Verdict.COUNTS.value, LateActsChoice.LEAVE.value)
        )
    }
    named = json.dumps([str(answer.replaced_by) for answer in answers if answer.replaced_by])
    reassigned_at = {
        RecordId(uuid.UUID(record)): dt.datetime.fromisoformat(arrived)
        for record, arrived in connection.execute(_ARRIVALS_OF, (named,))
    }
    return late_act_groups(refused, answers, reassigned_at, left)


def folders_of(
    connection: sqlite3.Connection, acts: Iterable[RecordId]
) -> dict[FolderKind, tuple[RecordId, ...]]:
    """Sort arrived acts by the folder that a decision on them has to reach.

    An act may lie in several folders once a coordinator changed who reads its field. The decision
    goes to the one that most people read. Whoever reads the act in any folder then reads the
    decision too, and every computer counts the act from one arrival (D-694, D-955).

    Args:
        connection: The module's own file, open for reading.
        acts: The records of the acts, each of which arrived.

    Returns:
        The acts of each folder, in the order of their identifiers.
    """
    named = json.dumps([str(act) for act in acts])
    lying_in: defaultdict[str, set[str]] = defaultdict(set)
    for act, folder in connection.execute(_FOLDERS_OF, (named, Verdict.COUNTS.value)):
        lying_in[act].add(folder)
    held: defaultdict[FolderKind, list[RecordId]] = defaultdict(list)
    for act, folders in lying_in.items():
        most_read = next(kind for name, kind in _KIND_OF_FOLDER.items() if name in folders)
        held[most_read].append(RecordId(uuid.UUID(act)))
    return {kind: tuple(records) for kind, records in sorted(held.items())}


def late_act_groups(
    refused: Iterable[LateAct],
    uncounted: Iterable[UncountedAnswer],
    reassigned_at: Mapping[RecordId, dt.datetime],
    left: AbstractSet[RecordId] = frozenset(),
) -> list[LateActGroup]:
    """Group the acts that a coordinator may count, by author, batch, reason and what she decided.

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
        left: The acts that a coordinator's counted decision leaves out of the work.

    Returns:
        The groups, the one with the earliest arrival first.
    """
    answers = {answer.answer: answer for answer in uncounted}
    grouped: defaultdict[
        tuple[PersonId, BatchCode | None, NotCountedReason, bool], list[LateAct]
    ] = defaultdict(list)
    for act in refused:
        answer = answers.pop(act.record, None)
        if answer is None:
            grouped[
                act.author, None, NotCountedReason.ROLE_OR_ACCESS_ENDED, act.record in left
            ] += [act]
        elif not _came_after_her_replacement(answer, reassigned_at):
            reason = NotCountedReason.ROLE_OR_ACCESS_ENDED
            key = (act.author, answer.batch, reason, act.record in left)
            placed = replace(act, sequence=answer.sequence, field=answer.field)
            grouped[key].append(placed)
    for answer in answers.values():
        if answer.reason in _COORDINATOR_MAY_COUNT and not _came_after_her_replacement(
            answer, reassigned_at
        ):
            # A coordinator who discarded the answers has decided on them already (D-967).
            decided = (
                answer.reason is NotCountedReason.DISCARDED_BY_A_COORDINATOR
                or answer.answer in left
            )
            grouped[answer.author, answer.batch, answer.reason, decided].append(_act_of(answer))
    groups = [
        LateActGroup(author, batch, reason, is_left, tuple(sorted(acts, key=_arrival_of)))
        for (author, batch, reason, is_left), acts in grouped.items()
    ]
    return sorted(groups, key=lambda group: _arrival_of(group.acts[0]))


def _act_of(answer: UncountedAnswer) -> LateAct:
    return LateAct(
        record=answer.answer,
        author=answer.author,
        record_type=ANSWER,
        arrived_at=answer.arrived_at,
        sequence=answer.sequence,
        field=answer.field,
    )


def _arrival_of(act: LateAct) -> ArrivalKey:
    return ArrivalKey(act.arrived_at, act.record)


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
