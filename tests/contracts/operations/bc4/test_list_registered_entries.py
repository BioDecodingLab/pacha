"""The contract tests of list_registered_entries, an operation of FieldRegister.

The operation lists the Epicollect entries that PACHA already holds, with who registered each and
when. The generator tools/contract_tests wrote this file from the operation's design contract, so a
change of the contract reaches the file only through the generator; a coder's pull request never
changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=FieldRegister,
    operation="list_registered_entries",
    query=True,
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
            (
                "Each identifier is an entry of the confirmation that PACHA refused as already "
                "registered (UC-13 E11.1)."
            ),
            ocl="entries->forAll(e | e->notEmpty())",
            param="entries",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: entry, registered_by, "
                "registered_at."
            ),
            ocl=(
                "entries->select(e | entryRegistered(e))->collect(e | Tuple{entry = e, "
                "registered_by = entryRecord(e).importedBy.id, registered_at = "
                "entryRecord(e).importedAt})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
