"""The refusals of a deletion of an observation field or of one of its values (UC-43 Delete).

An expert or a coordinator deletes a field or a value that no answer uses. The service reads the
field with its values and its answers, asks this module whether the deletion may go on, and writes
the deletion that the domain classes make. The refusals follow the order of the sequence
diagrams: first what the screen assures, then the answers that use the field or the value (E3),
then the current fields that depend on the field (E11). Each refusal leaves nothing written.
"""

from pacha.annotation.domain import ObservationField
from pacha.annotation.errors import FieldHasCurrentDependents, FieldOrValueInUse
from pacha.annotation.field_reads import FieldReads
from pacha.annotation.field_rules import name_dependents
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.identifiers import FieldValueId

_FIELD = "field"
_VALUE = "value"


def refuse_deleting_field(field: ObservationField, reads: FieldReads) -> None:
    """Refuse to delete a field that PACHA keeps, that an answer uses or that others depend on.

    Args:
        field: The field in the version in force, with its answers.
        reads: The reads of the module's fields.

    Raises:
        InvalidInputError: The field is one of PACHA's two fixed fields, which the screen never
            offers for deletion (P3 of delete_observation_field, D-802, I-15).
        FieldOrValueInUse: An answer uses the field, so an expert retires it instead (UC-43 E3).
        FieldHasCurrentDependents: A field that is not retired depends on it (UC-43 E11). A
            dependent that is retired holds no one back.
    """
    _refuse_fixed(field)
    if field.is_in_use():
        message = (
            f"the field «{field.name.original}» has {_answers(field.answers)};"
            " retire it instead of deleting it"
        )
        raise FieldOrValueInUse(message)
    dependents = reads.current_dependents(field.id)
    if dependents:
        names = [each.name.original for each in dependents]
        message = (
            f"{name_dependents(names, field.name.original)};"
            " retire or delete each dependent field first"
        )
        raise FieldHasCurrentDependents(message)


def refuse_deleting_value(field: ObservationField, value: FieldValueId) -> None:
    """Refuse to delete a value of a fixed field, a value that is not the field's or one in use.

    Args:
        field: The field that holds the value, in the version in force, with its values and
            their answers.
        value: The value she deletes.

    Raises:
        InvalidInputError: The field is one of PACHA's two fixed fields (P4 of delete_field_value,
            D-802, I-15), or the value does not belong to the field (P3).
        FieldOrValueInUse: An answer uses the value, so an expert retires it instead (UC-43 E3).
    """
    _refuse_fixed(field)
    named = next((each for each in field.values if each.id == value), None)
    if named is None:
        message = "a value that the deletion names does not belong to the field"
        raise InvalidInputError(_VALUE, message)
    if field.is_value_in_use(value):
        message = (
            f"the value «{named.name.original}» of the field «{field.name.original}» has"
            f" {_answers(named.answers)}; retire it instead of deleting it"
        )
        raise FieldOrValueInUse(message)


def _answers(count: int) -> str:
    # An error message is a text that a person reads, so its noun agrees with the count (D-1063).
    return f"{count} answer" if count == 1 else f"{count} answers"


def _refuse_fixed(field: ObservationField) -> None:
    # The screen offers no deletion of «Cuántos» or «Tipo de observación», and nothing of their
    # values, so a call that comes round the screen stops here, as it does for a change (D-802).
    if field.fixed:
        message = "PACHA keeps this field fixed, so it deletes neither the field nor its values"
        raise InvalidInputError(_FIELD, message)
