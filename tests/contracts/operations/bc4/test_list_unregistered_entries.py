"""The contract tests of list_unregistered_entries, an operation of FieldRegister.

The operation lists the Epicollect entries of the station and period that no deployment uses yet.
The generator tools/contract_tests wrote this file from the operation's design contract, so a change
of the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=FieldRegister,
    operation="list_unregistered_entries",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-14 pre, "
                "QA-5, UC-13 pre)."
            ),
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->includes(#coordinator)"
            ),
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "A station with this identifier exists (UC-14 V9.3, UC-14 V11.2).",
            ocl="stations[station]->notEmpty()",
            param="station",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: entry, action, moment, "
                "camera_label, station_label, registered."
            ),
            ocl=(
                "epicollectEntriesIn(station, period)->select(e | not "
                "entryRegistered(e.identifier))->collect(e | Tuple{entry = e.identifier, action = "
                "e.action, moment = e.moment, camera_label = e.cameraLabel, station_label = "
                "e.stationLabel, registered = false})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
