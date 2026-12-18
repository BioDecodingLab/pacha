"""The refusals of a restriction of an observation field, of a change of its readers and of a lift.

A coordinator marks a field restricted, chooses who may read and answer it, and lifts the mark
(UC-43 V5 and V7). The service reads the field with its answers, asks this module whether the act
may go on, and writes the versions that the domain classes make. The refusals follow the order of
the sequence diagrams: first what the screen assures, then the warning about the answers that
already exist (E8), then the dependent fields that stay open (E12). Each refusal leaves nothing
written.
"""

from typing import Final

from pacha.annotation.domain import ObservationField
from pacha.annotation.errors import DependentFieldsNotRestricted, RestrictionWarningNotConfirmed
from pacha.annotation.field_reads import FieldReads
from pacha.annotation.field_rules import name_dependents
from pacha.shared_kernel.enumerations import FieldReaders
from pacha.shared_kernel.errors import InvalidInputError

AGREEING_ANSWERS: Final = range(1, 11)
"""The numbers of agreeing answers that a restricted field may ask: from 1 to 10 (I-70)."""

_FIELD: Final = "field"
_READERS: Final = "readers"
_AGREEING: Final = "agreeing_answers"


def refuse_restricting(
    field: ObservationField,
    readers: FieldReaders,
    agreeing_answers: int,
    *,
    warning_confirmed: bool,
    reads: FieldReads,
) -> None:
    """Refuse a restriction that the screen never offers, or that answers or dependents stop.

    Args:
        field: The field in the version in force, with its answers.
        readers: Who may read and answer the field after the restriction.
        agreeing_answers: How many agreeing answers make the field Final.
        warning_confirmed: Whether she confirmed the warning about the answers that exist.
        reads: The reads of the module's fields.

    Raises:
        InvalidInputError: The field is fixed or restricted already (P3), the readers are every
            member (P4), or the agreeing answers lie outside 1 to 10 (P5); the screen never offers
            these choices.
        RestrictionWarningNotConfirmed: The field has answers and she has not confirmed the
            warning that their values stay readable in the shared folder unless she blanks them
            (UC-43 E8).
        DependentFieldsNotRestricted: A current field depends on it and has other readers than the
            ones she chose, since an answer to that field could tell what the restriction hides
            (UC-43 E12).
    """
    if field.fixed:
        message = "PACHA keeps this field fixed, so it takes no mark"
        raise InvalidInputError(_FIELD, message)
    if field.readers is not FieldReaders.EVERY_MEMBER:
        message = "the field is restricted already; change its readers or lift its mark"
        raise InvalidInputError(_FIELD, message)
    _refuse_readers(readers)
    if agreeing_answers not in AGREEING_ANSWERS:
        message = f"a restricted field asks from 1 to 10 agreeing answers, not {agreeing_answers}"
        raise InvalidInputError(_AGREEING, message)
    if field.is_in_use() and not warning_confirmed:
        message = (
            f"the field «{field.name.original}» has answers whose values stay readable in the"
            " shared folder unless she blanks them; she confirms the warning first"
        )
        raise RestrictionWarningNotConfirmed(message)
    open_dependents = [
        each.name.original for each in reads.current_dependents(field.id) if each.readers != readers
    ]
    if open_dependents:
        message = (
            f"{name_dependents(open_dependents, field.name.original)};"
            " restrict each dependent field with the same readers first"
        )
        raise DependentFieldsNotRestricted(message)


def refuse_changing_readers(field: ObservationField, readers: FieldReaders) -> None:
    """Refuse to change the readers of a field that is not restricted, or to change them to none.

    Args:
        field: The field in the version in force.
        readers: Who may read and answer the field from now on.

    Raises:
        InvalidInputError: The field is not restricted, or the new readers are every member, which
            only a lift gives (P3 of change_field_readers; the screen never offers either).
    """
    if field.readers is FieldReaders.EVERY_MEMBER:
        message = "the field is not restricted, so it has no readers to change"
        raise InvalidInputError(_FIELD, message)
    _refuse_readers(readers)


def refuse_lifting(field: ObservationField) -> None:
    """Refuse to lift the restriction of a field that is not restricted.

    Args:
        field: The field in the version in force.

    Raises:
        InvalidInputError: The field is not restricted (P3 of lift_field_restriction).
    """
    if field.readers is FieldReaders.EVERY_MEMBER:
        message = "the field is not restricted, so there is no mark to lift"
        raise InvalidInputError(_FIELD, message)


def _refuse_readers(readers: FieldReaders) -> None:
    # A restriction admits the coordinators alone, or the coordinators with the experts and the
    # specialists. Every member means no restriction, and only a lift gives it (D-955).
    if readers is FieldReaders.EVERY_MEMBER:
        message = (
            "a restriction admits the coordinators alone, or them with experts and specialists"
        )
        raise InvalidInputError(_READERS, message)
