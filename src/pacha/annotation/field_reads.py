"""The reads of the observation fields: one field with its values, dependencies and answers.

The service and the queries of UC-43 read a field through ``FieldReads``, which turns the rows
that the handlers of ``pacha.annotation.field_records`` derived into the field's classes, each
with the version in force. A field that PACHA gave the organisation has no record of its own, so
the reading shows it as version 1 with its identifier for the record, and its first change
replaces nothing and says version 2 (D-265, D-580).

A field or value that its author deleted shows as gone to every read of this module as soon as she
saves. Its rows follow only the arrival of the deletion, since the consensus rule judges an answer
from the rows that every computer holds alike (UC-43 Delete, D-370).
"""

import datetime as dt
import json
import sqlite3
import uuid
from collections.abc import Collection
from typing import Any, Final

from pacha.annotation.domain import (
    FieldValue,
    NumberField,
    ObservationField,
    TaxonomicGroup,
    wording_from_json,
)
from pacha.annotation.field_records import REMOVED, VALUE_TYPES, FieldRows, listed_ids
from pacha.annotation.field_rules import GroupKey, SpeciesName, holds_name, names_of
from pacha.annotation.job_values import Taxon
from pacha.annotation.versions import CatalogueVersion, normal_wording
from pacha.shared_kernel.enumerations import (
    AnswerGranularity,
    FieldKind,
    FieldReaders,
    LevelOfMeasurement,
    TaxonRank,
)
from pacha.shared_kernel.identifiers import (
    FieldValueId,
    ModelId,
    ObservationFieldId,
    ObservationId,
    OrganisationId,
    RecordId,
    TaxonomicGroupId,
)
from pacha.shared_kernel.values import MultilingualText

_COLUMNS: Final = (
    "SELECT id, name, description, kind, several_values, answer_granularity,"
    " level_of_measurement, fixed, retired, readers, model_on, camtrap_column, models,"
    " organisation FROM observation_field"
)
_FIELD_COLUMNS: Final = (
    "id",
    "name",
    "description",
    "kind",
    "several_values",
    "answer_granularity",
    "level_of_measurement",
    "fixed",
    "retired",
    "readers",
    "model_on",
    "camtrap_column",
    "models",
    "organisation",
)
_BY_ID: Final = (
    "SELECT id, name, description, kind, several_values, answer_granularity,"
    " level_of_measurement, fixed, retired, readers, model_on, camtrap_column, models,"
    " organisation FROM observation_field WHERE id = ?"
)
_ALL: Final = _COLUMNS + " ORDER BY id"
_INDIVIDUAL: Final = _COLUMNS + " WHERE kind = ? ORDER BY id LIMIT 1"
_DEPENDS_ON: Final = "SELECT depends_on FROM observation_field_dependents WHERE dependents = ?"
_DEPENDENTS: Final = "SELECT dependents FROM observation_field_dependents WHERE depends_on = ?"
_ALL_DEPENDENCIES: Final = "SELECT dependents, depends_on FROM observation_field_dependents"
_CURRENT_DEPENDENTS: Final = (
    "SELECT d.dependents FROM observation_field_dependents d"
    " JOIN observation_field o ON o.id = d.dependents WHERE d.depends_on = ? AND o.retired = 0"
    " ORDER BY d.dependents"
)
# An answer uses a field when it was given to one of the field's fields of a sequence, and a value
# when it chose the value. A model's proposal is an observation too, and no answer: the proposals
# that name a field or value only warn the person who deletes it (UC-43 E2, E3).
_ANSWERS: Final = (
    "SELECT COUNT(*) FROM observation o JOIN field_of_a_sequence f"
    " ON f.id = o.field_of_a_sequence WHERE f.field = ?"
    " AND NOT EXISTS (SELECT 1 FROM proposal p WHERE p.id = o.id)"
)
# Each answer to the field, whichever of its values it chose, that the shared folder still shows
# in full (UC-43 E8, D-953). A model's proposal is an observation and no answer, so it has no row
# in ``answer``.
_UNBLANKED_ANSWERS: Final = (
    "SELECT a.id FROM answer a JOIN observation o ON o.id = a.id"
    " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence"
    " WHERE f.field = ? AND a.blanked = 0 ORDER BY a.id"
)
_ANSWERS_OF_VALUES: Final = (
    "SELECT v.field_value, COUNT(*) FROM observation_values v"
    " WHERE v.field_value IN (SELECT id FROM field_value WHERE field = ?)"
    " AND NOT EXISTS (SELECT 1 FROM proposal p WHERE p.id = v.observation)"
    " GROUP BY v.field_value"
)


class FieldReads:
    """Reads the fields that the handlers derived, each with its values and its version."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Keep the connection to Annotation's own file.

        Args:
            connection: The connection to the module's own file.
        """
        self._connection = connection
        self._rows = FieldRows(connection)

    def find(self, field: ObservationFieldId) -> ObservationField | None:
        """Read a field with its values, its dependencies, its dependents and its answers.

        Args:
            field: The field.

        Returns:
            The field in the version in force, or None when the module holds no such field or
            its deletion counts, here or on the computer that waits to send it.
        """
        row = self._connection.execute(_BY_ID, (str(field),)).fetchone()
        if row is None or self._rows.is_deleted(uuid.UUID(str(field)), waiting=True):
            return None
        return self._read(row)

    def find_holder(
        self, wording: MultilingualText, excluding: ObservationFieldId | None
    ) -> ObservationField | None:
        """Find the field that holds one of the names, in any language and whatever the capitals.

        Retired fields count, since a retired field keeps its name (UC-43 E1, I-72). A field whose
        deletion counts holds no name any more, even while the deletion waits here.

        Args:
            wording: The name and its translations.
            excluding: A field that holds its own name without clashing, such as the field that
                an expert renames; None for a new field.

        Returns:
            The first holder in the order of the identifiers, or None when every name is free.
        """
        names = names_of(wording)
        rows = self._connection.execute(_ALL).fetchall()
        for row in rows:
            if str(row[0]) == str(excluding):
                continue
            if holds_name(
                wording_from_json(json.loads(str(row[1]))), names
            ) and not self._rows.is_deleted(uuid.UUID(str(row[0])), waiting=True):
                return self._read(row)
        return None

    def all_fields(self) -> tuple[ObservationField, ...]:
        """Read every field of the organisation that no deletion took, retired ones included.

        Returns:
            The fields in the order of their identifiers (UC-43 Listing).
        """
        rows = self._connection.execute(_ALL).fetchall()
        return tuple(
            self._read(row)
            for row in rows
            if not self._rows.is_deleted(uuid.UUID(str(row[0])), waiting=True)
        )

    def dependencies(self) -> dict[ObservationFieldId, frozenset[ObservationFieldId]]:
        """Give what every field depends on now, for the walk that looks for a circle (I-14).

        Returns:
            The fields that each field depends on, by field; a field with none is absent.
        """
        grouped: dict[ObservationFieldId, set[ObservationFieldId]] = {}
        for dependent, depends_on in self._connection.execute(_ALL_DEPENDENCIES):
            grouped.setdefault(ObservationFieldId(uuid.UUID(str(dependent))), set()).add(
                ObservationFieldId(uuid.UUID(str(depends_on)))
            )
        return {field: frozenset(each) for field, each in grouped.items()}

    def current_dependents(self, field: ObservationFieldId) -> tuple[ObservationField, ...]:
        """Read the fields that depend on a field and are not retired (UC-43 E11).

        Args:
            field: The field that others depend on.

        Returns:
            The current dependents, in the order of their identifiers.
        """
        found = (
            self.find(ObservationFieldId(uuid.UUID(str(row[0]))))
            for row in self._connection.execute(_CURRENT_DEPENDENTS, (str(field),)).fetchall()
        )
        return tuple(each for each in found if each is not None)

    def species_names(self, *, excluding: Collection[FieldValueId] = ()) -> tuple[SpeciesName, ...]:
        """Give each species that the organisation holds with its common name, retired ones too.

        Args:
            excluding: Species whose scientific names a new value may take, which are the species
                that a merge joins (UC-43 V3).

        Returns:
            The species, in the order of their identifiers (UC-43 E1).
        """
        left_out = {str(each) for each in excluding}
        return tuple(
            SpeciesName(
                common=wording_from_json(json.loads(str(name))).original,
                scientific=str(scientific),
            )
            for identifier, scientific, name in self._connection.execute(
                "SELECT s.id, s.scientific_name, v.name FROM species s"
                " JOIN field_value v ON v.id = s.id ORDER BY s.id"
            ).fetchall()
            if str(identifier) not in left_out
            and not self._rows.is_deleted(uuid.UUID(str(identifier)), waiting=True)
        )

    def field_names(
        self, *, excluding: ObservationFieldId | None = None
    ) -> tuple[MultilingualText, ...]:
        """Give the name of each field of the organisation, retired ones too.

        A field whose deletion counts holds no name any more, even while the deletion waits here
        (UC-43 Delete).

        Args:
            excluding: A field that holds its own name without clashing, such as the field that
                takes a table of values; None for no field.

        Returns:
            The names, in the order of the identifiers (UC-43 E1).
        """
        return tuple(
            wording_from_json(json.loads(str(name)))
            for identifier, name in self._connection.execute(
                "SELECT id, name FROM observation_field ORDER BY id"
            ).fetchall()
            if str(identifier) != str(excluding)
            and not self._rows.is_deleted(uuid.UUID(str(identifier)), waiting=True)
        )

    def taxonomic_groups(self, organisation: OrganisationId) -> dict[GroupKey, TaxonomicGroup]:
        """Give the class, order and family groups that the organisation's species list holds.

        Args:
            organisation: The organisation whose list is read.

        Returns:
            Each group by its rank and its compared name. Two groups that one name gave on two
            computers at once keep the one that came first by identifier, so every computer picks
            the same (D-768).
        """
        listed: dict[GroupKey, TaxonomicGroup] = {}
        for identifier, name, rank in self._connection.execute(
            "SELECT id, name, rank FROM taxonomic_group WHERE organisation = ? ORDER BY id",
            (str(organisation),),
        ):
            group = TaxonomicGroup(
                id=TaxonomicGroupId(uuid.UUID(str(identifier))),
                name=str(name),
                rank=TaxonRank(str(rank)),
                organisation=organisation,
            )
            listed.setdefault((group.rank, normal_wording(group.name)), group)
        return listed

    def listed_groups(self, organisation: OrganisationId) -> dict[GroupKey, TaxonomicGroupId]:
        """Give the identifier of each group that ``taxonomic_groups`` gives.

        Args:
            organisation: The organisation whose list is read.

        Returns:
            The identifiers by rank and compared name, which a species joins its groups by.
        """
        return {key: group.id for key, group in self.taxonomic_groups(organisation).items()}

    def taxa_of(self, field: ObservationFieldId) -> dict[FieldValueId, Taxon]:
        """Give the scientific name and rank of each value of a field that is a species.

        Args:
            field: The field.

        Returns:
            The taxon of each species among the field's values, retired ones too; a value that is
            no species has no entry (C43).
        """
        return {
            FieldValueId(uuid.UUID(str(identifier))): Taxon(str(scientific), TaxonRank(str(rank)))
            for identifier, scientific, rank in self._connection.execute(
                "SELECT s.id, s.scientific_name, s.rank FROM species s"
                " JOIN field_value v ON v.id = s.id WHERE v.field = ? ORDER BY s.id",
                (str(field),),
            )
        }

    def answers_of(self, field: ObservationFieldId) -> tuple[ObservationId, ...]:
        """Give the answers to a field that no blanking has covered yet, waiting ones included.

        Args:
            field: The field.

        Returns:
            The answers, in the order of their identifiers (UC-43 E8).
        """
        return tuple(
            ObservationId(uuid.UUID(str(row[0])))
            for row in self._connection.execute(_UNBLANKED_ANSWERS, (str(field),))
        )

    def find_individual(self) -> ObservationField | None:
        """Find the organisation's individual field, which an organisation has at most once (I-50).

        Returns:
            The field, or None when the organisation has none or its deletion counts, here or on
            the computer that waits to send it.
        """
        row = self._connection.execute(_INDIVIDUAL, (FieldKind.INDIVIDUAL.value,)).fetchone()
        if row is None or self._rows.is_deleted(uuid.UUID(str(row[0])), waiting=True):
            return None
        return self._read(row)

    def _read(self, row: tuple[object, ...]) -> ObservationField:
        columns = dict(zip(_FIELD_COLUMNS, row, strict=True))
        field = uuid.UUID(str(columns["id"]))
        version, record, supersedes = self._version_in_force(field)
        description = columns["description"]
        camtrap_column = columns["camtrap_column"]
        parts: dict[str, Any] = {
            "id": ObservationFieldId(field),
            "name": wording_from_json(json.loads(str(columns["name"]))),
            "description": (
                None if description is None else wording_from_json(json.loads(str(description)))
            ),
            "kind": FieldKind(str(columns["kind"])),
            "several_values": bool(columns["several_values"]),
            "answer_granularity": AnswerGranularity(str(columns["answer_granularity"])),
            "level_of_measurement": LevelOfMeasurement(str(columns["level_of_measurement"])),
            "fixed": bool(columns["fixed"]),
            "retired": bool(columns["retired"]),
            "readers": FieldReaders(str(columns["readers"])),
            "model_on": bool(columns["model_on"]),
            "camtrap_column": None if camtrap_column is None else str(camtrap_column),
            "models": frozenset(
                ModelId(uuid.UUID(str(each))) for each in json.loads(str(columns["models"]))
            ),
            "organisation": OrganisationId(uuid.UUID(str(columns["organisation"]))),
            "depends_on": self._linked(_DEPENDS_ON, field),
            "dependents": self._linked(_DEPENDENTS, field),
            "values": self._values_of(field),
            "answers": int(self._connection.execute(_ANSWERS, (str(field),)).fetchone()[0]),
            "version": version,
            "record": record,
            "supersedes": supersedes,
        }
        unit = self._connection.execute(
            "SELECT unit FROM number_field WHERE id = ?", (str(field),)
        ).fetchone()
        # Only a number field has a row of units, so that row decides the class (I-15, D-803).
        return (
            ObservationField(**parts) if unit is None else NumberField(**parts, unit=str(unit[0]))
        )

    def _version_in_force(self, field: uuid.UUID) -> tuple[int, RecordId, RecordId | None]:
        chain = self._rows.chain(field)
        if not chain:
            # No record created a field that PACHA gave, so it stands as version 1 under its own
            # identifier, and its first change replaces nothing (D-580).
            return 1, RecordId(field), None
        version = chain[-1][0]
        return version.number, version.record, version.supersedes

    def _linked(self, statement: str, field: uuid.UUID) -> frozenset[ObservationFieldId]:
        return frozenset(
            ObservationFieldId(uuid.UUID(str(each)))
            for (each,) in self._connection.execute(statement, (str(field),))
        )

    def _values_of(self, field: uuid.UUID) -> tuple[FieldValue, ...]:
        heads = self._rows.heads(VALUE_TYPES, field, waiting_deletion=True)
        answers = {
            str(value): int(count)
            for value, count in self._connection.execute(_ANSWERS_OF_VALUES, (str(field),))
        }
        rows = self._connection.execute(
            "SELECT id, name, definition, shown_first, camtrap_term, added_at, retired, position"
            " FROM field_value WHERE field = ? ORDER BY position, id",
            (str(field),),
        ).fetchall()
        values: list[FieldValue] = []
        for row in rows:
            value = uuid.UUID(str(row[0]))
            head = heads.get(value)
            if head is not None and REMOVED in head[1]:
                # Its deletion waits here, so its row stays and no read shows it.
                continue
            values.append(_value_from(row, field, answers.get(str(value), 0), head))
        return tuple(values)


def _value_from(
    row: tuple[object, ...],
    field: uuid.UUID,
    answers: int,
    head: tuple[CatalogueVersion, dict[str, object]] | None,
) -> FieldValue:
    # The row holds the value's attributes, and the head the version in force, which is none for a
    # value that PACHA gave and no record changed (D-580).
    identifier, name, definition, shown_first, term, added_at, retired, position = row
    value = uuid.UUID(str(identifier))
    return FieldValue(
        id=FieldValueId(value),
        field=ObservationFieldId(field),
        name=wording_from_json(json.loads(str(name))),
        definition=None if definition is None else wording_from_json(json.loads(str(definition))),
        shown_first=bool(shown_first),
        camtrap_term=None if term is None else str(term),
        added_at=dt.datetime.fromisoformat(str(added_at)),
        retired=bool(retired),
        replaced_by=(
            frozenset()
            if head is None
            else frozenset(
                FieldValueId(uuid.UUID(each)) for each in listed_ids(head[1], "replaced_by")
            )
        ),
        # The head holds the mark of the version in force, and no record of another value writes
        # it (D-284).
        identified_individually=head is not None and bool(head[1].get("identified_individually")),
        position=int(str(position)),
        answers=answers,
        version=1 if head is None else head[0].number,
        record=RecordId(value) if head is None else head[0].record,
        supersedes=None if head is None else head[0].supersedes,
    )
