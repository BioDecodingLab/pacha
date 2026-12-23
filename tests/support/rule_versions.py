"""Version 1 of an invented organisation's consensus rule, and the record of a later version."""

import uuid
from typing import Final

from pydantic import JsonValue, TypeAdapter

from pacha.annotation.defaults import DEFAULT_RULE
from pacha.annotation.domain import ConsensusRule
from pacha.shared_kernel.identifiers import OrganisationId, PersonId, RecordId, RuleVersionNumber
from pacha.shared_kernel.records import Record
from tests.support.annotation import KEY
from tests.support.clock import START

ORGANISATION: Final = OrganisationId(uuid.UUID(int=3))
COORDINATOR: Final = PersonId(uuid.UUID(int=1))
FIRST: Final = ConsensusRule(
    id=RecordId(uuid.UUID(int=8)),
    number=RuleVersionNumber(1),
    organisation=ORGANISATION,
    signed_by=COORDINATOR,
    signed_at=START,
    values=DEFAULT_RULE,
)
_GROUPS: Final = TypeAdapter(list[dict[str, JsonValue]])


def record_of(version: ConsensusRule) -> Record:
    """Give the record that carries a version, as the coordinator's signature writes it.

    Args:
        version: The version.

    Returns:
        Its record, which waits for its arrival.
    """
    return Record(
        identifier=version.id,
        type=ConsensusRule.record_type,
        version=1,
        author=version.signed_by,
        key=KEY,
        time=version.signed_at,
        superseded_record=None,
        body=version.body(),
    )


def groups_in(record: Record) -> list[dict[str, JsonValue]]:
    """Return the species groups of a version's body, in their order."""
    return _GROUPS.validate_python(record.body["accepted_ranks"])
