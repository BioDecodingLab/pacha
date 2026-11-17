"""The contract tests of list_issued_assignments, an operation of Annotation.

The operation lists the assignments that now exist on the batches. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Annotation,
    operation="list_issued_assignments",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-07 pre).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "Every batch named exists in Annotation's store (UC-07 main.4, UC-07 V3.4, UC-07 E8).",
            ocl="batches->forAll(b | self.batches[b]->notEmpty())",
            param="batches",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: assignment, batch, code, "
                "kind, state, sequences_left, media_size, holder, sequence_count."
            ),
            ocl=(
                "batches->collect(b | self.batches[b].assignments)->flatten()->select(a | a.state "
                "= #Issued)->collect(a | a.summarise(a.holder.id))"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
