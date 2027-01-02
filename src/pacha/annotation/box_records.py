"""The handlers that derive the tracks, their fields and their boxes from an annotator's records.

The commands of UC-02 V1, V7, V9 and V14 write these records (pacha.annotation.service):

- A Track record starts a new animal, and a FieldOfASequence record gives it its «Tipo de
  observación» field (D-802). Her first answer to each other field of a track writes such a
  record too (UC-02 main.3).
- A BoundingBox record places a box, or moves one to another animal as a new version that
  supersedes the one it replaces (D-265).
- A RemovalRecord whose body names what it removes ends a box, an answer or a behaviour span
  (D-228), or a track that she drew and that holds no box (UC-02 V7.4, D-440).

The author's computer shows each act at once, as it shows her answers. At the arrival, a record
counts only while the assignment of the box's answer is open, as her answers do (UC-02 E4, E9,
E13; D-370). A record that does not count stays in the history and loses its effect here: its
box goes, and a removal hides nothing more. A waiting move hides the box version it replaces,
and a waiting removal what it removes, through a removal_record row; the arrival deletes the
rows, as the removal of a partition lock does (pacha.annotation.subscriber). A replaced version
therefore leaves only through its own arrival or a counted move, so a move that does not count
shows that version again only when that version counted.

Every record of one act shares one time, so their identifiers sort at random inside their file,
and the bus hands them in that order (D-1091). No verdict here reads a row that another record
of the same act writes or deletes:

- A box record names its answer's assignment and is judged by the assignment's row, so it counts
  whether or not its answer has arrived.
- A counted answer removal ends the answer's boxes and spans with it, and a removal that finds
  its box or span already gone keeps its row as a counted one does.
"""

import json
import uuid
from typing import Final

from pydantic import BaseModel, ConfigDict, ValidationError

from pacha.annotation.consensus.corrections import holds_expert_role
from pacha.annotation.consensus.experts import ExpertsInForce
from pacha.annotation.domain import BoundingBox, FieldOfASequence, Track
from pacha.annotation.escalation_records import settle_escalations_of_field
from pacha.annotation.ports import RolesOnArrival
from pacha.annotation.restricted_answers import (
    reaction_judging_restrictions,
    refuse_restricted_answers,
)
from pacha.annotation.sequence_fields import (
    SequenceFieldBody,
    insert_field_row,
    let_answer_bring_refused_field,
    read_sequence_field,
)
from pacha.annotation.shown_records import set_locks_of_the_sequence, shown_by_text
from pacha.shared_kernel.bus import DerivedRows
from pacha.shared_kernel.enumerations import (
    AssignmentState,
    BatchState,
    BoxKind,
    TrackKind,
    TrackOrigin,
)
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    FieldOfASequenceId,
    MediaId,
    ObservationId,
    PersonId,
    SequenceId,
    TrackId,
)
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey

TRACK: Final = Track.record_type
FIELD_OF_A_SEQUENCE: Final = FieldOfASequence.record_type
BOUNDING_BOX: Final = BoundingBox.record_type

TRACK_ROWS: Final = DerivedRows(column="origin", values=frozenset({TrackOrigin.DETECTED.value}))
"""The track rows that a replay rebuilds: the detector's, whose proposals give them.

A drawn track is written once and never changed by a later record, so a replay that hands its
record again leaves the same row, and the row stays through the rebuild. A track of the detector
follows the first proposal that names it, and it leaves when that record stops counting
(pacha.annotation.proposal_records).
"""

_OPEN_STATES: Final = (
    AssignmentState.ISSUED.value,
    AssignmentState.BEING_WORKED.value,
    AssignmentState.COMPLETE.value,
)
_REMOVED_ROWS: Final = {
    BOUNDING_BOX: ("DELETE FROM bounding_box WHERE id = ?",),
    "Answer": (
        # A box or span cannot outlive its answer (A13, A88), so they end with it, whichever
        # removal of the act arrives first.
        "DELETE FROM bounding_box WHERE observation = ?",
        "DELETE FROM behaviour_span WHERE observation = ?",
        "DELETE FROM observation_values WHERE observation = ?",
        "DELETE FROM answer WHERE id = ?",
        "DELETE FROM observation WHERE id = ?",
    ),
    "BehaviourSpan": ("DELETE FROM behaviour_span WHERE id = ?",),
}
"""The statements that delete what a counted removal ends, by the type it removes."""


class _Keys(BaseModel):
    """The keys of a record's body that a handler reads; the other keys stay unread."""

    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")


class _TrackBody(_Keys):
    sequence: SequenceId
    number: int
    origin: TrackOrigin


class _BoxBody(_Keys):
    track: TrackId
    observation: ObservationId
    assignment: AssignmentId | None
    medium: MediaId
    box: tuple[float, float, float, float]
    kind: BoxKind
    score: float | None
    instant: int | None


class _RemovalBody(_Keys):
    removed: str
    removes: str


class _TrackRemovalBody(_Keys):
    removed: TrackId
    assignment: AssignmentId


def _keys[K: _Keys](model: type[K], record: Record) -> K | None:
    """Read a body's keys strictly; a body without them changes no row."""
    try:
        return model.model_validate_json(json.dumps(record.body))
    except ValidationError:
        return None


def _counts(own: OwnFile, record: Record, assignment: str | None) -> bool:
    """Tell whether a record arriving now counts: its assignment is open (D-370)."""
    if record.verdict is Verdict.NOT_COUNTED or assignment is None:
        return False
    row = own.connection.execute(
        "SELECT a.state, b.state FROM assignment a LEFT JOIN batch_assignment t ON t.id = a.id"
        " LEFT JOIN batch b ON b.id = t.batch WHERE a.id = ?",
        (assignment,),
    ).fetchone()
    return row is not None and row[0] in _OPEN_STATES and row[1] != BatchState.CANCELLED.value


class TrackHandler:
    """Derives a new animal's track, which counts as an animal until she labels it (D-288)."""

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file, which the subscriber's transaction has open.

        Args:
            own: The module's own file.
        """
        self._connection = own.connection

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the track's row once, and its arrival, which orders the tracks of one animal.

        Args:
            record: The track's record.
            arrival: The record's arrival key, or None while the record waits.
        """
        body = _keys(_TrackBody, record)
        if body is None:
            return
        self._connection.execute(
            "INSERT OR IGNORE INTO track (id, number, kind, origin, sequence, individual)"
            " VALUES (?, ?, ?, ?, ?, NULL)",
            (
                str(record.identifier),
                body.number,
                TrackKind.ANIMAL.value,
                body.origin.value,
                to_column(body.sequence),
            ),
        )
        if arrival is not None:
            # Of two drawn tracks of one animal, the one whose record arrived first stays
            # (pacha.annotation.consensus.matching).
            self._connection.execute(
                "UPDATE track SET arrived_at = ? WHERE id = ?",
                (to_column(arrival.stamp), str(record.identifier)),
            )


class FieldOfASequenceHandler:
    """Derives a field of a sequence, which stays Unannotated until an answer on it counts.

    The first answers of two annotators may each bring a record of one field, so the row takes
    the identifier that the record's body gives, and the second record finds the row there.
    """

    def __init__(self, own: OwnFile, *, people: RolesOnArrival | None = None) -> None:
        """Keep the module's own file and the reader of the roles.

        Args:
            own: The module's own file, which the subscriber's transaction has open.
            people: Reads who held a role when a record arrived; None judges no restriction.
        """
        self._connection = own.connection
        self._people = people

    @property
    def reaction(self) -> str:
        """The name of the rows that the handler derives, with the restriction (C52 of D-1079)."""
        return reaction_judging_restrictions(self)

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the field's row once; the consensus rule derives its state later (D-235).

        Args:
            record: The field's record.
            arrival: The record's arrival key, or None while the record waits.
        """
        body = read_sequence_field(record)
        if body is not None:
            self.keep(body, record, arrival)

    def keep(self, body: SequenceFieldBody, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the row of a field that a record creates, whatever the type of that record.

        A model's proposal creates the field that it names, as a person's record does
        (pacha.annotation.proposal_records).

        Args:
            body: The sequence, the observation field and the track that the field covers.
            record: The record that creates the field.
            arrival: The record's arrival key, or None while the record waits.
        """
        field = str(body.identifier)
        insert_field_row(
            self._connection,
            body.identifier,
            (body.sequence, body.field, body.track),
            # A coordinator may have shown the field before its own record arrived (D-1091).
            shown_by_text(self._connection, body.identifier),
        )
        # Answers may arrive before the row of their field. The restriction judges them here,
        # before a refused field takes their arrival and before an escalation settles (UC-02
        # E15, D-1091).
        refuse_restricted_answers(self._connection, self._people, body.identifier)
        if arrival is not None:
            self._keep_arrival(body.identifier, record, arrival)
        settle_escalations_of_field(self._connection, field)
        # A new field of the sequence is one more that a person must have shown before she showed
        # the whole sequence (C52 of D-1079).
        set_locks_of_the_sequence(self._connection, body.sequence)

    def _keep_arrival(self, field: FieldOfASequenceId, record: Record, arrival: ArrivalKey) -> None:
        if record.verdict is Verdict.NOT_COUNTED:
            # A refused record creates no field, and its row stays for the answers that name it
            # (D-370). The row keeps no arrival until a record of the field counts or an answer of
            # another person does, so a read of arrived rows alone leaves it out until then. The
            # mark tells record_sequence_answers that the next answer still has to create the
            # field.
            self._connection.execute(
                "UPDATE field_of_a_sequence SET refused = 1, made_here = NULL WHERE id = ?",
                (str(field),),
            )
            let_answer_bring_refused_field(self._connection, field)
            return
        # The row shows at once to its author. The draw of the random check, a batch's sequences
        # and the experts' check must come out alike on every computer, so they read a field only
        # from its arrival (UC-47 V6, D-1085). The bus hands the records in arrival order and
        # replays them all when one lands late, so of two records of one field the first handled
        # is the earlier, and its stamp stays (D-1091). An arrival that a match lent the field
        # yields to its own, so the field keeps one when the tracks part
        # (pacha.annotation.matched_tracks).
        self._connection.execute(
            "UPDATE field_of_a_sequence SET arrived_at = ?, arrived_by_match = NULL"
            " WHERE id = ? AND (arrived_at IS NULL OR arrived_by_match = 1)",
            (to_column(arrival.stamp), str(field)),
        )
        # A match may have made the row before this record arrived, on every computer or only on
        # the one where an answer waits. Its marks go now, also when an answer gave the row its
        # arrival, so every computer keeps the same row (D-694).
        self._connection.execute(
            "UPDATE field_of_a_sequence SET refused = 0, made_here = NULL WHERE id = ?",
            (str(field),),
        )


class BoundingBoxHandler:
    """Derives a placed or moved box, and judges it once its record arrives (D-370)."""

    def __init__(self, own: OwnFile, experts: ExpertsInForce | None = None) -> None:
        """Keep the module's own file, which the subscriber's transaction has open.

        Args:
            own: The module's own file.
            experts: Tells whether the author of a correction's box was an active expert at its
                arrival (UC-18 E6), or None where no reader is wired.
        """
        self._own = own
        self._experts = experts

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the box's version, and undo it at an arrival that does not count.

        Args:
            record: The box's record.
            arrival: The record's arrival key, or None while the record waits.
        """
        body = _keys(_BoxBody, record)
        if body is None:
            return
        connection = self._own.connection
        version = str(record.identifier)
        superseded = None if record.superseded_record is None else str(record.superseded_record)
        connection.execute(
            "INSERT OR REPLACE INTO bounding_box (id, box, kind, score, instant, medium,"
            " observation, track, arrived_at) VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8,"
            # The bus may hand a record again, and the box keeps its first arrival (C52 of D-1079).
            " (SELECT arrived_at FROM bounding_box WHERE id = ?1))",
            (
                version,
                json.dumps(list(body.box)),
                body.kind.value,
                body.score,
                body.instant,
                to_column(body.medium),
                to_column(body.observation),
                to_column(body.track),
            ),
        )
        if arrival is None:
            if superseded is not None:
                # A waiting move hides the version it replaces, as a waiting removal hides its
                # row, and deletes nothing. That version therefore leaves only through its own
                # arrival or a counted move, so a move that does not count shows that version
                # again only when that version counted (D-370).
                connection.execute(
                    "INSERT OR IGNORE INTO removal_record (id, removed) VALUES (?, ?)",
                    (version, superseded),
                )
            return
        # The arrival ends the hiding on the author's computer, so every computer keeps the
        # same rows, and the move's own verdict decides which version stays.
        connection.execute("DELETE FROM removal_record WHERE id = ?", (version,))
        if self._box_counts(record, body.assignment, arrival):
            connection.execute(
                "UPDATE bounding_box SET arrived_at = ? WHERE id = ? AND arrived_at IS NULL",
                (to_column(arrival.stamp), version),
            )
            if superseded is not None:
                connection.execute("DELETE FROM bounding_box WHERE id = ?", (superseded,))
            return
        # The record stays in the history, and its own version leaves the module's file.
        connection.execute("DELETE FROM bounding_box WHERE id = ?", (version,))

    def _box_counts(
        self, record: Record, assignment: AssignmentId | None, arrival: ArrivalKey
    ) -> bool:
        # A correction's box names no assignment, so its author's role decides (UC-18 E6).
        if assignment is None:
            return record.verdict is not Verdict.NOT_COUNTED and holds_expert_role(
                self._experts, record, arrival
            )
        return _counts(self._own, record, str(assignment))


def handle_work_removal(own: OwnFile, record: Record, arrival: ArrivalKey | None) -> bool:
    """End an annotator's box, answer or span that a removal names, if the removal is hers.

    The removal's row hides the removed row from her at once, and the arrival deletes the
    removed row when the removal counts, or deletes the removal's row when it does not.

    Args:
        own: The module's own file.
        record: The removal's record.
        arrival: The record's arrival key, or None while the record waits.

    Returns:
        True when the body names a removal of such work, so no other branch handles it.
    """
    body = _keys(_RemovalBody, record)
    if body is None or body.removes not in _REMOVED_ROWS:
        return False
    observation = _observation_of(own, body)
    if observation is None:
        if arrival is not None:
            # The answer's removal of the same act may have arrived first and ended this box
            # or span. The removal then keeps its row as a counted one does, so every computer
            # keeps the same rows whichever removal arrives first (D-1091).
            _keep(own, record, body.removed, kept=record.verdict is not Verdict.NOT_COUNTED)
        return True
    if not _authored_by(own, observation, record.author):
        # Only her own work ends, so a removal of another person's work leaves no trace.
        return True
    if arrival is None:
        _keep(own, record, body.removed, kept=True)
        return True
    counted = _counts(own, record, _assignment_of(own, observation))
    if counted:
        for statement in _REMOVED_ROWS[body.removes]:
            own.connection.execute(statement, (body.removed,))
    _keep(own, record, body.removed, kept=counted)
    return True


def handle_track_removal(own: OwnFile, record: Record, arrival: ArrivalKey | None) -> bool:
    """End a drawn track that a removal names, while the removal counts.

    The removal's row hides the track from every read at once. A counted arrival keeps the row
    with its arrival stamp, and one that does not count deletes it, so the track shows again.
    The draw of the random check leaves the track's rows out only once that stamp is there,
    since a waiting removal has no place yet in the arrival order that every computer shares
    (D-1085, D-1091). The track's own row
    always stays with its number, so no later track of the sequence takes that number (I-11).
    A detector's track never ends this way, since the detector's tracks stay recorded (Q1 of
    clear_proposals).

    Args:
        own: The module's own file.
        record: The removal's record.
        arrival: The record's arrival key, or None while the record waits.

    Returns:
        True when the body names a removal of a track, so no other branch handles it.
    """
    if record.body.get("removes") != TRACK:
        return False
    body = _keys(_TrackRemovalBody, record)
    if body is None:
        # A body without its assignment cannot be judged, so it changes no row (D-370).
        return True
    removed = str(body.removed)
    row = own.connection.execute(
        "SELECT origin, sequence FROM track WHERE id = ?", (removed,)
    ).fetchone()
    if row is None or row[0] != TrackOrigin.DRAWN.value:
        return True
    _judge_track_removal(own, record, arrival, body)
    # The removal hides the track's field, or shows it again, so the sequence has one field fewer
    # or more to show before a person showed the whole sequence (C52 of D-1079).
    set_locks_of_the_sequence(own.connection, SequenceId(uuid.UUID(str(row[1]))))
    return True


def _judge_track_removal(
    own: OwnFile, record: Record, arrival: ArrivalKey | None, body: _TrackRemovalBody
) -> None:
    """Keep the removal's row while it waits or counts, and delete it when it does not count."""
    removed = str(body.removed)
    if arrival is None:
        _keep(own, record, removed, kept=True)
        return
    # The assignment's row judges the removal, as it judges her boxes, because the records of
    # one act arrive in any order (D-1091).
    if not _counts(own, record, str(body.assignment)):
        _keep(own, record, removed, kept=False)
        return
    own.connection.execute(
        "INSERT INTO removal_record (id, removed, arrived_at) VALUES (?, ?, ?)"
        " ON CONFLICT (id) DO UPDATE SET arrived_at = excluded.arrived_at",
        (str(record.identifier), removed, to_column(arrival.stamp)),
    )


def _keep(own: OwnFile, record: Record, removed: str, *, kept: bool) -> None:
    """Keep the removal's row, which hides what it removes, or delete it when it hides nothing."""
    if kept:
        own.connection.execute(
            "INSERT OR IGNORE INTO removal_record (id, removed) VALUES (?, ?)",
            (str(record.identifier), removed),
        )
    else:
        own.connection.execute("DELETE FROM removal_record WHERE id = ?", (str(record.identifier),))


def _assignment_of(own: OwnFile, observation: str) -> str | None:
    """Give the assignment of an answer, which judges a removal of its work (D-370)."""
    row = own.connection.execute(
        "SELECT assignment FROM answer WHERE id = ?", (observation,)
    ).fetchone()
    return None if row is None else str(row[0])


def _observation_of(own: OwnFile, body: _RemovalBody) -> str | None:
    """Give the answer that the removed box, answer or span belongs to, if its row exists."""
    statement = {
        BOUNDING_BOX: "SELECT observation FROM bounding_box WHERE id = ?",
        "Answer": "SELECT id FROM answer WHERE id = ?",
        "BehaviourSpan": "SELECT observation FROM behaviour_span WHERE id = ?",
    }[body.removes]
    row = own.connection.execute(statement, (body.removed,)).fetchone()
    return None if row is None else str(row[0])


def _authored_by(own: OwnFile, observation: str, author: PersonId) -> bool:
    row = own.connection.execute(
        "SELECT 1 FROM answer WHERE id = ? AND classified_by = ?", (observation, str(author))
    ).fetchone()
    return row is not None
