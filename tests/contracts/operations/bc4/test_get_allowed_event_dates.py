"""The contract tests of get_allowed_event_dates, an operation of FieldRegister.

The operation returns the earliest and latest dates that a new event of the camera may take and, for
a camera not found, the earliest last date verified working. The generator tools/contract_tests
wrote this file from the operation's design contract, so a change of the contract reaches the file
only through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="get_allowed_event_dates",
    query=True,
    definitions=(
        Definition(
            "a",
            ocl="cameras[camera]",
            reads="own store",
        ),
        Definition(
            "open_deployment",
            ocl=(
                "a.deployments->select(x | x.deletedAt->isEmpty() and x.state = #Active)->any(true)"
            ),
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-12 pre, "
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
            "A camera with this identifier exists and is not deleted (UC-12 E4.1, UC-12 E10.1).",
            ocl="cameras[camera]->notEmpty() and cameras[camera].deletedAt->isEmpty()",
            param="camera",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: earliest, latest, "
                "earliest_last_verified_working."
            ),
            ocl=(
                "Tuple{earliest = max(lastEvent(a).date, open_deployment.period.start.date), "
                "latest = TrustedClock.now().date, earliest_last_verified_working = if "
                "open_deployment->isEmpty() then None else max(open_deployment.period.start, "
                "MediaView.lastConfirmedTime(open_deployment)) endif}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
