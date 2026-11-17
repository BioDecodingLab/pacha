"""The contract tests of clear_proposals, an operation of Annotation.

The operation removes every track of the sequence from the annotator's work at once; the proposals
stay recorded. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation import errors
from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="clear_proposals",
    query=False,
    definitions=(
        Definition(
            "openAssignment",
            ocl=(
                "assignments[annotator]->select(a | (a.state = #Issued or a.state = #BeingWorked) "
                "and a.batch.memberships->exists(m | m.sequence.id = sequence))->any(true)"
            ),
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
            "A sequence with this identifier exists, read through the Media view (UC-02 V6.1).",
            ocl="MediaView[sequence]->notEmpty()",
            param="sequence",
        ),
        Clause.precondition(
            "P3",
            "She holds an assignment whose batch holds the sequence (UC-02 pre).",
            ocl=(
                "assignments[annotator]->exists(a | a.batch.memberships->exists(m | m.sequence.id "
                "= sequence))"
            ),
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.AssignmentNoLongerOpen,
            (
                "Her assignment on the sequence was replaced, cancelled or handed back from "
                "another computer, or its batch was cancelled, while she worked (UC-02 E4, UC-02 "
                "E9, UC-02 E13)."
            ),
            ocl="openAssignment->isEmpty() IMPLIES raise AssignmentNoLongerOpen",
        ),
        Clause.postcondition(
            "Q1",
            (
                "The tracks that she drew on the sequence no longer exist; the detector's tracks "
                "and every proposal stay recorded."
            ),
            ocl="drawn_track^destroy()",
            guard="for each track of origin drawn that she created",
        ),
    ),
)

TestContract = CONTRACT.tests()
