"""The contract tests of list_batches_with_open_fields, an operation of Annotation.

The operation lists the annotation batches whose holders have all answered all they can while an
answer in the batch still needs more people, each with its open fields. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Annotation,
    operation="list_batches_with_open_fields",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-07 V8.1).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: batch, open_fields, people.",
            ocl=(
                "batches->select(b | b.oclIsKindOf(AnnotationBatch) and "
                "b.holdersAnsweredAllTheyCan() and b.answersNeeded() > 0)->collect(b | Tuple{batch "
                "= b.id, open_fields = b.fieldsStillOpen(), people = b.holders()})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
