"""The contract tests of list_deployments, an operation of FieldRegister.

The operation lists the deployments that match the filter, each under every survey it belongs to.
The generator tools/contract_tests wrote this file from the operation's design contract, so a change
of the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=FieldRegister,
    operation="list_deployments",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-13 pre).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.precondition(
            "P2",
            (
                "Every survey, camera and purpose that the filter names exists (UC-13 Listing, "
                "step 1)."
            ),
            ocl=(
                "(filter.survey->notEmpty() implies surveys[filter.survey]->notEmpty()) and "
                "(filter.camera->notEmpty() implies cameras[filter.camera]->notEmpty()) and "
                "filter.purposes->forAll(p | purposes[p]->notEmpty())"
            ),
            param="filter",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: deployment, code, camera, "
                "station, place, start, end, state, trap_nights."
            ),
            ocl=(
                "Deployment.allInstances()->select(x | x.deletedAt->isEmpty() and "
                "(filter.survey->isEmpty() or x.surveys->exists(s | s.id = filter.survey)) and "
                "(filter.camera->isEmpty() or x.camera.id = filter.camera) and "
                "(filter.state->isEmpty() or x.state = filter.state) and (filter.period->isEmpty() "
                "or overlapsFilter(x.period, filter.period)) and filter.purposes->forAll(p | "
                "x.visits.purposes->exists(q | q.id = p)))->collect(x | summaryOf(x))"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
