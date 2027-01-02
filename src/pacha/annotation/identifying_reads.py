"""What the identification of an animal reads of Annotation's own file (UC-48).

An expert names the individual of an animal after the species field is Final. The reads take
Annotation's own file, change nothing and give plain rows; the service adds what Media and the
Field register keep, and ``identifying`` turns the rows into the data of the local API (D-1057).
"""

import json
import sqlite3
import uuid
from collections.abc import Collection, Iterable
from dataclasses import dataclass
from typing import Final

from pacha.annotation.merges import individual_kept
from pacha.annotation.reviewing import HeldRow
from pacha.shared_kernel.dtos import ViewFlank
from pacha.shared_kernel.enumerations import (
    AnswerState,
    FieldKind,
    FieldState,
    Flank,
    IndividualState,
)
from pacha.shared_kernel.given_answers import IS_HER_LATEST, STILL_ANSWERS
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    IndividualId,
    MediaId,
    ObservationId,
    PersonId,
    SequenceId,
    SpeciesId,
    TrackId,
)

# The field of a track that answers an observation field of one kind. Every statement below joins
# only fixed text, so no input reaches a statement's text.
_FIELD_OF_TRACK: Final = (
    "SELECT f.id FROM field_of_a_sequence f JOIN observation_field o ON o.id = f.field"
    " WHERE f.track = ? AND o.kind = ? ORDER BY f.id LIMIT 1"
)
# The species that the animal's species field became Final on, when the organisation tells that
# species apart (UC-48 pre, D-284). A field that is Open, or Final on a species whose animals
# nobody identifies, leaves the animal no individual to ask for.
_SPECIES_OF_THE_ANIMAL: Final = (
    "SELECT v.field_value FROM field_of_a_sequence f"
    " JOIN observation_field o ON o.id = f.field AND o.kind = ?"
    " JOIN field_of_a_sequence_final_values v ON v.field_of_a_sequence = f.id"
    " JOIN species s ON s.id = v.field_value"
    " WHERE f.track = ? AND f.state = ? AND s.identified_individually = 1"
)
# The answers of the field that are current and that no coordinator discarded, in the order their
# authors wrote them (D-521, D-371).
_ANSWERS: Final = (
    "SELECT a.id, a.classified_by, o.named_individual,"  # noqa: S608  # nosec B608  # Fixed text, no value.
    " a.picked_views, a.comment"
    " FROM answer a JOIN observation o ON o.id = a.id"
    " WHERE o.field_of_a_sequence = ? AND a.state = ?"
    f" AND {STILL_ANSWERS.format(answer='a')}"
    " ORDER BY o.classification_timestamp, a.id"
)
# The flanks that the counted answers of the field mark, the latest answer last. A discarded
# answer and one that waits for its arrival do not count, so every computer that holds the same
# records shows the same flank (D-1114, D-370, D-967).
_COUNTED_FLANKS: Final = (
    "SELECT v.medium, v.flank FROM answer_view_flank v JOIN answer a ON a.id = v.answer"
    " JOIN observation o ON o.id = a.id"
    " WHERE o.field_of_a_sequence = ? AND a.counted = 1 AND a.state = ?"
    " ORDER BY o.classification_timestamp, a.id"
)
_FLANKS_OF_ANSWER: Final = "SELECT medium, flank FROM answer_view_flank WHERE answer = ?"
# Her own answers that name an individual on the other tracks of the sequence (D-274). An answer
# that she wrote again names nothing more, even while the later one waits for its arrival, so the
# individual is free for this track (UC-02 V15.3, D-371).
_NAMING_ON_OTHER_TRACKS: Final = (
    "SELECT o.id, o.named_individual, f.track"  # noqa: S608  # nosec B608  # Fixed text, no value.
    " FROM observation o JOIN answer a ON a.id = o.id"
    " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence"
    " WHERE a.classified_by = ? AND a.state = ? AND o.named_individual IS NOT NULL"
    f" AND f.sequence = ? AND f.track != ? AND {STILL_ANSWERS.format(answer='a')}"
    f" AND {IS_HER_LATEST.format(answer='a', observation='o')}"
    " ORDER BY o.id"
)


@dataclass(frozen=True, slots=True)
class IndividualAnswerRow:
    """One current answer on an individual field, as the file keeps it.

    Attributes:
        answer: The answer's identifier.
        author: Who answered.
        individual: The individual that it names, or None for «not identifiable».
        views: The views that she picked as the best ones, sorted.
        flanks: The flank that she marked on each view.
        comment: Her comment, or None.
    """

    answer: ObservationId
    author: PersonId
    individual: IndividualId | None
    views: tuple[MediaId, ...]
    flanks: frozenset[ViewFlank]
    comment: str | None


@dataclass(frozen=True, slots=True)
class MergeStatus:
    """The state of one individual of the catalogue, with the code that absorbed it.

    Attributes:
        state: Proposed, Confirmed, Merged or Deleted.
        merged_into: The individual kept by the merge that stands, or None when none stands.
    """

    state: IndividualState
    merged_into: IndividualId | None


class IdentifyingReads:
    """Reads the animals that wait for an individual and the answers on their individual field."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Keep the connection to Annotation's own file.

        Args:
            connection: The connection, open for reading.
        """
        self._connection = connection

    def field_of_track(self, track: TrackId, kind: FieldKind) -> FieldOfASequenceId | None:
        """Read the field of a track that answers an observation field of one kind.

        Args:
            track: The animal's track.
            kind: The kind of observation field, such as the individual.

        Returns:
            The field's row, or None when the track has no such field.
        """
        row = self._connection.execute(_FIELD_OF_TRACK, (str(track), kind.value)).fetchone()
        return None if row is None else FieldOfASequenceId(uuid.UUID(str(row[0])))

    def sequence_of(self, track: TrackId) -> SequenceId | None:
        """Read the sequence that a track belongs to.

        Args:
            track: The animal's track.

        Returns:
            The sequence, or None when the file holds no such track.
        """
        row = self._connection.execute(
            "SELECT sequence FROM track WHERE id = ?", (str(track),)
        ).fetchone()
        return None if row is None else SequenceId(uuid.UUID(str(row[0])))

    def species_of(self, track: TrackId) -> SpeciesId | None:
        """Read the species that the animal's species field became Final on.

        The organisation must tell the animals of that species apart (D-284).

        Args:
            track: The animal's track.

        Returns:
            The species, or None while the species field is Open, or is Final on a species that
            the organisation does not identify as individuals, or on none.
        """
        rows = self._connection.execute(
            _SPECIES_OF_THE_ANIMAL,
            (FieldKind.SPECIES.value, str(track), FieldState.FINAL.value),
        ).fetchall()
        return SpeciesId(uuid.UUID(str(rows[0][0]))) if len(rows) == 1 else None

    def animals_waiting(self, rows: Iterable[HeldRow]) -> dict[FieldOfASequenceId, TrackId]:
        """Keep the rows that are the individual field of an animal whose species field is Final.

        Args:
            rows: The rows that a person's open assignments hold.

        Returns:
            The track of each such row, by the row's field.
        """
        found: dict[FieldOfASequenceId, TrackId] = {}
        for row in rows:
            track = self._individual_track(row.field)
            if track is not None and self.species_of(track) is not None:
                found[row.field] = track
        return found

    def answers_on(self, field: FieldOfASequenceId) -> list[IndividualAnswerRow]:
        """Read the current answers on an individual field that no coordinator discarded.

        Args:
            field: The field's row.

        Returns:
            The answers, the earliest written first.
        """
        rows = self._connection.execute(_ANSWERS, (str(field), AnswerState.CURRENT.value))
        return [
            IndividualAnswerRow(
                answer=ObservationId(uuid.UUID(str(answer))),
                author=PersonId(uuid.UUID(str(author))),
                individual=None if named is None else IndividualId(uuid.UUID(str(named))),
                views=tuple(
                    sorted(MediaId(uuid.UUID(str(view))) for view in json.loads(str(views)))
                ),
                flanks=frozenset(
                    ViewFlank(medium=MediaId(uuid.UUID(str(medium))), flank=Flank(str(flank)))
                    for medium, flank in self._connection.execute(_FLANKS_OF_ANSWER, (answer,))
                ),
                comment=None if comment is None else str(comment),
            )
            for answer, author, named, views, comment in rows
        ]

    def latest_flanks(self, field: FieldOfASequenceId) -> dict[MediaId, Flank]:
        """Read the flank of each view that a counted answer on an individual field marks.

        Two people may mark one view differently, and the mark of the later answer stands, by the
        time she wrote it (D-371, D-1114).

        Args:
            field: The field's row.

        Returns:
            The flank of each marked view; a view that no counted answer marks is missing.
        """
        rows = self._connection.execute(_COUNTED_FLANKS, (str(field), AnswerState.CURRENT.value))
        return {MediaId(uuid.UUID(str(medium))): Flank(str(flank)) for medium, flank in rows}

    def state_of(self, individual: IndividualId) -> IndividualState | None:
        """Read the state that the file keeps for an individual.

        Args:
            individual: The individual.

        Returns:
            Its state, or None when the file holds no such individual.
        """
        row = self._connection.execute(
            "SELECT state FROM individual WHERE id = ?", (str(individual),)
        ).fetchone()
        return None if row is None else IndividualState(str(row[0]))

    def status_of(self, individual: IndividualId) -> MergeStatus | None:
        """Read whether an individual stays in the catalogue, was merged into another or deleted.

        A merge that stands makes the individual Merged, and a merge that its author undid does
        not (D-1015). Two merges never absorb one individual at once, and the lower merge
        identifier decides should a damaged file hold two, so that every computer agrees.

        Args:
            individual: The individual.

        Returns:
            Its state and the individual kept, or None when the file holds no such individual.
        """
        stored = self.state_of(individual)
        if stored is None:
            return None
        row = self._connection.execute(
            "SELECT kept FROM merge WHERE absorbed = ? AND undone_at IS NULL ORDER BY id LIMIT 1",
            (str(individual),),
        ).fetchone()
        if row is None:
            return MergeStatus(stored, None)
        return MergeStatus(IndividualState.MERGED, IndividualId(uuid.UUID(str(row[0]))))

    def answer_naming_on_other_track(
        self,
        member: PersonId,
        individual: IndividualId,
        *,
        sequence: SequenceId,
        track: TrackId | None,
        replaced: Collection[TrackId] = (),
    ) -> tuple[ObservationId, TrackId] | None:
        """Find her own latest answer that names the individual on another track of the sequence.

        One individual cannot be on two tracks of a sequence. A standing merge sends an answer for
        the absorbed code to the code kept, so two codes that a merge joins are one individual
        here (UC-48 E4, I-52, D-1015). The earlier answers of others stay hidden from her, so only
        her own answers are read (D-274).

        Args:
            member: The expert or specialist who answers.
            individual: The individual that she names now.
            sequence: The animal's sequence.
            track: The animal's track; a field with no track has no other track to compare with.
            replaced: The tracks whose individual the same save answers again, so that she may swap
                two individuals in one save (UC-02 V10.3).

        Returns:
            Her answer and the other track that it belongs to, or None when none names it.
        """
        wanted = individual_kept(self._connection, individual)
        rows = self._connection.execute(
            _NAMING_ON_OTHER_TRACKS,
            (
                str(member),
                AnswerState.CURRENT.value,
                str(sequence),
                None if track is None else str(track),
            ),
        ).fetchall()
        for answer, named, other in rows:
            if TrackId(uuid.UUID(str(other))) in replaced:
                continue
            if individual_kept(self._connection, IndividualId(uuid.UUID(str(named)))) == wanted:
                return ObservationId(uuid.UUID(str(answer))), TrackId(uuid.UUID(str(other)))
        return None

    def _individual_track(self, field: FieldOfASequenceId) -> TrackId | None:
        row = self._connection.execute(
            "SELECT f.track FROM field_of_a_sequence f JOIN observation_field o ON o.id = f.field"
            " WHERE f.id = ? AND o.kind = ? AND f.track IS NOT NULL",
            (str(field), FieldKind.INDIVIDUAL.value),
        ).fetchone()
        return None if row is None else TrackId(uuid.UUID(str(row[0])))
