"""The sensitive mark and the threat categories that a new species takes (UC-43 V3.2, D-946).

A merge or a split makes a species that no version of the consensus rule lists yet. The species
takes the categories and the mark of the most threatened species that it replaces, so that no
station loses its protection when a name changes (D-949). An expert signs the act, and only a
coordinator may change a threat category or a mark (UC-37), so each computer works the setting out
from the catalogue and from the rule in force. The record of the setting that her computer sends
decides nothing, whether it is false or missing (CE-7, D-1114).

A later act can replace a species that an earlier act made. Its file can arrive first, when no
notary answered for the earlier one (UC-10 E11). The settings therefore follow the lineage of each
species, which is the species with every value that led to it through such acts. A species shows no
setting while the first record of a value of its lineage is missing on this computer, unless the
values that it replaces give it the mark already. Records that arrive under one version of the rule
give the same settings in any order.
"""

import datetime as dt
import itertools
import json
import sqlite3
import uuid
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from typing import Final

from pacha.annotation.domain import FieldValue, Species
from pacha.annotation.field_rules import most_threatened
from pacha.annotation.rule_records import species_threats_of
from pacha.shared_kernel.dtos import SpeciesThreat
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import FieldValueId, RecordId, SpeciesId
from pacha.shared_kernel.values import ArrivalKey

# Each replacement that the maker of a species wrote: the species, the value that it replaces and
# the arrival of the version that says so. One person signs every record of a merge or a split,
# so another person's version adds no species to those that the act replaced. The maker is the
# author of the creation, the record that carries the species' own identifier, as
# has_species_form in pacha.annotation.field_records asks. A version that lost to a rival still
# counts here, because the species that it made stays (UC-43 E10).
_REPLACED_BY_ITS_MAKER: Final = (
    "SELECT named.value, old.entity, old.arrived_stamp, old.id"
    " FROM field_version AS old, json_each(old.body, '$.replaced_by') AS named"
    " JOIN field_version AS made ON made.id = named.value"
    " WHERE json_extract(old.body, '$.field') = :field AND old.record_type IN (:value, :species)"
    " AND json_extract(made.body, '$.field') = :field AND made.author = old.author"
    " ORDER BY old.arrived_stamp IS NULL, old.arrived_stamp, old.id"
)
# A value's first record carries the value's own identifier, and it is missing until it reaches this
# computer. PACHA gives the species field no value of its own, so every species has such a record.
_FIRST_RECORDS: Final = (
    "SELECT id, arrived_stamp FROM field_version WHERE id IN (SELECT value FROM json_each(?))"
)
_RULE_AT: Final = (
    "SELECT r.id FROM consensus_rule AS r JOIN observation_field AS f"
    " ON f.organisation = r.organisation WHERE f.id = :field"
    " AND (:stamp IS NULL OR (r.arrived_at, r.arrived_record) < (:stamp, :record))"
    " ORDER BY r.arrived_at DESC, r.arrived_record DESC LIMIT 1"
)
# A setting that this module works out takes its species' identifier, which no version of the rule
# gives a setting, so a rebuild of the rows takes away these settings alone.
_FORGET_OF_FIELD: Final = (
    "DELETE FROM species_consensus_setting WHERE id = species"
    " AND species IN (SELECT id FROM field_value WHERE field = ?)"
)
_FORGET_OF_SPECIES: Final = (
    "DELETE FROM species_consensus_setting WHERE id = species AND species = ?"
)
_INSERT: Final = (
    "INSERT INTO species_consensus_setting"
    " (id, iucn_category, national_category, sensitive, consensus_rule, species)"
    " SELECT s.id, ?, ?, ?, ?, s.id FROM species AS s WHERE s.id = ?"
)


type _Replacements = Mapping[FieldValueId, Mapping[FieldValueId, ArrivalKey | None]]
"""For each new species, the values that it replaces and the arrival of the version that says so,
which is None while that version waits."""


@dataclass(frozen=True, slots=True)
class _Act:
    """The merge or the split that made a species, as the records of the field show it.

    Attributes:
        species: The species that the act made.
        replaced: The values that the species replaces.
        arrival: Where the act was whole, which is the arrival of the last record of the species'
            lineage, or None while one of those records waits.
        knows_lineage: Whether this computer holds the first record of each value of the lineage.
            Until it does, an act that it has not seen can still pass a mark on to the species.
    """

    species: SpeciesId
    replaced: frozenset[FieldValueId]
    arrival: ArrivalKey | None
    knows_lineage: bool


def show_new_species_settings(connection: sqlite3.Connection, observation_field: uuid.UUID) -> None:
    """Work out again the setting of each species of a field that a merge or a split made.

    The rule in force when the act was whole gives the categories and the mark, so a replay gives
    the same setting whatever version rules now (D-1091). A species that this version lists itself
    keeps the coordinator's setting. A later version decides for every species that it lists, so a
    species whose lineage is not known yet shows no setting without the mark.

    Args:
        connection: The module's own file, inside the subscriber's transaction. The rows of the
            field's species must show already, since a species without a row takes no setting.
        observation_field: The field whose species they are.
    """
    connection.execute(_FORGET_OF_FIELD, (str(observation_field),))
    # The settings that each version of the rule gives, with those worked out so far. A species that
    # lost its name at its arrival has no row, and the species that replaced it still takes the
    # mark through this map.
    settings: dict[str, list[SpeciesThreat]] = {}
    for act in _acts_of(connection, observation_field):
        rule = _rule_at(connection, observation_field, act.arrival)
        if rule is None:
            continue
        if rule not in settings:
            settings[rule] = list(species_threats_of(connection, rule))
        given = settings[rule]
        if any(each.species == act.species for each in given):
            continue
        passed_on = most_threatened(given, act.replaced)
        # The coordinator's page starts from the settings shown here, and her next version signs
        # them all. A setting without the mark, shown before the split that passes the mark on
        # arrives, would therefore take the mark away although she changed nothing about the species
        # (UC-43 V3.2, D-946). A mark that is known shows at once, since a changed copy of PACHA can
        # name a replaced value that never arrives (D-1114).
        if not act.knows_lineage and (passed_on is None or not passed_on.sensitive):
            continue
        taken = (
            SpeciesThreat(species=act.species, iucn=None, national=None, sensitive=False)
            if passed_on is None
            else passed_on.model_copy(update={"species": act.species})
        )
        given.append(taken)
        connection.execute(
            _INSERT,
            (
                None if taken.iucn is None else taken.iucn.value,
                None if taken.national is None else taken.national.value,
                int(taken.sensitive),
                rule,
                str(act.species),
            ),
        )


def forget_new_species_setting(connection: sqlite3.Connection, species: uuid.UUID) -> None:
    """Take away the setting that a species took from those that it replaced.

    Args:
        connection: The module's own file, inside the subscriber's transaction.
        species: The species, whose own row goes too.
    """
    connection.execute(_FORGET_OF_SPECIES, (str(species),))


def _rule_at(
    connection: sqlite3.Connection, observation_field: uuid.UUID, arrival: ArrivalKey | None
) -> str | None:
    # The version in force now rules an act that waits, since its arrival comes after every version
    # that this computer holds.
    found = connection.execute(
        _RULE_AT,
        {
            "field": str(observation_field),
            "stamp": None if arrival is None else to_column(arrival.stamp),
            "record": None if arrival is None else str(arrival.record),
        },
    ).fetchone()
    return None if found is None else str(found[0])


def _acts_of(connection: sqlite3.Connection, observation_field: uuid.UUID) -> list[_Act]:
    # An act comes after every act that made a species of its lineage, so it finds the settings that
    # those species took. A lineage is longer than each lineage inside it, so its length gives the
    # order. The arrivals cannot give it, because two acts are whole at once when the last record
    # of the first also completes the second.
    replacements = _replacements_of(connection, observation_field)
    lineages = {species: _lineage_of(species, replacements) for species in replacements}
    first_records = _first_records_of(connection, frozenset().union(*lineages.values()))
    acts = []
    for species, lineage in sorted(lineages.items(), key=lambda each: len(each[1])):
        # Only a changed copy of PACHA writes acts that replace each other's species in a loop. The
        # species of a loop take one setting, from what the loop as a whole replaces. Otherwise one
        # of them would find no setting yet and would show without the mark (CE-7, D-1114).
        loop = {each for each in lineage if species in lineages.get(each, ())}
        arrivals = [
            *(first_records[each] for each in lineage if each in first_records),
            *itertools.chain.from_iterable(
                replacements[each].values() for each in lineage if each in replacements
            ),
        ]
        arrived = [each for each in arrivals if each is not None]
        acts.append(
            _Act(
                species=SpeciesId(species),
                replaced=frozenset(old for each in loop for old in replacements[each]),
                arrival=max(arrived) if len(arrived) == len(arrivals) else None,
                knows_lineage=lineage <= first_records.keys(),
            )
        )
    return acts


def _replacements_of(connection: sqlite3.Connection, observation_field: uuid.UUID) -> _Replacements:
    # Only the first version that names a replacement belongs to the act, since every later version
    # of the retired value repeats the name. The rows come in the order of their arrivals.
    replacements: dict[FieldValueId, dict[FieldValueId, ArrivalKey | None]] = {}
    for made, old, stamp, record in connection.execute(
        _REPLACED_BY_ITS_MAKER,
        {
            "field": str(observation_field),
            "value": FieldValue.record_type,
            "species": Species.record_type,
        },
    ).fetchall():
        replacements.setdefault(_value(made), {}).setdefault(_value(old), _arrival(stamp, record))
    return replacements


def _lineage_of(species: FieldValueId, replacements: _Replacements) -> frozenset[FieldValueId]:
    # The species itself belongs to its lineage, so a loop ends once it comes back to it.
    lineage: set[FieldValueId] = set()
    left = [species]
    while left:
        each = left.pop()
        if each not in lineage:
            lineage.add(each)
            left.extend(replacements.get(each, ()))
    return frozenset(lineage)


def _first_records_of(
    connection: sqlite3.Connection, values: Collection[FieldValueId]
) -> dict[FieldValueId, ArrivalKey | None]:
    rows = connection.execute(_FIRST_RECORDS, (json.dumps([str(each) for each in values]),))
    return {_value(value): _arrival(stamp, value) for value, stamp in rows.fetchall()}


def _value(written: object) -> FieldValueId:
    return FieldValueId(uuid.UUID(str(written)))


def _arrival(stamp: object, record: object) -> ArrivalKey | None:
    if stamp is None:
        return None
    return ArrivalKey(dt.datetime.fromisoformat(str(stamp)), RecordId(uuid.UUID(str(record))))
