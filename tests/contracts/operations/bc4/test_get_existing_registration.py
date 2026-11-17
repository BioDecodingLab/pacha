"""The contract tests of get_existing_registration, an operation of FieldRegister.

The operation returns the visit already recorded for the camera, station, day and action, or the
Epicollect entry not yet registered, if any. The generator tools/contract_tests wrote this file from
the operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=FieldRegister,
    operation="get_existing_registration",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-13 pre, "
                "QA-5)."
            ),
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->includes(#coordinator)"
            ),
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "A camera with this identifier exists and is not deleted (UC-13 E15.1).",
            ocl="cameras[camera]->notEmpty() and cameras[camera].deletedAt->isEmpty()",
            param="camera",
        ),
        Clause.precondition(
            "P3",
            "A station with this identifier exists (UC-13 E15.1).",
            ocl="stations[station]->notEmpty()",
            param="station",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: registered_visit, "
                "registered_by, registered_at, entry_not_registered."
            ),
            ocl=(
                "let v = Visit.allInstances()->select(x | x.deployment.camera.id = camera and "
                "x.deployment.station.id = station and x.moment.date = day and x.action = "
                "action)->any(true) in if v->isEmpty() and unregisteredEntry(camera, station, day, "
                "action)->isEmpty() then None else Tuple{registered_visit = v.id, registered_by = "
                "v.entry.importedBy.id, registered_at = v.entry.importedAt, entry_not_registered = "
                "unregisteredEntry(camera, station, day, action)} endif"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
