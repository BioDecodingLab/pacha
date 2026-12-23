"""The reads of Annotation's own file that UC-43's pages and warnings make (D-1057).

The pages of a field show its values with the names they held before, and a number field with the
tolerance of the rule in force. The warnings before a change count the proposals that name a value
and give the open batches that a deletion leaves. Each read writes nothing.
"""

import json
import sqlite3
import uuid
from collections.abc import Collection, Iterable
from typing import Final

from pacha.annotation.domain import FieldValue, wording_from_json
from pacha.annotation.field_records import FieldRows
from pacha.annotation.field_rules import is_given
from pacha.shared_kernel.dtos import ThreatProposal
from pacha.shared_kernel.enumerations import (
    BatchState,
    MembershipEnd,
    ThreatCategory,
    ThreatList,
)
from pacha.shared_kernel.identifiers import (
    BatchCode,
    FieldValueId,
    ModelId,
    ObservationFieldId,
    ThreatCategoryProposalId,
)

_PROPOSERS: Final = (
    "SELECT p.proposed_by, COUNT(*) FROM proposal p JOIN observation o ON o.id = p.id"
    " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence"
    " WHERE f.field = :field AND (:value IS NULL OR EXISTS (SELECT 1 FROM observation_values v"
    " WHERE v.observation = p.id AND v.field_value = :value))"
    " GROUP BY p.proposed_by"
)
_TOLERANCE: Final = (
    "SELECT s.tolerance FROM number_field_setting s JOIN consensus_rule r"
    " ON r.id = s.consensus_rule"
    " WHERE s.number_field = ? AND r.organisation_ruled IS NOT NULL"
)
# An open batch asks a field while its row stands. A retirement or a restriction drops the row,
# so a later deletion does not reach that batch (UC-43 Delete step 2, D-904).
_ASKING_BATCHES: Final = (
    "SELECT b.code, (SELECT COUNT(*) FROM batch_membership m WHERE m.batch = a.id"
    " AND (m.held = 1 OR m.freed_because = :complete))"
    " FROM annotation_batch a JOIN batch b ON b.id = a.id"
    " WHERE b.state = :open AND EXISTS (SELECT 1 FROM annotation_batch_asked_fields f"
    " WHERE f.annotation_batch = a.id AND f.observation_field = :field)"
    " ORDER BY b.code, a.id"
)
_THREAT: Final = (
    "SELECT s.id, s.scientific_name, p.threat_list, p.category FROM threat_category_proposal p"
    " JOIN species s ON s.id = p.species WHERE p.id IN (SELECT value FROM json_each(?))"
    " ORDER BY s.scientific_name, s.id, p.threat_list"
)


class FieldQueryReads:
    """Reads what UC-43's pages and warnings show beside the fields themselves."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Keep the connection to Annotation's own file.

        Args:
            connection: The connection to the module's own file.
        """
        self._connection = connection

    def proposals_naming(
        self, field: ObservationFieldId, value: FieldValueId | None
    ) -> dict[ModelId, int]:
        """Count the proposals on a field that each model made (UC-43 E2).

        Args:
            field: The observation field.
            value: Count the proposals that name this value alone; None counts all of them.

        Returns:
            The number of proposals by the model that made them.
        """
        rows = self._connection.execute(
            _PROPOSERS, {"field": str(field), "value": None if value is None else str(value)}
        )
        return {ModelId(uuid.UUID(str(model))): int(count) for model, count in rows}

    def tolerance_in_force(self, field: ObservationFieldId) -> float | None:
        """Give the tolerance of a number field in the rule in force (C107).

        Args:
            field: The number field.

        Returns:
            The tolerance, or None while the rule in force holds no setting of the field.
        """
        row = self._connection.execute(_TOLERANCE, (str(field),)).fetchone()
        return None if row is None else float(row[0])

    def earlier_names(self, values: Iterable[FieldValue]) -> dict[FieldValueId, tuple[str, ...]]:
        """Give the names that each value held before its name today (UC-43 Result, D-580).

        A value that PACHA gave has no creation record, so its founding name comes from the
        default fields that PACHA ships (D-1098).

        Args:
            values: The values of one field.

        Returns:
            The earlier names of each renamed value, oldest first and each once.
        """
        rows = FieldRows(self._connection)
        earlier: dict[FieldValueId, tuple[str, ...]] = {}
        for value in values:
            entity = uuid.UUID(str(value.id))
            founding = (rows.founding_name(value).original,) if is_given(entity) else ()
            held = dict.fromkeys(founding)
            held.update(
                dict.fromkeys(
                    wording_from_json(body["name"]).original
                    for _, body in rows.chain(entity)
                    if "name" in body
                )
            )
            held.pop(value.name.original, None)
            if held:
                earlier[value.id] = tuple(held)
        return earlier

    def asking_batches(self, field: ObservationFieldId) -> list[tuple[BatchCode, int]]:
        """Give the open batches that ask a field, each with the sequences it judges.

        Args:
            field: The observation field.

        Returns:
            Each batch's code with the number of its sequences, held or completed, by code.
        """
        rows = self._connection.execute(
            _ASKING_BATCHES,
            {
                "field": str(field),
                "open": BatchState.OPEN.value,
                "complete": MembershipEnd.COMPLETE.value,
            },
        )
        return [(BatchCode(str(code)), int(count)) for code, count in rows]

    def threat_proposals(
        self, proposals: Collection[ThreatCategoryProposalId]
    ) -> tuple[ThreatProposal, ...]:
        """Give the threat categories that proposals name, one entry for each species (D-946).

        Args:
            proposals: The proposals.

        Returns:
            Each species with the category of each list, in the order of the scientific names.
        """
        named = json.dumps(sorted(map(str, proposals)))
        species: dict[str, tuple[str, dict[ThreatList, ThreatCategory]]] = {}
        for identifier, scientific, threat_list, category in self._connection.execute(
            _THREAT, (named,)
        ):
            _, categories = species.setdefault(str(identifier), (str(scientific), {}))
            categories[ThreatList(str(threat_list))] = ThreatCategory(str(category))
        return tuple(
            ThreatProposal(
                scientific_name=scientific,
                iucn_category=categories.get(ThreatList.IUCN),
                national_category=categories.get(ThreatList.NATIONAL),
            )
            for scientific, categories in species.values()
        )
