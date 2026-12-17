"""Invented facts of observation fields and their values, for the tests of what an export gives.

Each identifier comes from the name, so a test names a field or a value by its words and every
test of the module reads the same one (D-1082).
"""

import uuid

from pacha.publication.rows import FieldFacts, ValueFacts
from pacha.shared_kernel.identifiers import FieldValueId, ObservationFieldId


def name_id(name: str) -> uuid.UUID:
    """Give the identifier that a name always has, so two tests that use a name agree."""
    return uuid.uuid5(uuid.NAMESPACE_DNS, name)


def field_facts(name: str, column: str | None = None) -> FieldFacts:
    """Make the facts of a field; a field with a Camtrap DP column has a standard column."""
    return FieldFacts(
        id=ObservationFieldId(name_id(name)), name=name, column=column, standard=column is not None
    )


def value_facts(
    name: str, term: str | None = None, scientific_name: str | None = None
) -> ValueFacts:
    """Make the facts of a value of a field's list."""
    return ValueFacts(
        id=FieldValueId(name_id(name)), name=name, term=term, scientific_name=scientific_name
    )
