"""The contract tests of get_latest_security_act, an operation of Synchronisation.

The operation returns the last act that changed the person's access, who made it and from when it
counts. The generator tools/contract_tests wrote this file from the operation's design contract, so
a change of the contract reaches the file only through the generator; a coder's pull request never
changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Synchronisation,
    operation="get_latest_security_act",
    query=True,
    definitions=(
        Definition(
            "access_acts",
            ocl="Record.allInstances()->select(r | r.changesAccessOf(person))",
            reads=(
                "own store; an act that changes her access is a grant or removal of a role, a "
                "status change or a key revocation (UC-36 E12.2)"
            ),
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-36 pre).",
            ocl="people[member]->notEmpty()",
            param="member",
        ),
        Clause.precondition(
            "P2",
            "A person with this identifier exists in the organisation (UC-36 pre).",
            ocl="people[person]->notEmpty()",
            param="person",
        ),
        Clause.precondition(
            "P3",
            "An act that changes her access exists for the person (UC-36 E12.2).",
            ocl="access_acts->notEmpty()",
            param=None,
        ),
        Clause.result(
            "The result holds the fields that its definition gives: act, made_by, counts_from.",
            ocl=(
                "let a = access_acts->sortedBy(arrivedAt)->last() in Tuple{act = a.kind, made_by = "
                "Record.authorName(a), counts_from = Record.arrivalOf(a)}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
