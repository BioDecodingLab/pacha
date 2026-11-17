"""The contract tests of get_offer_counts, an operation of Annotation.

The operation counts the offered batches that match each filter the annotator can pick. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_offer_counts",
    query=True,
    definitions=(
        Definition(
            "offered",
            ocl=(
                "batches->select(b | b.oclIsKindOf(AnnotationBatch) and b.onOffer and "
                "b.hasWorkFor(annotator))"
            ),
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-01 pre).",
            ocl="PeopleView[annotator]->notEmpty()",
            param="annotator",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: day, night, "
                "with_proposals, without_proposals."
            ),
            ocl=(
                "Tuple{day = offered->reject(b | b.isNight())->size(), night = offered->select(b | "
                "b.isNight())->size(), with_proposals = offered->select(b | "
                "b.carriesProposals())->size(), without_proposals = offered->reject(b | "
                "b.carriesProposals())->size()}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
