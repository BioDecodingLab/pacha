"""The contract tests of accept_proposals, an operation of Annotation.

The operation records that the annotator accepts the models' proposals for the sequence as her own
answers. The generator tools/contract_tests wrote this file from the operation's design contract, so
a change of the contract reaches the file only through the generator; a coder's pull request never
changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation import errors
from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="accept_proposals",
    query=False,
    definitions=(
        Definition(
            "a_sequence",
            ocl="sequences[sequence]",
            reads=(
                "own store; tracks and fields of the sequence belong to Annotation "
                "(Sequence.tracks, Sequence.fields)"
            ),
        ),
        Definition(
            "openAssignment",
            ocl=(
                "assignments[annotator]->select(a | (a.state = #Issued or a.state = #BeingWorked) "
                "and a.batch.memberships->exists(m | m.sequence.id = sequence))->any(true)"
            ),
            reads="own store",
        ),
        Definition(
            "a_proposal",
            ocl=(
                "a_sequence.fields.observations->select(o | o.oclIsKindOf(Proposal))->select(p | "
                "acceptance.matches(p))"
            ),
            reads="own store, FieldOfASequence.observations",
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
            "A sequence with this identifier exists, read through the Media view (UC-02 V5.3).",
            ocl="MediaView[sequence]->notEmpty()",
            param="sequence",
        ),
        Clause.precondition(
            "P3",
            (
                "Every track, field and model that the acceptance names exists, and each proposal "
                "it takes was made on its own field of the sequence (UC-02 V5.3, UC-02 E6.2, "
                "I-64)."
            ),
            ocl=(
                "acceptance.track->isEmpty() or a_sequence.tracks->exists(k | k.id = "
                "acceptance.track)"
            ),
            param="acceptance",
        ),
        Clause.precondition(
            "P4",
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
            "A new answer exists.",
            ocl="new_answer.new_instance_of(Answer)",
            guard="for each proposal the acceptance takes (UC-02 V5.3)",
        ),
        Clause.postcondition(
            "Q2",
            "She is the person who classified.",
            ocl="new_answer^add_classifiedBy(annotator)",
            guard=None,
        ),
        Clause.postcondition(
            "Q3",
            "The answer is for the field of the sequence that the proposal was made on.",
            ocl="new_answer^add_fieldOfASequence(a_proposal.fieldOfASequence)",
            guard=None,
        ),
        Clause.postcondition(
            "Q4",
            "The answer names the assignment it came through (I-19).",
            ocl="new_answer^add_assignment(openAssignment)",
            guard=None,
        ),
        Clause.postcondition(
            "Q5",
            "The answer records when it was made.",
            ocl="new_answer^set_classificationTimestamp(TrustedClock.now())",
            guard=None,
        ),
        Clause.postcondition(
            "Q6",
            "The answer accepts that proposal; an accepted value is her own answer (UC-02 V5.4).",
            ocl="new_answer^add_acceptedProposals(a_proposal)",
            guard=None,
        ),
        Clause.postcondition(
            "Q7",
            "The answer names the value of the proposal (I-64).",
            ocl="new_answer^add_values(a_proposal.values)",
            guard="the proposal names a value of a list field",
        ),
    ),
)

TestContract = CONTRACT.tests()
