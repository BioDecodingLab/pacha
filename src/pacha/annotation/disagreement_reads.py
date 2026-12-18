"""The read that finds the fields of a scope where people disagree (UC-09 V3.3, D-744).

The rule that tells whether people disagree lives in ``pacha.annotation.disagreement`` and reads no
file. This module reads Annotation's own file for what the rule needs: the fields of one
observation field on the scope's sequences, the answers that the measure of agreement counts, and
what the species list says about the species that the answers name: their scientific names and
their taxonomic groups.
"""

import sqlite3
import uuid
from collections import defaultdict
from collections.abc import Collection
from typing import Final

from pacha.annotation.disagreement import (
    PersonAnswer,
    RankedGroup,
    SpeciesTaxa,
    people_disagree,
)
from pacha.shared_kernel.enumerations import AnswerKind, AnswerState, AssignmentKind, TaxonRank
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    FieldValueId,
    ObservationFieldId,
    PersonId,
    SequenceId,
    TaxonomicGroupId,
)
from pacha.shared_kernel.views import identifier_list

# A field of one observation field on the scope's sequences. A field of a track that a removal
# ended stays out, as every read of a track leaves it out, and a field that the coordinator
# already showed has nothing left to show (A91).
_CANDIDATES: Final = (
    "SELECT f.id FROM field_of_a_sequence f WHERE f.field = ?"
    " AND f.sequence IN (SELECT value FROM json_each(?))"
    " AND (f.track IS NULL OR f.track NOT IN (SELECT removed FROM removal_record))"
    " AND NOT EXISTS (SELECT 1 FROM shown_field s WHERE s.field_of_a_sequence = f.id"
    " AND s.person = ?)"
)
# The measure of agreement counts only answers of annotation batches that arrived, count and are
# current, whoever gave them: an expert or a coordinator who answers in one counts as an annotator
# (UC-09 step 2, D-531, D-241). The arrival check sets ``counted`` and ``arrived_at`` together, so
# ``counted = 1`` already leaves out an answer that still waits in the outbox.
_ANSWERS: Final = (
    "SELECT o.field_of_a_sequence, a.id, a.classified_by, a.answer_kind, o.number_value"
    " FROM observation o JOIN answer a ON a.id = o.id JOIN assignment m ON m.id = a.assignment"
    " WHERE o.field_of_a_sequence IN (SELECT value FROM json_each(?))"
    " AND a.counted = 1 AND a.state = ? AND m.kind = ?"
)
_VALUES: Final = (
    "SELECT observation, field_value FROM observation_values"
    " WHERE observation IN (SELECT value FROM json_each(?))"
)
# The group of a species names its family, order or class. The join leaves the rank empty for a
# species with no group and for one whose group row has not arrived, because the records of one
# act arrive in any order (D-1091). Both read as no group: the species then stands for itself
# above the genus until the group arrives.
_SPECIES: Final = (
    "SELECT v.id, s.scientific_name, s.taxonomic_group, g.rank FROM field_value v"
    " JOIN species s ON s.id = v.id LEFT JOIN taxonomic_group g ON g.id = s.taxonomic_group"
    " WHERE v.field = ?"
)


def species_taxa(
    connection: sqlite3.Connection, field: ObservationFieldId
) -> dict[FieldValueId, SpeciesTaxa]:
    """Read what the species list says about each value of a field: its name and its group.

    Args:
        connection: The connection to Annotation's own file.
        field: The observation field whose values are read.

    Returns:
        The scientific name and the rank-bearing group of each value that is a species or a genus;
        a value of another field has no entry.
    """
    return {
        FieldValueId(uuid.UUID(str(value))): SpeciesTaxa(
            str(name),
            None
            if rank is None
            else RankedGroup(TaxonomicGroupId(uuid.UUID(str(group))), TaxonRank(str(rank))),
        )
        for value, name, group, rank in connection.execute(_SPECIES, (str(field),))
    }


def disagreeing_fields(
    connection: sqlite3.Connection,
    sequences: Collection[SequenceId],
    field: ObservationFieldId,
    taxon_rank: TaxonRank | None,
    coordinator: PersonId,
) -> list[FieldOfASequenceId]:
    """Find the fields of one observation field on the sequences where people disagree.

    Args:
        connection: The connection to Annotation's own file.
        sequences: The sequences of the scope.
        field: The observation field whose answers are compared.
        taxon_rank: The rank at which two species answers agree; None means the species.
        coordinator: The coordinator who asks; a field that she already showed stays out.

    Returns:
        The fields, in the order of their identifiers.
    """
    candidates = [
        FieldOfASequenceId(uuid.UUID(str(row[0])))
        for row in connection.execute(
            _CANDIDATES, (str(field), identifier_list(sequences), str(coordinator))
        )
    ]
    if not candidates:
        return []
    given = _given_answers(connection, candidates)
    species = species_taxa(connection, field)
    return sorted(
        (each for each in candidates if people_disagree(given.get(each, ()), taxon_rank, species)),
        key=str,
    )


def _given_answers(
    connection: sqlite3.Connection, fields: Collection[FieldOfASequenceId]
) -> dict[FieldOfASequenceId, list[PersonAnswer]]:
    rows = connection.execute(
        _ANSWERS, (identifier_list(fields), AnswerState.CURRENT.value, AssignmentKind.ANNOTATION)
    ).fetchall()
    chosen: dict[str, set[FieldValueId]] = defaultdict(set)
    for answer, value in connection.execute(
        _VALUES, (identifier_list(str(row[1]) for row in rows),)
    ):
        chosen[str(answer)].add(FieldValueId(uuid.UUID(str(value))))
    given: dict[FieldOfASequenceId, list[PersonAnswer]] = defaultdict(list)
    for field, answer, author, kind, number in rows:
        given[FieldOfASequenceId(uuid.UUID(str(field)))].append(
            PersonAnswer(
                author=PersonId(uuid.UUID(str(author))),
                kind=AnswerKind(str(kind)),
                values=frozenset(chosen.get(str(answer), ())),
                number=None if number is None else float(number),
            )
        )
    return given
