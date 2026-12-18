"""The refusals of a merge or a split of values (UC-43 V3).

An expert or a coordinator replaces values by new ones: a merge joins several values into one, and
a split divides one into several, as taxonomy does for a species. The service reads the field with
its values, asks this module whether the act may go on, and writes the values that the domain
classes make. The refusals follow the order of the sequence diagrams: first what the screen
assures, then the names that another value, field or species holds (E1). Each refusal leaves
nothing written.
"""

from collections.abc import Collection, Sequence
from typing import Final

from pacha.annotation.domain import ObservationField
from pacha.annotation.errors import NameAlreadyHeld
from pacha.annotation.field_reads import FieldReads
from pacha.annotation.field_rules import Refusal
from pacha.annotation.value_tables import TableRow, refuse_unfit_field, sort_rows
from pacha.shared_kernel.dtos import ValueDraft
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.identifiers import FieldValueId

_REPLACED: Final = "replaced_values"
_NEW: Final = "new_values"


def refuse_replacing(
    field: ObservationField,
    replaced: Collection[FieldValueId],
    drafts: Sequence[ValueDraft],
    *,
    exempt: Collection[FieldValueId],
    reads: FieldReads,
) -> None:
    """Refuse a merge or a split that the screen never offers, or that takes a name in use.

    Args:
        field: The field in the version in force, with its values, retired ones included.
        replaced: The values that the act retires.
        drafts: The new values.
        exempt: The values whose names the new values may take, which are the values a merge joins:
            a merge may keep one of the names it joins, and a split keeps the old value's name
            for the old value (UC-43 V3, I-72).
        reads: The reads of the module's fields.

    Raises:
        InvalidInputError: The field is fixed or takes no values (P4), the act names no value to
            retire or no new value, a value to retire does not belong to the field (P3), or a new
            value gives no name, or, for the species field, no scientific name.
        NameAlreadyHeld: Another field, another value that the act does not join, or another
            species holds a name of a new value, or two new values hold one (UC-43 E1, I-72).
    """
    refuse_unfit_field(kind=field.kind, fixed=field.fixed)
    if not replaced:
        message = "a merge or a split retires at least one value"
        raise InvalidInputError(_REPLACED, message)
    if not drafts:
        message = "a merge or a split adds at least one value"
        raise InvalidInputError(_NEW, message)
    if not set(replaced) <= {each.id for each in field.values}:
        message = "a value that she replaces does not belong to the field (UC-43 V3.1)"
        raise InvalidInputError(_REPLACED, message)
    rows = sort_rows(
        [TableRow(draft, draft.name) for draft in drafts],
        kind=field.kind,
        value_names=[each.name for each in field.values if each.id not in exempt],
        field_names=reads.field_names(excluding=field.id),
        species=reads.species_names(excluding=exempt),
    )
    for refused in rows.incomplete:
        message = f"a new value lacks its name: {refused.why.value}"
        raise InvalidInputError(_NEW, message)
    if rows.in_use:
        message = "; ".join(_describe(each.name, each.why, each.holder) for each in rows.in_use)
        raise NameAlreadyHeld(message)


def _describe(name: str, why: Refusal, holder: str | None) -> str:
    # The message names the new value and who holds its name, as the screen shows it (UC-43 E1).
    held = "" if holder is None else f" («{holder}»)"
    return f"«{name}»: {why.value}{held}"
