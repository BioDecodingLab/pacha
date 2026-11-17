"""The contract tests of list_people_who_may_read, an operation of Annotation.

The operation lists the display names of the active people who may read a message on the field, the
only people she may name. The generator tools/contract_tests wrote this file from the operation's
design contract, so a change of the contract reaches the file only through the generator; a coder's
pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="list_people_who_may_read",
    query=True,
    definitions=(
        Definition(
            "a_type",
            ocl="observationFields[field]",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds a role that writes messages (UC-45 "
                "V9.2, UC-45 pre)."
            ),
            ocl="PeopleView[author]->notEmpty()",
            param="author",
        ),
        Clause.precondition(
            "P2",
            "A sequence with this identifier exists (UC-45 V9.2).",
            ocl="MediaView[sequence]->notEmpty()",
            param="sequence",
        ),
        Clause.precondition(
            "P3",
            "An observation field with this identifier exists (UC-45 V9.2).",
            ocl="observationFields[field]->notEmpty()",
            param="field",
        ),
        Clause.result(
            "The query returns its result.",
            ocl=(
                "PeopleView.activeMembers()->select(p | a_type.mayBeReadBy(p))->collect(p | "
                "p.displayName)"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
