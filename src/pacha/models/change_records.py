"""What Models and datasets keeps of the acts of other modules that change its work (D-1056).

The handlers here react to records that Annotation, Media and the Field register write. Each
handler keeps rows of its own for each record, so a refused record drops only its own rows and
every computer derives the same answer whatever order the records came in (D-370, D-1091):

- ``AnswerRecorded`` keeps each acceptance of a model's proposals, which the correction summary
  of UC-34 counts, and each blanking of an answer, which the dataset versions count (D-1007).
- ``MediumMoved`` keeps the deployment that a moved medium stands in, and
  ``DeploymentStationKept`` the station of each deployment. The marks of the dataset versions
  follow from both (D-681).
- ``SequenceRemoved`` keeps the removed sequences, such as those that a regrouping replaced,
  so a run still in progress over them starts again (D-833).
"""

import contextlib
import json

from pydantic import AwareDatetime, BaseModel, ConfigDict, ValidationError

from pacha.shared_kernel.coordinators import CoordinatorsInForce, blanking_counts
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.identifiers import (
    DeploymentId,
    FieldOfASequenceId,
    MediaId,
    ModelId,
    SequenceId,
    StationId,
)
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey


class Reading(BaseModel):
    """The keys of another module's record body that a handler needs; the others stay unread."""

    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")


class _AcceptanceReading(Reading):
    sequence: SequenceId
    field_of_a_sequence: FieldOfASequenceId
    classification_timestamp: AwareDatetime
    # Names each model whose proposal became a value, whether the act accepted the proposals or
    # saved an answer that kept one (UC-02 V5). Only the first act also names the proposals.
    accepted_from: tuple[ModelId, ...] = ()


class _MoveReading(Reading):
    id: MediaId
    deployment: DeploymentId
    # Only a medium that a coordinator moved names the deployment that it left.
    moved_from: DeploymentId | None = None


class _DeploymentReading(Reading):
    id: DeploymentId
    station: StationId


class _RemovalReading(Reading):
    id: SequenceId


def read_keys[B: BaseModel](reading: type[B], record: Record) -> B | None:
    """Read the keys that a handler needs from a record's body.

    A computer judges a record by its signature and its author's right, not by its body. A body
    without the keys therefore changes nothing and stops no record behind it (D-370).

    Args:
        reading: The keys that the handler needs, as a model.
        record: The record.

    Returns:
        The keys, or None when the body does not hold them.
    """
    with contextlib.suppress(ValidationError):
        return reading.model_validate_json(json.dumps(record.body))
    return None


class _ChangeHandler:
    """What every handler here holds: the connection of the subscriber's file."""

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's file, inside whose transaction the subscriber calls handle.

        Args:
            own: The module's own file.
        """
        self._connection = own.connection


class AnswerRecorded(_ChangeHandler):
    """Keeps an acceptance of proposals and the blanking of an answer (UC-34, UC-43 E8)."""

    def __init__(self, own: OwnFile, coordinators: CoordinatorsInForce | None = None) -> None:
        """Keep the module's file and the reader of the coordinators.

        Args:
            own: The module's own file.
            coordinators: Tells whether the author of a blanking was a coordinator at its
                arrival; without it, only a blanking that still waits counts.
        """
        super().__init__(own)
        self._coordinators = coordinators

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep a blanking's row, or the rows of an answer that accepts proposals.

        A later version of an answer that blanks nothing, such as the mark of an estimated time,
        repeats the whole answer and adds no acceptance.

        Args:
            record: An Answer record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        if record.body.get("blanked") is True:
            self._keep_blanking(record, arrival)
        elif record.superseded_record is None:
            self._keep_acceptance(record)

    def _keep_acceptance(self, record: Record) -> None:
        answer = str(record.identifier)
        if record.verdict is Verdict.NOT_COUNTED:
            self._connection.execute("DELETE FROM accepted_proposal WHERE answer = ?", (answer,))
            return
        body = read_keys(_AcceptanceReading, record)
        if body is None:
            return
        self._connection.executemany(
            "INSERT OR IGNORE INTO accepted_proposal (answer, model, sequence,"
            " field_of_a_sequence, accepted_by, accepted_at) VALUES (?, ?, ?, ?, ?, ?)",
            [
                (
                    answer,
                    str(model),
                    str(body.sequence),
                    str(body.field_of_a_sequence),
                    str(record.author),
                    to_column(body.classification_timestamp),
                )
                for model in body.accepted_from
            ],
        )

    def _keep_blanking(self, record: Record, arrival: ArrivalKey | None) -> None:
        # Only a coordinator's blanking counts, as in Annotation (UC-43 E8, D-190). The arrival
        # check refuses any other author's first, and this test is a second guard.
        if record.superseded_record is None:
            return
        counts = blanking_counts(record, arrival, self._coordinators)
        # A refusal is final, so this count stays 0 even if the waiting copy came after it, as
        # Annotation holds for the same record, and both modules count the same blankings
        # (D-1091). Nothing hands that copy today, since an arrived record is no longer listed
        # as waiting, so the other handlers only delete their rows.
        self._connection.execute(
            "INSERT INTO blanked_answer (record, answer, counts) VALUES (?, ?, ?)"
            " ON CONFLICT (record) DO UPDATE SET counts = MIN(counts, excluded.counts)",
            (str(record.identifier), str(record.superseded_record), int(counts)),
        )


class MediumMoved(_ChangeHandler):
    """Keeps the deployment of a medium that a coordinator moved (UC-14 V3, D-681)."""

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the row of a record of a moved medium, or drop it when the check refused it.

        Args:
            record: A CardMedium record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        del arrival  # The move counts from the moment it is made, unless the check refuses it.
        if record.verdict is Verdict.NOT_COUNTED:
            self._connection.execute(
                "DELETE FROM moved_medium WHERE record = ?", (str(record.identifier),)
            )
            return
        body = read_keys(_MoveReading, record)
        if body is None or body.moved_from is None:
            return
        self._connection.execute(
            "INSERT OR REPLACE INTO moved_medium (record, medium, deployment, recorded_at)"
            " VALUES (?, ?, ?, ?)",
            (
                str(record.identifier),
                str(body.id),
                str(body.deployment),
                to_column(record.time),
            ),
        )


class DeploymentStationKept(_ChangeHandler):
    """Keeps the station of each deployment from the Field register's records (D-681)."""

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the deployment's station, or drop it when the arrival check refused the record.

        Args:
            record: A Deployment record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        del arrival  # The station counts from the moment it is recorded.
        if record.verdict is Verdict.NOT_COUNTED:
            self._connection.execute(
                "DELETE FROM deployment_station WHERE record = ?", (str(record.identifier),)
            )
            return
        body = read_keys(_DeploymentReading, record)
        if body is None:
            return
        self._connection.execute(
            "INSERT OR REPLACE INTO deployment_station (record, deployment, station, recorded_at)"
            " VALUES (?, ?, ?, ?)",
            (str(record.identifier), str(body.id), str(body.station), to_column(record.time)),
        )


class SequenceRemoved(_ChangeHandler):
    """Keeps a removed sequence, such as one that a regrouping replaced (UC-14 V8, D-833).

    A removal counts whether this computer made it or another one did. The computer that runs a
    sequence holds the copies of its media, so it must start that run again, while the computer
    that regrouped may hold no copy.
    """

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the removal of a sequence, or drop it when the arrival check refused it.

        Args:
            record: A SequenceRemoval record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        del arrival  # The removal counts from the moment it is known, unless the check refuses it.
        if record.verdict is Verdict.NOT_COUNTED:
            self._connection.execute(
                "DELETE FROM removed_sequence WHERE record = ?", (str(record.identifier),)
            )
            return
        body = read_keys(_RemovalReading, record)
        if body is None:
            return
        self._connection.execute(
            "INSERT OR IGNORE INTO removed_sequence (record, sequence) VALUES (?, ?)",
            (str(record.identifier), str(body.id)),
        )
