"""The read of the species list that the vote on a species field needs (D-293, A196).

The rows give each value its scientific name, its rank and its family, order and class.
``pacha.annotation.consensus.taxa`` turns them into the taxa that a value names at each rank. Each
version of the rule groups the species in its own way, so the groups and their accepted ranks are
read for one version at a time (A67, D-294, D-1095).
"""

import json
import sqlite3
import uuid
from collections import defaultdict
from collections.abc import Set as AbstractSet
from typing import Final

from pacha.annotation.consensus.taxa import (
    AcceptedRanks,
    Lineage,
    Placement,
    SpeciesList,
    Taxon,
    taxon_named,
)
from pacha.shared_kernel.enumerations import TaxonRank
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    FieldValueId,
    ObservationFieldId,
    SpeciesGroupId,
)
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.values import ArrivalKey

_SPECIES: Final = (
    "SELECT s.id, s.scientific_name, s.rank FROM species s"
    " JOIN field_value v ON v.id = s.id WHERE v.field = ?"
)
# The records of one act arrive in any order (D-1091), so a species may come before its family. The
# family's identifier then stands for the name until the family arrives.
_TAXONOMIC_GROUPS: Final = (
    "SELECT t.species, t.rank, COALESCE(g.name, t.taxonomic_group) FROM species_taxonomic_group t"
    " JOIN field_value v ON v.id = t.species"
    " LEFT JOIN taxonomic_group g ON g.id = t.taxonomic_group WHERE v.field = ?"
)
_ANSWERED_WITH: Final = (
    "SELECT DISTINCT o.field_of_a_sequence FROM observation_values v"
    " JOIN observation o ON o.id = v.observation"
    " WHERE v.field_value IN (SELECT value FROM json_each(?))"
    " ORDER BY o.field_of_a_sequence"
)
_IN_GROUP: Final = "SELECT species FROM species_taxonomic_group WHERE taxonomic_group = ?"
_FINAL_AT: Final = (
    "SELECT DISTINCT field_of_a_sequence FROM field_of_a_sequence_final_ranks"
    " WHERE field_value = ? ORDER BY field_of_a_sequence"
)
_LISTED_RANK: Final = (
    "SELECT s.rank FROM species s JOIN field_value v ON v.id = s.id WHERE s.id = ?"
)
_ACCEPTED_RANKS: Final = (
    "SELECT species_group, accepted_rank FROM group_consensus_setting WHERE consensus_rule = ?"
)
_PLACEMENT: Final = "SELECT species, species_group FROM species_in_group WHERE consensus_rule = ?"


def read_species_list(connection: sqlite3.Connection, field: ObservationFieldId) -> SpeciesList:
    """Read the species list behind one species field.

    Args:
        connection: The connection to Annotation's own file.
        field: The species field, whose values are the list.

    Returns:
        The lineage of each value that has a row in the species list, in no species group.
    """
    groups: dict[str, dict[TaxonRank, Taxon]] = defaultdict(dict)
    for species, written, name in connection.execute(_TAXONOMIC_GROUPS, (str(field),)):
        rank = TaxonRank(str(written))
        groups[str(species)][rank] = taxon_named(rank, str(name))
    lineages: dict[FieldValueId, Lineage] = {}
    for row, name, own_rank in connection.execute(_SPECIES, (str(field),)):
        value = FieldValueId(uuid.UUID(str(row)))
        lineages[value] = Lineage.of(
            value, str(name), TaxonRank(str(own_rank)), groups=groups.get(str(row), {})
        )
    return SpeciesList(lineages)


def read_accepted_ranks(connection: sqlite3.Connection, version: str) -> AcceptedRanks:
    """Read the accepted rank that one version of the rule gives each species group (A207).

    Args:
        connection: The connection to Annotation's own file.
        version: The identifier of the version.

    Returns:
        The rank of each group; a group that the version leaves out has none.
    """
    return {
        SpeciesGroupId(uuid.UUID(str(group))): TaxonRank(str(rank))
        for group, rank in connection.execute(_ACCEPTED_RANKS, (version,))
    }


def read_placement(connection: sqlite3.Connection, version: str) -> Placement:
    """Read the species group in which one version of the rule places each species (A67).

    Args:
        connection: The connection to Annotation's own file.
        version: The identifier of the version.

    Returns:
        The group of each species that the version places. A species shares its identifier with
        its value, so the vote finds the group of an answer's value.
    """
    return {
        FieldValueId(uuid.UUID(str(species))): SpeciesGroupId(uuid.UUID(str(group)))
        for species, group in connection.execute(_PLACEMENT, (version,))
    }


def fields_answered_with_taxon(
    connection: sqlite3.Connection, record: Record, arrival: ArrivalKey | None
) -> list[FieldOfASequenceId]:
    """Give the fields whose vote a value of the species list changes when its record is handled.

    A field Final at the genus Leopardus takes the list's value of that genus. The genus may join
    the list after the field became Final, and its author's computer holds the value while its
    record still waits. Every computer therefore judges those fields again whenever it handles
    the record, and all of them keep the same value once it arrives (QA-4).

    Args:
        connection: The connection to Annotation's own file.
        record: The record of a species' first version.
        arrival: The record's arrival key, or None while the record waits.

    Returns:
        The fields with an answer that names the value or a finer value of its taxon. Then come the
        fields that its author's computer already made Final at the value, since the value may have
        lost its name to a rival that arrived first (UC-43 E1.1).
    """
    del arrival  # Her own genus names the fields for its author at once (D-577).
    value = FieldValueId(uuid.UUID(str(record.body["value"])))
    field = ObservationFieldId(uuid.UUID(str(record.body["field"])))
    rank = connection.execute(_LISTED_RANK, (str(value),)).fetchone()
    # A value that lost its name to a rival at this arrival is in the list no more. A species
    # holds no finer value, so an import of 2,500 species reads the whole list for none of them.
    if rank is None or TaxonRank(str(rank[0])) is TaxonRank.SPECIES:
        named = {value}
    else:
        named = _values_of_taxon(read_species_list(connection, field), value)
    return [*_answered_with(connection, named), *_final_at(connection, str(value))]


def _values_of_taxon(listed: SpeciesList, value: FieldValueId) -> set[FieldValueId]:
    own = listed.lineages[value]
    return {
        each
        for each, other in listed.lineages.items()
        if other.taxa.get(own.rank) == own.taxa[own.rank]
    }


def fields_answered_in_group(
    connection: sqlite3.Connection, record: Record, arrival: ArrivalKey | None
) -> list[FieldOfASequenceId]:
    """Give the fields whose vote a family, an order or a class changes when its record is handled.

    The vote names a family by its name, and the identifier stands for the name while the family
    is missing. The records of one act arrive in any order (D-1091), so an answer with one of the
    family's species may come first. The record with the name judges its field again.

    Args:
        connection: The connection to Annotation's own file.
        record: The record of a family, an order or a class.
        arrival: The record's arrival key, or None while the record waits.

    Returns:
        The fields with an answer that names a species of the group, in the order of
        their identifiers.
    """
    del arrival  # A waiting group shows for its author at once (D-577).
    species = connection.execute(_IN_GROUP, (str(record.body["group"]),))
    return _answered_with(connection, {FieldValueId(uuid.UUID(str(each))) for (each,) in species})


def fields_final_at_removed_value(
    connection: sqlite3.Connection, record: Record, arrival: ArrivalKey | None
) -> list[FieldOfASequenceId]:
    """Give the fields that are Final at a value of the list when the value's deletion is handled.

    A coordinator may delete a genus that no answer names (UC-43 Delete), although two species of
    the genus made a field Final at it. The rank stays Final, and the field no longer names the
    deleted value.

    Args:
        connection: The connection to Annotation's own file.
        record: The record of a version of a value, which may be its deletion.
        arrival: The record's arrival key, or None while the record waits.

    Returns:
        The fields that keep the deleted value at one of their Final ranks, in the order of their
        identifiers; none for a version that deletes nothing.
    """
    del arrival  # A deletion that waits takes no row away, so it changes no vote (UC-43 E3).
    if "removed" not in record.body:
        return []
    return _final_at(connection, str(record.body["removed"]))


def _answered_with(
    connection: sqlite3.Connection, values: AbstractSet[FieldValueId]
) -> list[FieldOfASequenceId]:
    rows = connection.execute(_ANSWERED_WITH, (json.dumps(sorted(map(str, values))),))
    return [FieldOfASequenceId(uuid.UUID(str(field))) for (field,) in rows]


def _final_at(connection: sqlite3.Connection, value: str) -> list[FieldOfASequenceId]:
    rows = connection.execute(_FINAL_AT, (value,))
    return [FieldOfASequenceId(uuid.UUID(str(field))) for (field,) in rows]
