"""Turn the values that the fields of a sequence gave into Camtrap DP's observations.

An observation of Camtrap DP is derived on every export and never kept: the export reads what
Annotation kept and writes it again, so a later answer changes the next export and no earlier one
(D-587, ADR-0014). The rule of this module counts no answer. It places values that a level of
evidence already picked, because the consensus rule exists once (D-1046).

The module decides the following points that the design leaves open. The planner may reopen each
(D-1114):

- A sequence gives observations only when one of its fields gave values, so a sequence that
  nothing reached stays out and the preview counts it as left out (UC-11 E1). The one exception
  is a sequence that a level names as unclassified, which gives one observation of that type
  (UC-11 main.1).
- A field of the whole sequence applies to each of its tracks, and a field of one track applies to
  that track alone. A sequence with no track gives one observation.
- The type is the term of the observation-type field, or «unknown» when that field became Final as
  not visible or unknown. Without a type, a species field that became Final as not visible or
  unknown gives «unknown», since the experts agreed that nobody can name the animal (D-249); a
  species gives «animal»; and an observation that no field classified gives «unclassified».
- A count that is not a whole number rounds to the nearest whole animal, and half goes to the even
  neighbour, since Camtrap DP counts animals.
- An observation names a machine as its classification method only when every field that gave it
  values came from a model, as at the level «models only» (D-204).
"""

import uuid
from collections import defaultdict
from collections.abc import Callable, Iterable, Sequence
from collections.abc import Set as AbstractSet
from typing import Final

from pacha.publication.rows import (
    CamtrapObservationId,
    FieldValues,
    ObservationColumn,
    ObservationRow,
    ObservationTag,
    ObservationType,
    SequenceRow,
    TrackRow,
    ValueFacts,
)
from pacha.shared_kernel.enumerations import ClassificationMethod, FinalKind
from pacha.shared_kernel.identifiers import SequenceId

_TYPE_TERMS: Final = frozenset(item.value for item in ObservationType)

_NAMESPACE: Final = uuid.uuid5(uuid.NAMESPACE_OID, "pacha.publication.observation")
"""Fixes the identifiers of the observations, so that an export of the same facts repeats them."""


def observations_of(
    sequences: Iterable[SequenceRow],
    tracks: Iterable[TrackRow],
    fields: Iterable[FieldValues],
    *,
    unclassified: AbstractSet[SequenceId] = frozenset(),
) -> list[ObservationRow]:
    """Make the observations of the sequences from the values that their fields gave.

    Args:
        sequences: The sequences that the package holds, each with its deployment and its moments.
        tracks: The tracks of those sequences.
        fields: The values that each field of those sequences gave at the export's level.
        unclassified: The sequences that the level covers and that no field classified, such as
            a sequence of a category that no model automated. Each gives one observation of type
            «unclassified», unless a field reached it.

    Returns:
        The observations in the order of the sequences, then of the tracks, then of the behaviour
        values. A sequence that no field reached gives none, unless it is in ``unclassified``.
    """
    fields_of = _grouped(fields, lambda item: item.sequence)
    tracks_of = _grouped(tracks, lambda item: item.sequence)
    rows: list[ObservationRow] = []
    for sequence in sequences:
        animals = _animals(tracks_of.get(sequence.id, []), fields_of.get(sequence.id, []))
        if not animals and sequence.id in unclassified:
            animals = [(None, [])]
        for track, own in animals:
            rows.extend(_observations_of(sequence, track, own))
    return rows


def _grouped[T, K](items: Iterable[T], key: Callable[[T], K]) -> dict[K, list[T]]:
    groups: dict[K, list[T]] = defaultdict(list)
    for item in items:
        groups[key(item)].append(item)
    return groups


def _animals(
    tracks: Sequence[TrackRow], given: Sequence[FieldValues]
) -> list[tuple[TrackRow | None, list[FieldValues]]]:
    """Pair each animal that a field reached with the fields that give its observation."""
    whole = [item for item in given if item.track is None]
    if not tracks:
        return [(None, whole)] if whole else []
    animals: list[tuple[TrackRow | None, list[FieldValues]]] = []
    for track in sorted(tracks, key=lambda item: item.number):
        own = [*whole, *(item for item in given if item.track == track.id)]
        if own:
            animals.append((track, own))
    return animals


def _observations_of(
    sequence: SequenceRow, track: TrackRow | None, own: Sequence[FieldValues]
) -> list[ObservationRow]:
    """Make the observations of one animal: one for each behaviour value, or one without."""
    by_column = {item.field.column: item for item in own if item.field.column is not None}
    species_field = by_column.get(ObservationColumn.SCIENTIFIC_NAME)
    species = _scientific_name(species_field)
    tags = tuple(
        sorted((tag for item in own for tag in _tags(item)), key=lambda tag: (tag.name, tag.value))
    )
    # A sequence that goes out unclassified has no field, so «every field came from a model» holds
    # for it, and its observation names a machine. Only the level «models only» names such a
    # sequence (UC-11 main.1).
    method = (
        ClassificationMethod.MACHINE
        if all(item.method is ClassificationMethod.MACHINE for item in own)
        else ClassificationMethod.HUMAN
    )
    rows: list[ObservationRow] = []
    for behaviour in _behaviours(by_column.get(ObservationColumn.BEHAVIOR)):
        # Each behaviour value is its own observation, so the value joins the identifier (D-808).
        name = (
            f"{sequence.id}/{'' if track is None else track.id}/{behaviour.id if behaviour else ''}"
        )
        rows.append(
            ObservationRow(
                observation_id=CamtrapObservationId(uuid.uuid5(_NAMESPACE, name)),
                deployment=sequence.deployment,
                sequence=sequence.id,
                event_start=sequence.start,
                event_end=sequence.end,
                observation_type=_type_of(
                    by_column.get(ObservationColumn.OBSERVATION_TYPE), species_field, species
                ),
                scientific_name=species,
                count=_count(by_column.get(ObservationColumn.COUNT)),
                life_stage=_term(by_column.get(ObservationColumn.LIFE_STAGE)),
                sex=_term(by_column.get(ObservationColumn.SEX)),
                behavior=None if behaviour is None else behaviour.name,
                individual=None if track is None else track.individual,
                classification_method=method,
                tags=tags,
            )
        )
    return rows


def _values(item: FieldValues | None) -> tuple[ValueFacts, ...]:
    """Give the values of a field that answered with values, in the order of their names.

    A field answered as not visible or unknown gives none. The order makes the choice among
    several values repeat on every export, whatever order the file returned them in.
    """
    if item is None or item.kind is not FinalKind.VALUE:
        return ()
    return tuple(sorted(item.values, key=lambda value: (value.name, str(value.id))))


def _scientific_name(item: FieldValues | None) -> str | None:
    """Give the scientific name of the first value by name that has one.

    The name sits at the rank at which the field became Final. A value with no scientific name
    gives way to the next, so it hides no name that another value of the field holds.
    """
    return next((value.scientific_name for value in _values(item) if value.scientific_name), None)


def _term(item: FieldValues | None) -> str | None:
    """Give Camtrap DP's term of the first value by name that has one, or None (D-353).

    A value with no term gives way to the next, so a value that the standard lacks hides no term
    that another value of the field holds.
    """
    return next((value.term for value in _values(item) if value.term), None)


def _count(item: FieldValues | None) -> int | None:
    if item is None or item.kind is not FinalKind.VALUE or item.number is None:
        return None
    return round(item.number)


def _type_of(
    type_field: FieldValues | None, species_field: FieldValues | None, species: str | None
) -> ObservationType:
    """Pick the observation's type from the type field, then from the species field.

    A type field that gave a term of the standard decides. Where it gives none, a species field
    that became Final as not visible or unknown gives «unknown» (D-249, D-748), and a species
    gives «animal». An observation that neither field classified stays «unclassified».
    """
    if type_field is not None and type_field.kind is not FinalKind.VALUE:
        return ObservationType.UNKNOWN
    term = _term(type_field)
    if term in _TYPE_TERMS:
        return ObservationType(term)
    if species_field is not None and species_field.kind is not FinalKind.VALUE:
        return ObservationType.UNKNOWN
    return ObservationType.ANIMAL if species is not None else ObservationType.UNCLASSIFIED


def _behaviours(item: FieldValues | None) -> list[ValueFacts | None]:
    """Give each behaviour value in the order of its name, or one empty entry when none."""
    behaviours: list[ValueFacts | None] = list(_values(item))
    return behaviours or [None]


def _tags(item: FieldValues) -> list[ObservationTag]:
    """Give the tags of a field that Camtrap DP has no column for, one for each value."""
    if item.field.standard or item.kind is not FinalKind.VALUE:
        return []
    name, source = item.field.name, item.field.id
    texts = [value.name for value in item.values]
    if item.number is not None:
        # Fifteen digits keep a whole number such as 1234567 free of an exponent, and 0.1 as 0.1.
        texts.append(f"{item.number:.15g}")
    return [ObservationTag(name, text, source) for text in texts]
