"""The contract tests of record_deployment_without_media, an operation of FieldRegister.

The coordinator records that an ended deployment produced no media, with the reason. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="record_deployment_without_media",
    query=False,
    definitions=(
        Definition(
            "a_dep",
            ocl="deployments[deployment]",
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
            "A deployment with this identifier exists and is not deleted (UC-13 V5.1).",
            ocl=(
                "deployments[deployment]->notEmpty() and "
                "deployments[deployment].deletedAt->isEmpty()"
            ),
            param="deployment",
        ),
        Clause.precondition(
            "P3",
            "The deployment is Ended, so a retrieval or a recorded end came first (UC-13 V5.1).",
            ocl="a_dep.state = #Ended",
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            "The deployment keeps the reason it has no media; it never becomes Ingested.",
            ocl="a_dep^set_noMediaReason(reason)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
