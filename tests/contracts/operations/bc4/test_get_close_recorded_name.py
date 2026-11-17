"""The contract tests of get_close_recorded_name, an operation of FieldRegister.

The operation returns the recorded make, model or owner that is close to the typed name, such as
Reconyx for Reconix, if any. The generator tools/contract_tests wrote this file from the operation's
design contract, so a change of the contract reaches the file only through the generator; a coder's
pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=FieldRegister,
    operation="get_close_recorded_name",
    query=True,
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
        Clause.result(
            "The result holds the fields that its definition gives: name.",
            ocl=(
                "let r = recordedNames(kind)->select(x | x <> name and closeTo(x, name)) in if "
                "r->isEmpty() then None else r->first() endif"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
