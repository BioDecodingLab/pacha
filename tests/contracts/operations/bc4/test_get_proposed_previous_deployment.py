"""The contract tests of get_proposed_previous_deployment, an operation of FieldRegister.

The operation returns the deployment that the new one most likely continues at the station, with the
station's other deployments. The generator tools/contract_tests wrote this file from the operation's
design contract, so a change of the contract reaches the file only through the generator; a coder's
pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="get_proposed_previous_deployment",
    query=True,
    definitions=(
        Definition(
            "justRecorded",
            ocl=(
                "cameras[camera].deployments->select(x | x.station.id = station and x.period.start "
                "= start)->any(true)"
            ),
            reads="own store",
        ),
    ),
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
            "A camera with this identifier exists and is not deleted (UC-13 V1.2).",
            ocl="cameras[camera]->notEmpty() and cameras[camera].deletedAt->isEmpty()",
            param="camera",
        ),
        Clause.precondition(
            "P3",
            "A station with this identifier exists (UC-13 V1.2).",
            ocl="stations[station]->notEmpty()",
            param="station",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: new_deployment, proposed, "
                "station_deployments."
            ),
            ocl=(
                "Tuple{new_deployment = justRecorded.id, proposed = "
                "proposedPrevious(stations[station], camera, start), station_deployments = "
                "stations[station].deployments->collect(x | summaryOf(x))}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
