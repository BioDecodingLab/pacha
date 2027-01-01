"""Her answers on the fields that are Final, as the offer's second criterion reads them.

PACHA judges the kind she answers best, day or night, by the share of her answers that matched
what each field took when it became Final (UC-01 main.2, D-414). This module reads both sides
from Annotation's own file, where the subscriber keeps what each Final field took, so it runs no
part of the consensus rule (D-1046).

This module also decides what enters the comparison: which of her answers on one field is read
(D-241), that individual fields stay out for now, and that a value which joined the list after
her answer is not compared (D-886). ``offers.answer_matches`` then judges whether each answer
names what its field took.
"""

import datetime as dt
import sqlite3
import uuid
from collections import defaultdict
from collections.abc import Collection
from dataclasses import dataclass
from typing import Final, NamedTuple

from pacha.annotation.consensus.new_individuals import pooled_proposals
from pacha.annotation.consensus.ranks import FinalRank
from pacha.annotation.consensus.species_list import read_species_list
from pacha.annotation.consensus.taxa import RANKS, SpeciesList, Taxon
from pacha.annotation.merges import individual_kept
from pacha.annotation.offers import FinalOutcome, FinalTaxa, GivenAnswer
from pacha.shared_kernel.enumerations import (
    AnswerKind,
    AnswerState,
    FieldState,
    FinalKind,
    TaxonRank,
)
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    FieldValueId,
    IndividualId,
    ObservationFieldId,
    PersonId,
    SequenceId,
)
from pacha.shared_kernel.views import identifier_list

# Her answers on Final fields, which stand while they are Current and no coordinator discarded
# them, as the offer's times read them (D-414). The order puts the answer that wins for a field
# last: a counted answer after one that does not count, then the newer one (D-241). The individual
# that an annotator names is a vote (D-286), so her answers on individuals count here too, though
# they stay out of the calibration.
_ANSWERS: Final = (
    "SELECT f.id, f.final_kind, f.final_number, o.id, o.sequence, o.classification_timestamp,"
    " o.number_value, a.answer_kind, of.id, o.named_individual"
    " FROM answer a JOIN observation o ON o.id = a.id"
    " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence"
    " JOIN observation_field of ON of.id = f.field"
    " WHERE a.classified_by = ? AND a.state = ? AND f.state = ?"
    " AND a.id NOT IN (SELECT answer FROM discard_discarded_answers)"
    " ORDER BY a.counted, o.classification_timestamp, a.id"
)
_HER_VALUES: Final = (
    "SELECT observation, field_value FROM observation_values"
    " WHERE observation IN (SELECT value FROM json_each(?))"
)
# A value whose own record this computer has not handled yet has no row, so the left join keeps
# it.
_FINAL_VALUES: Final = (
    "SELECT v.field_of_a_sequence, v.field_value, fv.added_at"
    " FROM field_of_a_sequence_final_values v"
    " LEFT JOIN field_value fv ON fv.id = v.field_value"
    " WHERE v.field_of_a_sequence IN (SELECT value FROM json_each(?))"
)
_FINAL_RANKS: Final = (
    "SELECT field_of_a_sequence, rank, taxon, field_value FROM field_of_a_sequence_final_ranks"
    " WHERE field_of_a_sequence IN (SELECT value FROM json_each(?))"
)


@dataclass(frozen=True)
class FinalFieldAnswer:
    """One of her answers on a Final field, with the sequence that decides day or night.

    Attributes:
        sequence: The sequence of the field.
        given: Her answer.
        outcome: What the field took.
    """

    sequence: SequenceId
    given: GivenAnswer
    outcome: FinalOutcome


class _Row(NamedTuple):
    # One row of _ANSWERS, its columns in the order of the statement.
    field: str
    final_kind: str
    final_number: float | None
    answer: str
    sequence: str
    made_at: str
    number: float | None
    answer_kind: str
    observation_field: str
    named_individual: str | None


class _FinalOutcomes:
    """What the Final fields of her answers took, read once for all of them."""

    def __init__(self, connection: sqlite3.Connection, fields: Collection[str]) -> None:
        self._connection = connection
        wanted = identifier_list(fields)
        self._values: dict[str, list[tuple[FieldValueId, str | None]]] = defaultdict(list)
        for field, value, added_at in connection.execute(_FINAL_VALUES, (wanted,)):
            self._values[str(field)].append((_value(value), added_at))
        self._ranks: dict[str, list[FinalRank]] = defaultdict(list)
        for field, rank, taxon, value in connection.execute(_FINAL_RANKS, (wanted,)):
            self._ranks[str(field)].append(
                FinalRank(
                    TaxonRank(str(rank)),
                    Taxon(str(taxon)),
                    None if value is None else _value(value),
                )
            )
        self._lists: dict[str, SpeciesList] = {}

    def of(self, row: _Row) -> FinalOutcome:
        """Give what the field of her answer took, as her answer is judged against it."""
        # A value that joined the list after she answered got no vote from her answer, so it
        # stays out of the comparison (D-886).
        made_at = dt.datetime.fromisoformat(row.made_at)
        listed = frozenset(
            value
            for value, added_at in self._values[row.field]
            if added_at is None or dt.datetime.fromisoformat(added_at) <= made_at
        )
        return FinalOutcome(
            FinalKind(row.final_kind), listed, row.final_number, taxa=self._taxa(row)
        )

    def _taxa(self, row: _Row) -> FinalTaxa | None:
        # Only a species field that is Final as a value has ranks, so every other field, such as
        # a count or a species field Final as not visible, compares what it keeps.
        ranks = self._ranks.get(row.field)
        if not ranks:
            return None
        if row.observation_field not in self._lists:
            asked = ObservationFieldId(uuid.UUID(row.observation_field))
            self._lists[row.observation_field] = read_species_list(self._connection, asked)
        settled_first = sorted(ranks, key=lambda each: RANKS.index(each.rank))
        return FinalTaxa(self._lists[row.observation_field], tuple(settled_first))


def _voted_individual(connection: sqlite3.Connection, row: _Row) -> FieldValueId:
    # Her answer is compared as the rule read it: a proposed individual votes for the first one
    # proposed for the animal (UC-48 V1), and an absorbed one for the code kept (UC-49 V1).
    named = _value(row.named_individual)
    field = FieldOfASequenceId(uuid.UUID(row.field))
    voted = pooled_proposals(connection, field).get(named, named)
    return FieldValueId(individual_kept(connection, IndividualId(voted)))


def read_answers_on_final_fields(
    connection: sqlite3.Connection, person: PersonId
) -> list[FinalFieldAnswer]:
    """Read her standing answers on the fields that are Final, one for each field.

    Two of her answers on one field both stand while the newer one waits for its arrival or does
    not count, because a newer answer that does not count replaces nothing (D-241). Her newest
    counted answer is then read, and her newest answer while none of them counts.

    Args:
        connection: The connection to Annotation's own file.
        person: The person who asks for batches.

    Returns:
        One answer for each Final field that she answered, with what the field took.
    """
    found = connection.execute(
        _ANSWERS,
        (
            str(person),
            AnswerState.CURRENT.value,
            FieldState.FINAL.value,
        ),
    )
    rows = {row.field: row for row in (_Row(*each) for each in found)}
    outcomes = _FinalOutcomes(connection, rows.keys())
    chosen: dict[str, set[FieldValueId]] = defaultdict(set)
    for answer, value in connection.execute(
        _HER_VALUES, (identifier_list(row.answer for row in rows.values()),)
    ):
        chosen[str(answer)].add(_value(value))
    for row in rows.values():
        if row.named_individual is not None:
            chosen[row.answer].add(_voted_individual(connection, row))
    return [
        FinalFieldAnswer(
            SequenceId(uuid.UUID(row.sequence)),
            GivenAnswer(AnswerKind(row.answer_kind), frozenset(chosen[row.answer]), row.number),
            outcomes.of(row),
        )
        for row in rows.values()
    ]


def _value(column: object) -> FieldValueId:
    return FieldValueId(uuid.UUID(str(column)))
