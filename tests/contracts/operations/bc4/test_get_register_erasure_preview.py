"""The contract tests of get_register_erasure_preview, an operation of FieldRegister.

The operation returns what erasing the notes of the register would remove: visits, typed notes and
recordings. The generator tools/contract_tests wrote this file from the operation's design contract,
so a change of the contract reaches the file only through the generator; a coder's pull request
never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=FieldRegister,
    operation="get_register_erasure_preview",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-51 pre, "
                "QA-5)."
            ),
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->includes(#coordinator)"
            ),
            param="coordinator",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: visits, typed_notes, "
                "recordings."
            ),
            ocl=(
                "Tuple{visits = KeptAnswer.allInstances()->collect(k | k.visit)->asSet()->size(), "
                "typed_notes = KeptAnswer.allInstances()->select(k | k.text->notEmpty())->size(), "
                "recordings = KeptAnswer.allInstances()->select(k | "
                "k.recording->notEmpty())->size()}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
