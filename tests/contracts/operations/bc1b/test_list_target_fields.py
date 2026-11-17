"""The contract tests of list_target_fields, an operation of Annotation.

The operation lists the observation fields that a retraining may target: the fields that are not
restricted. PACHA offers only these fields (UC-34 main.3, D-553). The generator tools/contract_tests
wrote this file from the operation's design contract, so a change of the contract reaches the file
only through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Annotation,
    operation="list_target_fields",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the ML practitioner role (UC-34 pre).",
            ocl=(
                "PeopleView[ml_practitioner]->notEmpty() and "
                "PeopleView[ml_practitioner].rolesInForce->exists(r | r = #MLPractitioner)"
            ),
            param="ml_practitioner",
        ),
        Clause.precondition(
            "P2",
            "A model is Current (UC-34 pre).",
            ocl="ModelView.currentModels()->notEmpty()",
            param=None,
        ),
        Clause.result(
            "The result holds the fields that its definition gives: field, name.",
            ocl=(
                "observationFields->select(f | f.readers = #every member)->collect(f | Tuple{field "
                "= f.id, name = f.name})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
