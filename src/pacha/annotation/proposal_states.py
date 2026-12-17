"""How a threat category proposal becomes Accepted or Rejected, never both (I-75, UC-37 V2, V3).

A proposal's state is derived from two kinds of later record. A version of the consensus rule
takes the proposal in (A209), and a coordinator's rejection is a record of the proposal's own type
that supersedes the proposal's record and carries her reason (D-580). Each counts only when it
arrives while the proposal is still Pending among the arrived records, so the first of them to
arrive decides, and every later one stays in the history, not counted (D-370). A rejection counts
only when its author was a coordinator of the proposal's organisation at its arrival (UC-37 P1).
The bus hands the records in arrival order on every computer, so every computer derives the same
state (D-1091).

Annotation keeps every rejection as a row of ``field_version``, the table of the catalogue's
versions, whose entity is the proposal. Example: Greta's rejection arrives at 10:02 and Hugo's at
10:05, so Greta's row counts and holds the reason that the proposal shows, and Hugo's row does not
count.
"""

import sqlite3
import uuid
from collections.abc import Iterable
from typing import Final

from pacha.annotation.domain import ThreatCategoryProposal
from pacha.shared_kernel.enumerations import ThreatCategoryProposalState
from pacha.shared_kernel.identifiers import OrganisationId, RecordId, ThreatCategoryProposalId

_PROPOSAL: Final = ThreatCategoryProposal.record_type

# A proposal's record supersedes nothing, and its only later record is a rejection, which
# supersedes it. So a row of the proposal's type that supersedes a record is a rejection. A
# rejection holds once it arrived and counts. On her own computer, her rejection that waits holds
# at once too (D-577), until a version that arrives takes the proposal in, so no row is Accepted
# and Rejected at once, even in the transaction of the version's arrival (I-75). The arrived
# rejection comes first: in the transaction of its arrival, another coordinator's rejection that
# waits on this computer still holds. The reason lies under the body's key REJECTION_REASON of
# pacha.annotation.domain.
_SHOW_STATE: Final = (
    "UPDATE threat_category_proposal AS p SET"
    " rejection_reason = (SELECT json_extract(v.body, '$.rejection_reason')"
    "  FROM field_version AS v WHERE v.entity = p.id AND v.record_type = :type"
    "  AND v.supersedes IS NOT NULL AND v.counts = 1"
    "  AND (v.arrived_stamp IS NOT NULL OR p.accepted_in IS NULL)"
    "  ORDER BY v.arrived_stamp IS NULL, v.id LIMIT 1),"
    " state = CASE WHEN EXISTS (SELECT 1"
    "  FROM field_version AS v WHERE v.entity = p.id AND v.record_type = :type"
    "  AND v.supersedes IS NOT NULL AND v.counts = 1"
    "  AND (v.arrived_stamp IS NOT NULL OR p.accepted_in IS NULL)) THEN :rejected"
    " WHEN p.accepted_in IS NOT NULL THEN :accepted ELSE :pending END"
    " WHERE p.id = :proposal"
)
# A version takes the proposal in only while no version did and no counted rejection arrived.
# Her rejection that still waits gives way (I-75).
_ACCEPT: Final = (
    "UPDATE threat_category_proposal AS p SET accepted_in = :version"
    " WHERE p.id = :proposal AND p.accepted_in IS NULL"
    " AND NOT EXISTS (SELECT 1 FROM field_version AS v WHERE v.entity = p.id"
    "  AND v.record_type = :type AND v.supersedes IS NOT NULL AND v.counts = 1"
    "  AND v.arrived_stamp IS NOT NULL)"
)
# The judgement runs before the rejection's own row is kept. Her copy of the record that waited has
# no arrival yet, and a second handing never judges again, so the rejection never meets itself.
_REJECTION_COUNTS: Final = (
    "SELECT NOT EXISTS (SELECT 1 FROM field_version AS v WHERE v.entity = :proposal"
    "  AND v.record_type = :type AND v.supersedes IS NOT NULL AND v.counts = 1"
    "  AND v.arrived_stamp IS NOT NULL)"
    " AND NOT EXISTS (SELECT 1 FROM threat_category_proposal"
    "  WHERE id = :proposal AND accepted_in IS NOT NULL)"
)
# The proposal's organisation owns the species field that holds the proposal's species. The
# proposal's own record names that species, and that record's identifier is the proposal's.
_ORGANISATION: Final = (
    "SELECT o.organisation FROM field_version AS p"
    " JOIN field_value AS v ON v.id = json_extract(p.body, '$.species')"
    " JOIN observation_field AS o ON o.id = v.field"
    " WHERE p.id = :proposal"
)


def show_state(connection: sqlite3.Connection, proposal: ThreatCategoryProposalId) -> None:
    """Write the state and the reason that the kept rejections and the accepting version give.

    Every handing that changes a rejection's row, and every showing of a proposal's row, ends
    here, so the row follows the records whatever order its parts arrive in (C52 of D-1079).

    Args:
        connection: Annotation's own file, inside the handler's transaction.
        proposal: The proposal, which may have no row yet.
    """
    connection.execute(
        _SHOW_STATE,
        {
            "type": _PROPOSAL,
            "proposal": str(proposal),
            "rejected": ThreatCategoryProposalState.REJECTED.value,
            "accepted": ThreatCategoryProposalState.ACCEPTED.value,
            "pending": ThreatCategoryProposalState.PENDING.value,
        },
    )


def rejection_counts(connection: sqlite3.Connection, proposal: ThreatCategoryProposalId) -> bool:
    """Judge a rejection at its arrival, against the records that arrived before it.

    Args:
        connection: Annotation's own file, inside the handler's transaction.
        proposal: The rejected proposal.

    Returns:
        True when no version took the proposal in and no other rejection of it counts.
    """
    (counts,) = connection.execute(
        _REJECTION_COUNTS, {"type": _PROPOSAL, "proposal": str(proposal)}
    ).fetchone()
    return bool(counts)


def organisation_of(
    connection: sqlite3.Connection, proposal: ThreatCategoryProposalId
) -> OrganisationId | None:
    """Give the organisation whose species field holds the proposal's species.

    Args:
        connection: Annotation's own file, inside the handler's transaction.
        proposal: The proposal.

    Returns:
        The organisation, or None when this computer keeps no counted record of the proposal or
        its species does not show.
    """
    found = connection.execute(_ORGANISATION, {"proposal": str(proposal)}).fetchone()
    return None if found is None else OrganisationId(uuid.UUID(str(found[0])))


def accept(
    connection: sqlite3.Connection,
    version: RecordId,
    proposals: Iterable[ThreatCategoryProposalId],
) -> None:
    """Let a version that comes into force take in the proposals that its coordinator accepted.

    Args:
        connection: Annotation's own file, inside the handler's transaction.
        version: The version's record.
        proposals: The proposals that the version names.
    """
    for proposal in proposals:
        connection.execute(
            _ACCEPT, {"type": _PROPOSAL, "version": str(version), "proposal": str(proposal)}
        )
        show_state(connection, proposal)
