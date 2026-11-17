"""The contract tests of get_what_to_start, an operation of Annotation.

The operation returns the batches on offer and the one PACHA recommends. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_what_to_start",
    query=True,
    definitions=(
        Definition(
            "offered",
            ocl="batches->select(b | b.onOffer and b.hasWorkFor(member))",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-51 V4.1).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: batches_on_offer, recommended.",
            ocl=(
                "Tuple{batches_on_offer = offered->size(), recommended = offered->sortedBy(b | "
                "b.bestRank())->first().id}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
