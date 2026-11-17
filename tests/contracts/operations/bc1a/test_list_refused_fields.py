"""The contract tests of list_refused_fields, an operation of Annotation.

The operation lists the fields that the person named cannot receive, each with the reason. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="list_refused_fields",
    query=True,
    definitions=(
        Definition(
            "fs",
            ocl="fields_of_a_sequence->collect(i | fields[i])",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-19 E6.1).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.precondition(
            "P2",
            "Every field named exists in Annotation's store (UC-19 E6.1).",
            ocl="fs->forAll(f | f->notEmpty())",
            param="fields_of_a_sequence",
        ),
        Clause.precondition(
            "P3",
            "A person with this identifier exists in the organisation (UC-19 E6.1).",
            ocl="PeopleView[holder]->notEmpty()",
            param="holder",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: field, reason.",
            ocl=(
                "fs->collect(f | Tuple{field = f.id, reason = f.refusalFor(holder)})->reject(r | "
                "r.reason->isEmpty())"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
