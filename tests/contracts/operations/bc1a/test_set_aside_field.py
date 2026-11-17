"""The contract tests of set_aside_field, an operation of Annotation.

The operation puts a field aside for later and keeps the work done on it on her computer. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation import errors
from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="set_aside_field",
    query=False,
    definitions=(
        Definition(
            "a_field",
            ocl="fields[field_of_a_sequence]",
            reads="own store",
        ),
        Definition(
            "a_person",
            ocl="PeopleView[member]",
            reads="BC2 view",
        ),
        Definition(
            "her_hold",
            ocl=(
                "assignments[member]->select(a | a.holds(a_field) and (a.state = #Issued or "
                "a.state = #BeingWorked))"
            ),
            reads="own store, Assignment.holder, ReviewBatch.fields, Escalation.escalatedFields",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-16 pre, UC-48 pre).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.precondition(
            "P2",
            (
                "A field of a sequence with this identifier exists in Annotation's store (UC-16 "
                "V5.1, UC-48 V5.1)."
            ),
            ocl="fields[field_of_a_sequence]->notEmpty()",
            param="field_of_a_sequence",
        ),
        Clause.precondition(
            "P3",
            (
                "Every track, box and value that the unsaved work names exists, and every track "
                "belongs to the field's sequence (UC-16 V5.1)."
            ),
            ocl=(
                "work.tracks->forAll(t | t.track->isEmpty() or a_field.sequence.tracks->exists(k | "
                "k.id = t.track))"
            ),
            param="work",
        ),
        Clause.precondition(
            "P4",
            (
                "She holds the field through an assignment of hers: a review batch or an "
                "escalation (UC-16 pre, UC-16 V5.1)."
            ),
            ocl="assignments[member]->exists(a | a.holds(a_field))",
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.AssignmentNoLongerOpen,
            (
                "The review batch or the escalation that held the field for her was closed while "
                "she worked (UC-16 E8)."
            ),
            ocl="her_hold->isEmpty() IMPLIES raise AssignmentNoLongerOpen",
        ),
        Clause.postcondition(
            "Q1",
            "The assignment records when she first worked it.",
            ocl="her_hold^set_openedAt(TrustedClock.now())",
            guard="her_hold.openedAt is empty",
        ),
    ),
)

TestContract = CONTRACT.tests()
