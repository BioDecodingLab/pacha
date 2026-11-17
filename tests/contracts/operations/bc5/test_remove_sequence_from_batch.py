"""The contract tests of remove_sequence_from_batch, an operation of MediaService.

The annotator's sequence leaves her batch because every one of its media is in the recycle bin or
erased, as a sequence withdrawn from annotation does. The generator tools/contract_tests wrote this
file from the operation's design contract, so a change of the contract reaches the file only through
the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="remove_sequence_from_batch",
    query=False,
    definitions=(
        Definition(
            "a_sequence",
            ocl="sequences[sequence]",
            reads="own store",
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
            "A sequence with this identifier exists (UC-02 E14.2).",
            ocl="sequences[sequence]->notEmpty()",
            param="sequence",
        ),
        Clause.precondition(
            "P3",
            (
                "Every medium of the sequence is in the recycle bin or erased (UC-02 E14, UC-02 "
                "E14.1, UC-02 E14.2)."
            ),
            ocl=(
                "a_sequence.media->forAll(m | m.fileState = #inTheRecycleBin or m.fileState = "
                "#erased)"
            ),
            param=None,
        ),
        Clause.precondition(
            "P4",
            (
                "The annotator holds an open assignment on a batch that holds the sequence (UC-02 "
                "pre, UC-02 E14.2)."
            ),
            ocl="AssignmentView.holdsSequence(annotator, sequence)",
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            (
                "The sequence is withdrawn from annotation, so it enters no batch and leaves the "
                "one that holds it (UC-02 E14.2; D-302, D-537)."
            ),
            ocl="a_sequence^set_withdrawn(true)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
