"""What the partition's filters read of the answers and proposals in Annotation's own file.

A species or an observation type is named by a Final field or by a model's proposal (UC-06
main.1). This module reads both from the file that Annotation owns (D-1057) and gives them as the
values of ``domain``, so that the rules that judge them run without a file.

The species field is the one of the species list, of which an organisation has one (I-50). The
observation type is the field whose list holds a blank, as the subscriber of the consensus rule
finds it. Its values name their kind by their Camtrap DP term (D-083).
"""

import json
import sqlite3
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final
from uuid import UUID

from pacha.annotation.domain import JudgedProposal, NamedValues, unite_by_sequence
from pacha.shared_kernel.enumerations import FieldKind, TrackKind
from pacha.shared_kernel.identifiers import (
    FieldValueId,
    InferenceRunId,
    ModelId,
    ObservationFieldId,
    SequenceId,
    TrackId,
)

# The Camtrap DP terms of the observation type that name a kind of track (D-083). The blank's term
# names none, since a blank sequence holds no track.
_KIND_OF_TERM: Final = MappingProxyType(
    {"animal": TrackKind.ANIMAL, "human": TrackKind.PERSON, "vehicle": TrackKind.VEHICLE}
)
_SPECIES_FIELDS: Final = "SELECT id FROM observation_field WHERE kind = ?"
_TYPE_FIELDS: Final = "SELECT DISTINCT field FROM field_value WHERE camtrap_term = 'blank'"
# A person may remove an animal or join it to another, and the sequence then no longer holds it,
# so the rows of its track stay out. The answers of a joined animal count on the rows of the track
# that stays (UC-37). A row of the whole sequence has no track.
_OF_A_PRESENT_ANIMAL: Final = (
    "(f.track IS NULL OR f.track NOT IN (SELECT removed FROM removal_record))"
)
_FINAL_VALUES: Final = (
    "SELECT f.sequence, f.field,"  # noqa: S608  # nosec B608  # Joins a constant only.
    " v.field_value, fv.camtrap_term FROM field_of_a_sequence f"
    " JOIN field_of_a_sequence_final_values v ON v.field_of_a_sequence = f.id"
    " JOIN field_value fv ON fv.id = v.field_value"
    " WHERE f.field IN (SELECT value FROM json_each(?))"
    " AND f.sequence IN (SELECT value FROM json_each(?))"
    f" AND {_OF_A_PRESENT_ANIMAL}"
)
# A proposal of a category that no value stands for still competes to be the best of its track, so
# the join to its value keeps it.
_PROPOSALS: Final = (
    "SELECT o.sequence, f.field,"  # noqa: S608  # nosec B608  # Joins a constant only.
    " f.track, v.field_value, fv.camtrap_term, p.classification_probability,"
    " p.proposed_by, p.inference_run"
    " FROM proposal p JOIN observation o ON o.id = p.id"
    " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence"
    " LEFT JOIN observation_values v ON v.observation = p.id"
    " LEFT JOIN field_value fv ON fv.id = v.field_value"
    " WHERE f.field IN (SELECT value FROM json_each(?))"
    " AND o.sequence IN (SELECT value FROM json_each(?))"
    f" AND {_OF_A_PRESENT_ANIMAL}"
)


@dataclass(frozen=True, slots=True)
class CurrentProposal:
    """One proposal of the current model of its field, with who made it.

    Attributes:
        model: The model, whose threshold judges a detection without a track (D-965).
        run: The inference run, which another person's recompute may be (D-835).
        proposal: What it proposes.
    """

    model: ModelId
    run: InferenceRunId
    proposal: JudgedProposal


class FilterRows:
    """Reads the Final values and the proposals that the filters of a partition judge."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Read from Annotation's own file.

        Args:
            connection: The connection to the file.
        """
        self._connection = connection

    def species_fields(self) -> frozenset[ObservationFieldId]:
        """Find the species field.

        Returns:
            The field, or nothing while the organisation has none.
        """
        rows = self._connection.execute(_SPECIES_FIELDS, (FieldKind.SPECIES.value,))
        return frozenset(ObservationFieldId(UUID(str(each))) for (each,) in rows)

    def type_fields(self) -> frozenset[ObservationFieldId]:
        """Find the field of the observation type.

        Returns:
            The field, or nothing while the organisation has none.
        """
        rows = self._connection.execute(_TYPE_FIELDS)
        return frozenset(ObservationFieldId(UUID(str(each))) for (each,) in rows)

    def final_names(
        self, fields: Collection[ObservationFieldId], sequences: Collection[SequenceId]
    ) -> dict[SequenceId, NamedValues]:
        """Read what the Final rows of some fields name in each sequence.

        Args:
            fields: The species field, the observation type's field or both.
            sequences: The sequences.

        Returns:
            What the values of the Final rows name, for the sequences that have some.
        """
        species = self.species_fields()
        rows = self._connection.execute(_FINAL_VALUES, (_listed(fields), _listed(sequences)))
        return unite_by_sequence(
            (
                SequenceId(UUID(str(sequence))),
                _named(value, term, is_species=ObservationFieldId(UUID(str(field))) in species),
            )
            for sequence, field, value, term in rows
        )

    def current_proposals(
        self,
        current: Mapping[ObservationFieldId, ModelId],
        sequences: Collection[SequenceId],
    ) -> list[CurrentProposal]:
        """Read the proposals that the current model of each field made on some sequences.

        Args:
            current: The current model of each field to read; a field without one proposes
                nothing.
            sequences: The sequences.

        Returns:
            The proposals, in no fixed order.
        """
        species = self.species_fields()
        rows = self._connection.execute(_PROPOSALS, (_listed(current), _listed(sequences)))
        found = []
        for sequence, field, track, value, term, probability, model, run in rows:
            owner = ObservationFieldId(UUID(str(field)))
            if ModelId(UUID(str(model))) != current[owner]:
                continue
            found.append(
                CurrentProposal(
                    model=current[owner],
                    run=InferenceRunId(UUID(str(run))),
                    proposal=JudgedProposal(
                        sequence=SequenceId(UUID(str(sequence))),
                        field=owner,
                        track=None if track is None else TrackId(UUID(str(track))),
                        probability=0.0 if probability is None else float(str(probability)),
                        value=None if value is None else FieldValueId(UUID(str(value))),
                        named=NamedValues()
                        if value is None
                        else _named(value, term, is_species=owner in species),
                    ),
                )
            )
        return found


def _named(value: object, term: object, *, is_species: bool) -> NamedValues:
    if is_species:
        return NamedValues(species=frozenset({str(value)}))
    kind = _KIND_OF_TERM.get(str(term))
    return NamedValues() if kind is None else NamedValues(types=frozenset({kind}))


def _listed(identifiers: Iterable[object]) -> str:
    return json.dumps(sorted(str(each) for each in identifiers))
