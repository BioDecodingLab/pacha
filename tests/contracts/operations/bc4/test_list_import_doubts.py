"""The contract tests of list_import_doubts, an operation of FieldRegister.

The operation lists the entries of the import that PACHA cannot place without the coordinator's
decision, each with a reason and a proposed fix. The generator tools/contract_tests wrote this file
from the operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="list_import_doubts",
    query=True,
    definitions=(
        Definition(
            "built",
            ocl="buildDeployments(readEntries(request), request)",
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
            "Every survey of the request exists, and a time zone is given (UC-13 E14.1).",
            ocl=(
                "request.surveys->forAll(s | surveys[s]->notEmpty()) and "
                "request.utc_offset->notEmpty()"
            ),
            param="request",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: doubt, kind, reason, "
                "proposed_fix, built_deployment, visit."
            ),
            ocl="built->collect(b | b.doubts)->flatten()",
        ),
    ),
)

TestContract = CONTRACT.tests()
