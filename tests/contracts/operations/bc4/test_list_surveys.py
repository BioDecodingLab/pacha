"""The contract tests of list_surveys, an operation of FieldRegister.

The operation lists the surveys of the organisation that are not deleted, with their periods and
deployment counts. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=FieldRegister,
    operation="list_surveys",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-35 pre).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: survey, code, name, "
                "period, deployments_count."
            ),
            ocl=(
                "Survey.allInstances()->select(s | s.deletedAt->isEmpty())->collect(s | "
                "Tuple{survey = s.id, code = s.code, name = s.name, period = s.period, "
                "deployments_count = s.deployments->select(x | x.deletedAt->isEmpty())->size()})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
