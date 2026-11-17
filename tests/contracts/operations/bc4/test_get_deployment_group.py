"""The contract tests of get_deployment_group, an operation of FieldRegister.

The operation returns the deployment group of the deployment, the deployments of one station, with
the recording nights they add up and the nights between them that do not count. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="get_deployment_group",
    query=True,
    definitions=(
        Definition(
            "a",
            ocl="deployments[deployment]",
            reads="own store",
        ),
        Definition(
            "group",
            ocl="a.group()",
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
            "A deployment with this identifier exists and is not deleted (UC-13 V1.4).",
            ocl=(
                "deployments[deployment]->notEmpty() and "
                "deployments[deployment].deletedAt->isEmpty()"
            ),
            param="deployment",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: deployments, "
                "recording_nights, nights_between_not_counted."
            ),
            ocl=(
                "Tuple{deployments = group->collect(x | summaryOf(x)), recording_nights = "
                "group->collect(x | x.trapNights)->sum(), nights_between_not_counted = "
                "gapNights(group)}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
