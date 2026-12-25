"""The reads behind the individual pick of an animal: its species, the known individuals, sightings.

An annotator names the individual of an animal whose species the organisation tells apart
(UC-02 V15), and the screens of the catalogue show each individual's sightings (UC-49). The reads
take Annotation's own file, change nothing and give plain rows; the service adds the file states
that Media holds and the stations that the Field register holds (D-1057).
"""

import functools
import json
import sqlite3
import uuid
from dataclasses import dataclass
from typing import Final

from pacha.annotation import domain
from pacha.annotation.consensus.experts import ExpertsInForce
from pacha.annotation.consensus.named_species import NAMES_ANOTHER_SPECIES
from pacha.annotation.undone_merges import FieldAhead, fields_ahead
from pacha.shared_kernel.enumerations import (
    AnswerState,
    FieldKind,
    FieldState,
    Flank,
    IndividualState,
)
from pacha.shared_kernel.identifiers import (
    CharacteristicId,
    IndividualId,
    MediaId,
    PersonId,
    SequenceId,
    SpeciesId,
    TrackId,
)

# Her latest current answer on the species field of the track, whose value is a species of the
# organisation's list (UC-02 V15.1). A discarded answer counts as no answer (D-521).
_SPECIES_ANSWERED = (
    "SELECT v.field_value FROM answer a JOIN observation o ON o.id = a.id"
    " JOIN field_of_a_sequence s ON s.id = o.field_of_a_sequence"
    " JOIN observation_field f ON f.id = s.field JOIN observation_values v ON v.observation = a.id"
    " WHERE a.classified_by = ? AND s.track = ? AND f.kind = ? AND a.state = ?"
    " AND a.id NOT IN (SELECT answer FROM discard_discarded_answers)"
    " ORDER BY o.classification_timestamp DESC, a.id DESC LIMIT 1"
)
_CONFIRMED_OF_A_SPECIES = (
    "SELECT id, code FROM individual WHERE species = ? AND state = ? AND deleted_at IS NULL"
    " AND id NOT IN (SELECT absorbed FROM merge WHERE undone_at IS NULL) ORDER BY code, id"
)
HELD_BY_MERGES: Final = (
    "WITH RECURSIVE held(id) AS (SELECT ? UNION SELECT m.absorbed FROM merge m"
    " JOIN held h ON m.kept = h.id WHERE m.undone_at IS NULL)"
)
"""The individual of the first parameter and each one that a standing merge absorbed into it."""

# A sighting of an individual is a track that names it, or names an individual that a standing
# merge absorbed into it (UC-49 V1). A track that a join or a give ended is no animal any more
# (UC-02 V7.4).
_SIGHTING_TRACKS: Final = (
    HELD_BY_MERGES  # noqa: S608  # nosec B608  # The joined parts are module constants.
    + " SELECT t.id, t.sequence FROM track t"
    " WHERE t.individual IN (SELECT id FROM held)"
    " AND t.id NOT IN (SELECT removed FROM removal_record)"
)
_HELD_IDS: Final = (
    HELD_BY_MERGES  # noqa: S608  # nosec B608  # The joined parts are module constants.
    + " SELECT id FROM held"
)
# The sequence, field and state of each counting answer that names the individual, from which
# the pending sequences come (UC-49 main-retrieve.2). An answer that stopped counting, such as
# one that named the individual of a species that was corrected, names nobody any more (D-286),
# and nobody is asked the fields of a track that a join or a give ended (UC-02 V7.4).
_NAMING_FIELDS: Final = (
    HELD_BY_MERGES  # noqa: S608  # nosec B608  # The joined parts are module constants.
    + " SELECT o.sequence,"  # noqa: S608  # nosec B608  # The joined parts are module constants.
    " f.id, f.state FROM observation o"
    " JOIN answer a ON a.id = o.id"
    " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence"
    " WHERE o.named_individual IN (SELECT id FROM held) AND a.counted = 1"
    f" AND NOT {NAMES_ANOTHER_SPECIES}"
    " AND f.track NOT IN (SELECT removed FROM removal_record)"
)


@dataclass(frozen=True, slots=True)
class KnownIndividual:
    """One confirmed individual of a species, as the catalogue keeps it.

    Attributes:
        individual: The individual.
        code: Its code, or None before it has one.
        characteristics: Each characteristic with the wording it shows in its original language.
        photos: The medium and the flank of each reference photo, the best one first.
        sightings: The sequences where a track names the individual, each once.
    """

    individual: IndividualId
    code: str | None
    characteristics: tuple[tuple[CharacteristicId, str], ...]
    photos: tuple[tuple[MediaId, Flank], ...]
    sightings: tuple[SequenceId, ...]


class IndividualReads:
    """Reads the species of an animal, the individuals of that species and their sightings.

    The first read of sightings or of pending sequences judges the fields that a waiting undoing
    changes, and every later read of the same reader shares that judgement. A list of many
    individuals therefore judges each field once (QA-6). A caller makes one reader for each query
    or act, since the reader never judges a second time.
    """

    def __init__(self, connection: sqlite3.Connection, experts: ExpertsInForce | None) -> None:
        """Keep the connection to Annotation's own file and the reader of the experts.

        Args:
            connection: The connection, open for reading.
            experts: Reads the experts on hand for the waiver of an absent expert, as the
                subscriber does (D-273); None waives nothing.
        """
        self._connection = connection
        self._experts = experts

    def species_answered(self, annotator: PersonId, track: TrackId) -> SpeciesId | None:
        """Read the species that her current answer gives the animal.

        Args:
            annotator: The annotator.
            track: The animal's track.

        Returns:
            The species, or None when she has not answered the species field of the track.
        """
        row = self._connection.execute(
            _SPECIES_ANSWERED,
            (str(annotator), str(track), FieldKind.SPECIES.value, AnswerState.CURRENT.value),
        ).fetchone()
        return None if row is None else SpeciesId(uuid.UUID(str(row[0])))

    def identified_individually(self, species: SpeciesId) -> bool:
        """Tell whether the organisation tells the animals of the species apart (UC-02 V15).

        Args:
            species: The species.

        Returns:
            True when its animals are identified as individuals.
        """
        row = self._connection.execute(
            "SELECT identified_individually FROM species WHERE id = ?", (str(species),)
        ).fetchone()
        return row is not None and bool(row[0])

    def confirmed_of(self, species: SpeciesId) -> list[KnownIndividual]:
        """Read the confirmed individuals of a species, with what the pick shows of each.

        A merged individual and a deleted one stay out, since the catalogue offers neither.

        Args:
            species: The species.

        Returns:
            One entry for each individual, in the order of their codes.
        """
        rows = self._connection.execute(
            _CONFIRMED_OF_A_SPECIES, (str(species), IndividualState.CONFIRMED.value)
        ).fetchall()
        return [
            KnownIndividual(
                individual=IndividualId(uuid.UUID(str(individual))),
                code=None if code is None else str(code),
                characteristics=self._characteristics(str(individual)),
                photos=self._photos(str(individual)),
                sightings=tuple(self.sightings_of(IndividualId(uuid.UUID(str(individual))))),
            )
            for individual, code in rows
        ]

    def sightings_of(self, individual: IndividualId) -> list[SequenceId]:
        """Read the sequences where a track names the individual.

        Args:
            individual: The individual.

        Returns:
            The sequences, each once, in no set order, since the contract names none (UC-02 V15.1).
        """
        return list(dict.fromkeys(sequence for _, sequence in self.sighting_tracks(individual)))

    def sighting_tracks(self, individual: IndividualId) -> list[tuple[TrackId, SequenceId]]:
        """Read the tracks that are sightings of the individual, each with its sequence.

        Every read and count of one individual's sightings goes through here, so two readers
        never disagree on which tracks count. While the undoing of a merge waits, each track goes
        to the individual that its field will name once the undoing arrives (UC-49 V5.2,
        D-1015).

        Args:
            individual: The individual.

        Returns:
            The sightings, in the order of the tracks' identifiers.
        """
        shown = {
            TrackId(uuid.UUID(str(track))): SequenceId(uuid.UUID(str(sequence)))
            for track, sequence in self._connection.execute(_SIGHTING_TRACKS, (str(individual),))
        }
        held = {str(found) for (found,) in self._connection.execute(_HELD_IDS, (str(individual),))}
        for ahead in self._ahead:
            if str(ahead.individual) in held:
                shown[ahead.track] = ahead.sequence
            else:
                shown.pop(ahead.track, None)
        return sorted(shown.items(), key=lambda each: str(each[0]))

    def pending_sequences(self, individual: IndividualId) -> int:
        """Count the sequences whose answers name the individual before the field is Final.

        While the undoing of a merge waits, a field counts by the state that it will have once
        the undoing arrives (UC-49 V5.2).

        Args:
            individual: The individual.

        Returns:
            The number of such sequences, each once.
        """
        ahead = {str(each.field): each.state for each in self._ahead}
        rows = self._connection.execute(_NAMING_FIELDS, (str(individual),))
        return len(
            {
                sequence
                for sequence, field, state in rows
                if ahead.get(str(field), FieldState(str(state))) is not FieldState.FINAL
            }
        )

    @functools.cached_property
    def _ahead(self) -> tuple[FieldAhead, ...]:
        # The individual fields as they will stand once the waiting undoings arrive.
        return tuple(fields_ahead(self._connection, self._experts))

    def _characteristics(self, individual: str) -> tuple[tuple[CharacteristicId, str], ...]:
        rows = self._connection.execute(
            "SELECT c.id, c.wording FROM individual_characteristics x"
            " JOIN characteristic c ON c.id = x.characteristic WHERE x.individual = ?"
            " ORDER BY c.id",
            (individual,),
        ).fetchall()
        return tuple(
            (
                CharacteristicId(uuid.UUID(str(identifier))),
                domain.wording_from_json(json.loads(str(wording))).original,
            )
            for identifier, wording in rows
        )

    def _photos(self, individual: str) -> tuple[tuple[MediaId, Flank], ...]:
        rows = self._connection.execute(
            "SELECT medium, flank FROM reference_photo WHERE individual = ?"
            " ORDER BY best DESC, added_at, id",
            (individual,),
        ).fetchall()
        return tuple((MediaId(uuid.UUID(str(medium))), Flank(str(flank))) for medium, flank in rows)
