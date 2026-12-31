"""Tells whether a coordinator made a record, as the count of the record needs it (D-190).

The arrival check refuses an act that its author's role forbids, such as an annotator's blanking of
an answer (UC-43 E8). Annotation and Models and datasets obey such a record only from a
coordinator, so they ask here too, as a second guard. The Field register asks about each record of
a survey, and there the question is the only guard: the check counts an expert's record, which may
change the design alone (D-606). Three modules ask, so the rule lives in the shared kernel once.
"""

from typing import Protocol

from pacha.shared_kernel.author_roles import author_held_one_of
from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey
from pacha.shared_kernel.views import PeopleView


class CoordinatorsInForce(Protocol):
    """Tells whether a coordinator made a record.

    The people view of Synchronisation and membership serves this.
    """

    def made(self, record: Record, arrival: ArrivalKey) -> bool:
        """Tell whether the record's author was a coordinator, as the record's count needs it.

        Args:
            record: The record, which tells whether a coordinator's decision counts it.
            arrival: The arrival from which the record counts; a grant counts once its own record
                arrived before the key (D-1091).

        Returns:
            True when her coordinator grant counted then, or had counted by then when a decision
            counts the record (``author_held_one_of``).
        """


class CoordinatorsInForceView:
    """Tells whether a coordinator made a record, through the people view.

    Synchronisation and membership owns the grants, so another module reads them through its
    read-only view (D-1038, D-1057).
    """

    def __init__(self, people: PeopleView) -> None:
        """Keep the people view.

        Args:
            people: The read-only view of Synchronisation and membership's people.
        """
        self._people = people

    def made(self, record: Record, arrival: ArrivalKey) -> bool:
        """Tell whether the record's author held the coordinator role that its count needs.

        Args:
            record: The record.
            arrival: The arrival from which the record counts (D-1091).

        Returns:
            True when she held the role; a person whom the people's file lacks never did. A person
            whose row a deletion took away still did, so a replay after the deletion judges her
            records alike (D-228, C52 of D-1079).
        """
        organisation = self._people.organisation_on_record(record.author)
        return organisation is not None and author_held_one_of(
            record,
            {Role.COORDINATOR},
            arrival,
            organisation=organisation,
            people=self._people,
        )


def blanking_counts(
    record: Record, arrival: ArrivalKey | None, coordinators: CoordinatorsInForce | None
) -> bool:
    """Tell whether a record that blanks an answer counts (UC-43 E8).

    A record that still waits was made here, by a person whom the local API let through, so it
    counts until its arrival is judged.

    Args:
        record: The blanking; its verdict is None while it waits.
        arrival: The record's arrival key, or None while it waits.
        coordinators: Tells whether a coordinator made the record. Without it, no arrived blanking
            counts, since nothing shows its author's right (QA-5).

    Returns:
        True when no arrival check refused the record and a coordinator made it.
    """
    signed = arrival is None or (coordinators is not None and coordinators.made(record, arrival))
    return record.verdict is not Verdict.NOT_COUNTED and signed
