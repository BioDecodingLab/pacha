"""The contract tests of list_deployments_to_add, an operation of FieldRegister.

The operation lists the deployments that the coordinator may add to the survey, each with the nights
it would count inside the survey's period. The generator tools/contract_tests wrote this file from
the operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="list_deployments_to_add",
    query=True,
    definitions=(
        Definition(
            "a",
            ocl="surveys[survey]",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-35 pre, "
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
            "A survey with this identifier exists and is not deleted (UC-35 V3.1).",
            ocl="surveys[survey]->notEmpty() and surveys[survey].deletedAt->isEmpty()",
            param="survey",
        ),
        Clause.precondition(
            "P3",
            "Every survey, camera and purpose that the filter names exists (UC-35 V3.1).",
            ocl=(
                "(filter.survey->notEmpty() implies surveys[filter.survey]->notEmpty()) and "
                "(filter.camera->notEmpty() implies cameras[filter.camera]->notEmpty()) and "
                "filter.purposes->forAll(p | purposes[p]->notEmpty())"
            ),
            param="filter",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: deployment, code, "
                "nights_counted."
            ),
            ocl=(
                "Deployment.allInstances()->select(x | x.deletedAt->isEmpty() and not "
                "a.deployments->includes(x) and (filter.survey->isEmpty() or x.surveys->exists(s | "
                "s.id = filter.survey)) and (filter.camera->isEmpty() or x.camera.id = "
                "filter.camera) and (filter.state->isEmpty() or x.state = filter.state) and "
                "(filter.period->isEmpty() or overlapsFilter(x.period, filter.period)))->collect(x "
                "| Tuple{deployment = x.id, code = x.code, nights_counted = nightsInside(x, "
                "a.period)})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
