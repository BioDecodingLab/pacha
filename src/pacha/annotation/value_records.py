"""The handlers that derive the groups and the threat proposals of a species table (UC-43 V2).

A table that an expert or a coordinator gives to the species field writes, beside its values, a
record for each class, order or family that the organisation's list lacked and a record for each
threat category that a row gave (D-768, D-946). Each of the two records stands alone, so its handler
judges nothing against another record: a group counts when its record does, and a proposal shows
once the species that it concerns shows (UC-43 E1.1). A coordinator's later rejection of a proposal
is judged at its arrival against her role and against the versions and rejections that arrived
before it (UC-37 V3, pacha.annotation.proposal_states). A second handing leaves the same rows (C52
of D-1079).
"""

import uuid

from pacha.annotation.field_records import FieldRows
from pacha.annotation.ports import RolesOnArrival
from pacha.annotation.proposal_states import organisation_of, rejection_counts, show_state
from pacha.shared_kernel.author_roles import author_held_one_of
from pacha.shared_kernel.enumerations import Role, TaxonRank
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import ThreatCategoryProposalId
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey

# No later act changes a group, so a row that exists holds what its record says already.
_SHOW_GROUP = (
    "INSERT INTO taxonomic_group (id, name, rank, organisation) VALUES (?, ?, ?, ?)"
    " ON CONFLICT (id) DO NOTHING"
)


class TaxonomicGroupHandler:
    """Derives the row of a class, an order or a family from its record (D-768)."""

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file, which the subscriber's transaction has open.

        Args:
            own: The module's own file.
        """
        self._connection = own.connection

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Show the group, or take its row away when its record does not count.

        A group counts when its record does. A record that waits shows for its author at once
        (D-577), and one that failed the arrival check shows for nobody (D-370).

        Args:
            record: The group's record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        del arrival  # The group is judged by its verdict alone, so its arrival changes nothing.
        group = str(uuid.UUID(str(record.body["group"])))
        if record.verdict is Verdict.NOT_COUNTED:
            self._connection.execute("DELETE FROM taxonomic_group WHERE id = ?", (group,))
            return
        body = record.body
        self._connection.execute(
            _SHOW_GROUP,
            (
                group,
                str(body["name"]),
                TaxonRank(str(body["rank"])).value,
                str(body["organisation"]),
            ),
        )


class ThreatCategoryProposalHandler:
    """Derives the row of a threat category proposal from its record and its rejections (D-946).

    A proposal's record supersedes nothing. A coordinator's rejection is a later record of the
    same type that supersedes the proposal's record (UC-37 V3). The handler tells the two apart by
    that link and keeps both as versions of the proposal in ``field_version``.
    """

    def __init__(self, own: OwnFile, *, people: RolesOnArrival | None = None) -> None:
        """Keep the module's own file, which the subscriber's transaction has open.

        Args:
            own: The module's own file.
            people: Reads the coordinators at a rejection's arrival; None when no reader is
                wired, and then no rejection counts at its arrival.
        """
        self._connection = own.connection
        self._rows = FieldRows(own.connection)
        self._people = people

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the proposal's version and show its row once its species shows.

        The record of an act reaches its handlers in any order, so the species may show after the
        proposal. The handler of the species then shows the proposal again, from the version that
        this handler kept (``FieldRows.show_field``).

        Args:
            record: The proposal's record, or a rejection's; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        if record.superseded_record is not None:
            # A rejection names its proposal by the record that it supersedes, since a proposal's
            # identifier is its record's; its body only carries a copy (D-580).
            self._reject(record, arrival, ThreatCategoryProposalId(record.superseded_record))
            return
        proposal = ThreatCategoryProposalId(uuid.UUID(str(record.body["proposal"])))
        if record.verdict is Verdict.NOT_COUNTED:
            self._rows.forget_version(record.identifier)
            self._connection.execute(
                "DELETE FROM threat_category_proposal WHERE id = ?", (str(proposal),)
            )
            return
        self._rows.keep_version(record, arrival, proposal, counts=True)
        self._rows.show_proposal(proposal, record.body)

    def _reject(
        self, record: Record, arrival: ArrivalKey | None, proposal: ThreatCategoryProposalId
    ) -> None:
        # A rejection counts when it arrives before any version took the proposal in and before
        # any other rejection, and a later one stays in the history, not counted (UC-37 V3.2,
        # D-370). One that waits meets no such record, since the command refuses a proposal that
        # is no longer Pending. The local API admits only a coordinator's call (D-190), so her
        # rejection shows for her at once (D-577). One that the arrival check refused shows for
        # nobody.
        if record.verdict is Verdict.NOT_COUNTED:
            self._rows.forget_version(record.identifier)
        else:
            counts = rejection_counts(self._connection, proposal) and (
                arrival is None or self._by_coordinator(record, arrival, proposal)
            )
            self._rows.keep_version(record, arrival, proposal, counts=counts)
        show_state(self._connection, proposal)

    def _by_coordinator(
        self, record: Record, arrival: ArrivalKey, proposal: ThreatCategoryProposalId
    ) -> bool:
        # Only a coordinator of the proposal's organisation may reject one (UC-37 P1), as the
        # people view tells for the arrival from which the rejection counts (D-1038, D-1091). The
        # arrival check refuses an expert's rejection first, and this test is a second guard.
        if self._people is None:
            return False
        organisation = organisation_of(self._connection, proposal)
        return organisation is not None and author_held_one_of(
            record, {Role.COORDINATOR}, arrival, organisation=organisation, people=self._people
        )
