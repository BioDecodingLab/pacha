"""The values of a job's field as the import of a model reads them (UC-28).

An ML practitioner maps each category of a model to a value of the job's field, and a mapping line
keeps the value's identifier alone. The service reads the field's values and its species from
Annotation's file and hands them to these functions, which choose the order and the texts of each
value. Each function is pure, so a unit test checks it without a file.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from pacha.annotation.answering import name_order, translations_of
from pacha.annotation.domain import FieldValue
from pacha.shared_kernel.dtos import JobValue
from pacha.shared_kernel.enumerations import TaxonRank, ValueStatus
from pacha.shared_kernel.identifiers import FieldValueId


@dataclass(frozen=True, slots=True)
class Taxon:
    """The taxon that a species value names (C43).

    Attributes:
        scientific_name: The taxon's scientific name.
        rank: The rank that the name shows, species or genus.
    """

    scientific_name: str
    rank: TaxonRank


def job_values(values: Iterable[FieldValue], taxa: Mapping[FieldValueId, Taxon]) -> list[JobValue]:
    """List the values of a job's field by name, each with its status and, for a species, its taxon.

    Current and retired values both come, so that a model's category mapped to a retired value
    still shows that value's name. The planner decided the rules on 3 December 2026, and each
    stays reopenable (D-1114). The order is the one that list_fields_to_answer gives fields
    (D-1114, name_order).

    Args:
        values: The values of the field, retired ones included, in any order.
        taxa: The taxon of each value that is a species; another value has no entry (C43).

    Returns:
        One item for each value, by name without case and accents, then by the name with its
        accents, then by identifier. The item holds the name as its author wrote it with its
        translations beside it (D-806, D-807, D-808).
    """
    ordered = sorted(values, key=lambda value: name_order(value.name.original, value.id))
    return [_job_value(value, taxa.get(value.id)) for value in ordered]


def _job_value(value: FieldValue, taxon: Taxon | None) -> JobValue:
    # Only a species carries a scientific name and a rank (C43), so another value gives None for
    # both and the dialog shows its name alone.
    return JobValue(
        value=value.id,
        name=value.name.original,
        name_translations=translations_of(value.name),
        scientific_name=None if taxon is None else taxon.scientific_name,
        rank=None if taxon is None else taxon.rank,
        status=ValueStatus.RETIRED if value.retired else ValueStatus.CURRENT,
    )
