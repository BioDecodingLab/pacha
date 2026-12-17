"""The handlers that derive the groups and the threat proposals of a species table (UC-43 V2).

A table that an expert or a coordinator gives to the species field writes, beside its values, a
record for each class, order or family that the organisation's list lacked and a record for each
threat category that a row gave (D-768, D-946). Each of the two records stands alone, so its handler
judges nothing against another record: a group counts when its record does, and a proposal shows
once the species that it concerns shows (UC-43 E1.1). A second handing leaves the same rows (C52 of
D-1079).
"""

import uuid

from pacha.annotation.field_records import FieldRows
from pacha.shared_kernel.enumerations import TaxonRank
from pacha.shared_kernel.files import OwnFile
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
    """Derives the row of a threat category proposal from its record (D-946)."""

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file, which the subscriber's transaction has open.

        Args:
            own: The module's own file.
        """
        self._connection = own.connection
        self._rows = FieldRows(own.connection)

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the proposal's version and show its row once its species shows.

        The record of an act reaches its handlers in any order, so the species may show after the
        proposal. The handler of the species then shows the proposal again, from the version that
        this handler kept (``FieldRows.show_field``).

        Args:
            record: The proposal's record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        proposal = uuid.UUID(str(record.body["proposal"]))
        if record.verdict is Verdict.NOT_COUNTED:
            self._rows.forget_version(record.identifier)
            self._connection.execute(
                "DELETE FROM threat_category_proposal WHERE id = ?", (str(proposal),)
            )
            return
        self._rows.keep_version(record, arrival, proposal, counts=True)
        self._rows.show_proposal(proposal, record.body)
