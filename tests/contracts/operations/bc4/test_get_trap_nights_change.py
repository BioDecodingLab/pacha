"""The contract tests of get_trap_nights_change, an operation of FieldRegister.

The operation returns how the changes would alter the survey's trap-nights: before and after the
whole change. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="get_trap_nights_change",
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
            "A survey with this identifier exists and is not deleted (UC-35 E3.1).",
            ocl="surveys[survey]->notEmpty() and surveys[survey].deletedAt->isEmpty()",
            param="survey",
        ),
        Clause.precondition(
            "P3",
            "Every deployment that the changes add or remove exists (UC-35 E3.1).",
            ocl=(
                "changes.deployments_to_add->forAll(x | deployments[x]->notEmpty()) and "
                "changes.deployments_to_remove->forAll(x | deployments[x]->notEmpty())"
            ),
            param="changes",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: before, after.",
            ocl="Tuple{before = a.trapNights, after = trapNightsAfter(a, changes)}",
        ),
    ),
)

TestContract = CONTRACT.tests()
