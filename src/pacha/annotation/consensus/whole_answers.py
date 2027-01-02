"""What one field of a sequence reads from a person's answers on its other fields.

A person answers a sequence as a whole: she describes its animals, or she says that it is a blank.
The rule judges one field at a time, and three of its readings need her other answers:

- a blank and an answer on an animal contradict each other, so the newer one of the same person
  takes the place of the older one (D-241);
- an animal that anyone reports disputes a blank (D-277, D-978);
- a count above the animals that she named as one species is one that she raised by hand, which
  agrees with a count close to it (D-693, UC-02 E5).

No record states these readings. Every computer works them out from the same answers, so they end
with the same votes whatever the order of arrival (C52 of D-1079).
"""

import datetime as dt
import enum
import json
import sqlite3
import uuid
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from typing import Any, Final

from pacha.annotation.answering import COUNT_COLUMN, SPECIES_COLUMN
from pacha.annotation.consensus.rule import CountedAnswer, arrival_order
from pacha.annotation.domain import PEOPLE_TERMS
from pacha.shared_kernel.enumerations import AnswerKind, Role
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    FieldValueId,
    ObservationId,
    OrganisationId,
    PersonId,
    RecordId,
    SequenceId,
    TrackId,
)
from pacha.shared_kernel.values import ArrivalKey

TYPE_COLUMN: Final = "observationType"
"""The Camtrap DP column that the fixed field «Tipo de observación» fills."""
BLANK_TERM: Final = "blank"
"""The Camtrap DP term of the value that says that a sequence shows nothing."""

_NAMES_BLANK: Final = (
    "EXISTS (SELECT 1 FROM observation_values bv"  # noqa: S608  # nosec B608  # Joins a constant only.
    " JOIN field_value bf ON bf.id = bv.field_value"
    f" WHERE bv.observation = o.id AND bf.camtrap_term = '{BLANK_TERM}')"
)
# A blank is an answer on the whole sequence, which names no track.
IS_BLANK: Final = f"(s.track IS NULL AND {_NAMES_BLANK})"
"""Tells whether the answer o on the field s of a sequence says that the sequence is a blank."""

# The order in which a person wrote her answers, as ``current`` of the rule reads it: by the trusted
# time, then by the arrival order that every computer shares (D-371, D-1091).
_WRITTEN: Final = "o.classification_timestamp, COALESCE(a.counted_later_at, o.arrived_at), o.id"
BLANKS_OF_SEQUENCE: Final = (
    "blank (author, made_at, arrived_at, id) AS MATERIALIZED ("  # noqa: S608  # nosec B608  # Joins constants only.
    f"SELECT a.classified_by, {_WRITTEN} FROM field_of_a_sequence s"
    " JOIN observation o ON o.field_of_a_sequence = s.id JOIN answer a ON a.id = o.id"
    f" WHERE s.sequence = :sequence AND a.counted = 1 AND o.arrived_at IS NOT NULL AND {IS_BLANK})"
)
"""The table ``blank``, for a WITH clause: the blanks of the sequence ``:sequence`` that count."""
IS_WITHDRAWN: Final = (
    "EXISTS (SELECT 1 FROM blank"  # noqa: S608  # nosec B608  # Joins a constant only.
    " WHERE blank.author = a.classified_by"
    f" AND (blank.made_at, blank.arrived_at, blank.id) > ({_WRITTEN}))"
)
"""Tells whether a newer blank of its author took the place of the answer a, whose observation is o,
in a statement that opens with ``BLANKS_OF_SEQUENCE`` (D-241)."""

# The empty answer that a box opens says nothing yet, so it reports no animal (UC-02 V14).
_WHOLE_ANSWERS: Final = (
    "SELECT o.id,"  # noqa: S608  # nosec B608  # Joins constants only.
    " a.classified_by, COALESCE(a.counted_later_at, o.arrived_at), a.author_role,"
    f" o.classification_timestamp, s.track, {_NAMES_BLANK},"
    " of.camtrap_column IS :type,"
    " (SELECT v.field_value FROM observation_values v JOIN field_value f ON f.id = v.field_value"
    "  WHERE v.observation = o.id AND of.camtrap_column = :type"
    "  AND f.camtrap_term IN (SELECT value FROM json_each(:people)) ORDER BY f.id LIMIT 1)"
    " FROM observation o JOIN answer a ON a.id = o.id"
    " JOIN field_of_a_sequence s ON s.id = o.field_of_a_sequence"
    " JOIN observation_field of ON of.id = s.field"
    " WHERE s.sequence = :sequence AND o.arrived_at IS NOT NULL AND a.counted = 1"
    f" AND (s.track IS NOT NULL OR {IS_BLANK})"
    " AND (a.answer_kind <> :value OR o.number_value IS NOT NULL OR o.named_individual IS NOT NULL"
    "  OR EXISTS (SELECT 1 FROM observation_values v WHERE v.observation = o.id))"
)
# An answer that names no species, such as one of not visible, still takes the place of the species
# that she named before, so the statement keeps its row without a value.
_SPECIES_AND_BLANKS: Final = (
    "SELECT o.id,"  # noqa: S608  # nosec B608  # Joins constants only.
    " a.classified_by, s.sequence, s.track, v.field_value FROM observation o"
    " JOIN answer a ON a.id = o.id JOIN field_of_a_sequence s ON s.id = o.field_of_a_sequence"
    " JOIN observation_field of ON of.id = s.field"
    " LEFT JOIN observation_values v ON v.observation = o.id"
    " WHERE of.organisation = :organisation"
    f" AND ((of.camtrap_column = :species AND s.track IS NOT NULL) OR {IS_BLANK})"
    " AND o.arrived_at IS NOT NULL AND a.counted = 1"
)
_IN_EVERY_SEQUENCE: Final = f"{_SPECIES_AND_BLANKS} ORDER BY {_WRITTEN}"
# The judge reads one sequence for each count, so this read has a condition of its own, which finds
# the sequence by its index. One condition for both reads would make SQLite go through every answer
# of the file at each count, and a change of the rule would miss its hour (QA-8).
_IN_ONE_SEQUENCE: Final = f"{_SPECIES_AND_BLANKS} AND s.sequence = :sequence ORDER BY {_WRITTEN}"
_JUDGED_TOGETHER: Final = (
    "SELECT DISTINCT other.id FROM field_of_a_sequence given"
    " JOIN observation_field gf ON gf.id = given.field"
    " JOIN field_of_a_sequence other ON other.sequence = given.sequence"
    " JOIN observation_field of ON of.id = other.field"
    " WHERE given.id IN (SELECT value FROM json_each(:fields)) AND ("
    " (given.track IS NOT NULL AND other.track IS NULL AND of.camtrap_column = :type)"
    " OR (given.track IS NULL AND gf.camtrap_column = :type AND other.track IS NOT NULL)"
    " OR (gf.camtrap_column = :species AND of.camtrap_column = :count))"
    " ORDER BY other.id"
)


def animals_of_species(
    connection: sqlite3.Connection,
    organisation: OrganisationId,
    sequence: SequenceId | None = None,
    without: frozenset[ObservationId] = frozenset(),
) -> dict[tuple[PersonId, TrackId], int]:
    """Count, for each person and animal, the animals of its sequence that she named alike.

    Her blank ends the species that she named before it, as it ends her other answers on the animals
    (D-241). ``get_current_answer`` leaves them out too, so both read one count as raised.

    Args:
        connection: The connection to Annotation's own file.
        organisation: The organisation whose answers are read.
        sequence: The one sequence to read, or None for all of them.
        without: The answers to leave out, as if they did not count.

    Returns:
        The number of animals, by person and animal; an animal without her species has no entry.
    """
    rows = connection.execute(
        _IN_EVERY_SEQUENCE if sequence is None else _IN_ONE_SEQUENCE,
        {
            "species": SPECIES_COLUMN,
            "organisation": str(organisation),
            "sequence": None if sequence is None else str(sequence),
        },
    )
    left_out = {str(answer) for answer in without}
    named: defaultdict[tuple[str, str], dict[str, str]] = defaultdict(dict)
    # The rows go from her oldest answer to her newest, so the species she named last stays.
    for answer, author, shown, track, value in rows:
        species = named[author, shown]
        if answer in left_out:
            continue
        if track is None:
            species.clear()
        elif value is None:
            species.pop(track, None)
        else:
            species[track] = value
    counted: dict[tuple[PersonId, TrackId], int] = {}
    for (author, _), species in named.items():
        alike = Counter(species.values())
        for track, value in species.items():
            counted[PersonId(uuid.UUID(author)), TrackId(uuid.UUID(track))] = alike[value]
    return counted


def holds_a_blank(connection: sqlite3.Connection, sequence: SequenceId) -> bool:
    """Tell whether anyone ever answered that a sequence is a blank.

    Args:
        connection: The connection to Annotation's own file.
        sequence: The sequence.

    Returns:
        True when the type of observation has a row for the whole sequence, which only a blank
        creates.
    """
    found = connection.execute(
        "SELECT 1 FROM field_of_a_sequence s JOIN observation_field f ON f.id = s.field"
        " WHERE s.sequence = ? AND s.track IS NULL AND f.camtrap_column = ? LIMIT 1",
        (str(sequence), TYPE_COLUMN),
    ).fetchone()
    return found is not None


def judged_together(
    connection: sqlite3.Connection, fields: Iterable[FieldOfASequenceId]
) -> list[FieldOfASequenceId]:
    """Name the fields whose reading changes when other fields of their sequence change.

    An answer on an animal changes the reading of the sequence's blank, a blank changes the reading
    of every animal, and a species changes which counts are raised.

    Args:
        connection: The connection to Annotation's own file.
        fields: The fields that a record touched.

    Returns:
        The other fields to judge again, which may name some of the given ones.
    """
    rows = connection.execute(
        _JUDGED_TOGETHER,
        {
            "fields": json.dumps([str(field) for field in fields]),
            "type": TYPE_COLUMN,
            "species": SPECIES_COLUMN,
            "count": COUNT_COLUMN,
        },
    )
    return [FieldOfASequenceId(uuid.UUID(str(field))) for (field,) in rows]


class _Shown(enum.Enum):
    """What a track shows to a person who saw neither a person nor a vehicle on it."""

    ANIMAL = enum.auto()
    NOTHING = enum.auto()


@dataclass(frozen=True)
class _WholeAnswer:
    """One counted answer, as another field of its sequence reads it.

    Attributes:
        counted: The answer, which names no value yet.
        track: The animal it describes, or None for a blank, which covers the whole sequence.
        gives_type: Whether it says what the track shows: an animal, a person, a vehicle or nothing.
        shown: What it says that the track shows, where the value «person» or «vehicle» stands for
            itself. An answer on another field describes an animal.
    """

    counted: CountedAnswer
    track: TrackId | None
    gives_type: bool
    shown: FieldValueId | _Shown


class WholeAnswers:
    """Reads the answers of one sequence that bear on a field beside the field's own answers."""

    def __init__(
        self,
        connection: sqlite3.Connection,
        sequence: SequenceId,
        without: frozenset[ObservationId] = frozenset(),
    ) -> None:
        """Read the counted answers of the sequence, the oldest first.

        Args:
            connection: The connection to Annotation's own file.
            sequence: The sequence.
            without: The answers to leave out, as if they did not count.
        """
        rows = connection.execute(
            _WHOLE_ANSWERS,
            {
                "type": TYPE_COLUMN,
                "people": json.dumps(sorted(PEOPLE_TERMS)),
                "sequence": str(sequence),
                "value": AnswerKind.VALUE.value,
            },
        ).fetchall()
        read = (_whole_answer(row) for row in rows)
        self._answers = sorted(
            (each for each in read if each.counted.answer not in without),
            key=lambda each: (each.counted.made_at, arrival_order(each.counted.arrival)),
        )

    def blanks_over(self, answers: Iterable[CountedAnswer]) -> list[CountedAnswer]:
        """Give the blanks that may take the place of answers on one animal.

        A blank names no value of the animal's field, so it only withdraws its author's older answer
        on it (D-241). A blank of anyone else says nothing of the field.

        Args:
            answers: The answers of the animal's field.

        Returns:
            The blanks of the people who answered the field, each as a withdrawal.
        """
        authors = {given.author for given in answers}
        return [
            replace(each.counted, withdraws=True)
            for each in self._answers
            if each.track is None and each.counted.author in authors
        ]

    def reports(self, animal: FieldValueId) -> list[CountedAnswer]:
        """Give what each person's answers on the animals say of the whole sequence.

        The answers that she saved together give one report, whose value is what she saw: an animal
        when one of the tracks she answered shows one, or else the person or the vehicle. An
        answer of not visible reports the animal all the same (D-978). Her blank ends what she
        reported before it. Tracks that all show nothing agree with a blank, so she reports nothing
        then, and the save withdraws an earlier report of hers.

        Args:
            animal: The value «animal» of the type of observation.

        Returns:
            At most one report for each time she saved, under the first answer of that save to
            arrive.
        """
        saves: defaultdict[tuple[PersonId, dt.datetime], list[_WholeAnswer]] = defaultdict(list)
        for each in self._answers:
            saves[each.counted.author, each.counted.made_at].append(each)
        seen: defaultdict[PersonId, dict[TrackId, FieldValueId | _Shown]] = defaultdict(dict)
        reporting: set[PersonId] = set()
        reports: list[CountedAnswer] = []
        for (author, _), saved in saves.items():
            shown = seen[author]
            for each in saved:
                if each.track is None:
                    shown.clear()
                    reporting.discard(author)
                elif each.gives_type:
                    shown[each.track] = each.shown
                else:
                    shown.setdefault(each.track, each.shown)
            value = _seen_on(tuple(shown.values()), animal)
            if value is not None:
                reporting.add(author)
                reports.append(replace(saved[0].counted, values=frozenset({value})))
            elif author in reporting:
                reporting.discard(author)
                reports.append(replace(saved[0].counted, withdraws=True))
        return reports


def _seen_on(tracks: Sequence[FieldValueId | _Shown], animal: FieldValueId) -> FieldValueId | None:
    # An animal on one track outweighs a person on another, since a report of an animal alone
    # disputes a blank (D-978).
    if _Shown.ANIMAL in tracks:
        return animal
    people = [value for value in tracks if not isinstance(value, _Shown)]
    return min(people, key=str, default=None)


def _whole_answer(row: tuple[Any, ...]) -> _WholeAnswer:
    answer, author, arrived_at, role, made_at, track, names_blank, gives_type, people = row
    shown: FieldValueId | _Shown = _Shown.NOTHING if names_blank else _Shown.ANIMAL
    return _WholeAnswer(
        CountedAnswer(
            answer=ObservationId(uuid.UUID(str(answer))),
            author=PersonId(uuid.UUID(str(author))),
            arrival=ArrivalKey(
                dt.datetime.fromisoformat(str(arrived_at)), RecordId(uuid.UUID(str(answer)))
            ),
            role=None if role is None else Role(str(role)),
            kind=AnswerKind.VALUE,
            values=frozenset(),
            number=None,
            flagged=False,
            made_at=dt.datetime.fromisoformat(str(made_at)),
            on_hand=None,
        ),
        track=None if track is None else TrackId(uuid.UUID(str(track))),
        gives_type=bool(gives_type),
        shown=shown if people is None else FieldValueId(uuid.UUID(str(people))),
    )
