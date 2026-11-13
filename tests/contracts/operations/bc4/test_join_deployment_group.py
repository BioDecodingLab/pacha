"""The contract tests of join_deployment_group, an operation of FieldRegister.

The coordinator links a deployment to the deployment it continues at the same station, so their
recording time adds up. The generator tools/contract_tests wrote this file from the operation's
design contract, so a change of the contract reaches the file only through the generator; a coder's
pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="join_deployment_group",
    query=False,
    definitions=(
        Definition(
            "a_dep",
            ocl="deployments[deployment]",
            reads="own store",
        ),
        Definition(
            "prev",
            ocl="deployments[previous]",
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
            "A deployment with this identifier exists and is not deleted (UC-13 V1.3).",
            ocl=(
                "deployments[deployment]->notEmpty() and "
                "deployments[deployment].deletedAt->isEmpty()"
            ),
            param="deployment",
        ),
        Clause.precondition(
            "P3",
            (
                "A deployment with this identifier exists and is not deleted (UC-13 V1.3, D-669, "
                "D-979)."
            ),
            ocl="deployments[previous]->notEmpty() and deployments[previous].deletedAt->isEmpty()",
            param="previous",
        ),
        Clause.precondition(
            "P4",
            (
                "The two deployments stand at the same station, differ, and neither is already "
                "linked on that side (UC-13 V1.2, UC-13 V1.3, I-08)."
            ),
            ocl=(
                "prev.station = a_dep.station and prev <> a_dep and a_dep.previous->isEmpty() and "
                "prev.next->isEmpty()"
            ),
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            (
                "The new deployment names the deployment before it, and both belong to one "
                "deployment group."
            ),
            ocl="a_dep^add_previous(prev)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
