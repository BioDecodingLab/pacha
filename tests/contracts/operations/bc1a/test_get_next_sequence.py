"""The contract tests of get_next_sequence, an operation of Annotation.

The operation returns the next sequence of the assignment that the annotator has to answer. The
sequence whose partial answer she kept with keep_partial_answer comes first, with her kept answers
in its tracks (UC-02 E2.1). The generator tools/contract_tests wrote this file from the operation's
design contract, so a change of the contract reaches the file only through the generator; a coder's
pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_next_sequence",
    query=True,
    definitions=(
        Definition(
            "a",
            ocl="assignments[assignment]",
            reads="own store",
        ),
        Definition(
            "toAnswer",
            ocl="a.batch.sequencesToAnswer(annotator)",
            reads="own store, AnnotationBatch.memberships",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-02 pre).",
            ocl="PeopleView[annotator]->notEmpty()",
            param="annotator",
        ),
        Clause.precondition(
            "P2",
            "An assignment with this identifier exists in Annotation's store (UC-02 main.1).",
            ocl="assignments[assignment]->notEmpty()",
            param="assignment",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: sequence, media, tracks, "
                "deployment, proposals, fields, sequences_left, blind."
            ),
            ocl="if toAnswer->isEmpty() then None else toAnswer->first().toAnswer(annotator) endif",
        ),
    ),
)

TestContract = CONTRACT.tests()
