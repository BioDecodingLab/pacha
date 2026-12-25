"""The contract tests of keep_partial_work, an operation of Annotation.

The operation keeps the reviewer's work so far on the open field on her computer, in place of the
earlier work, so an interruption loses at most her last change. The generator tools/contract_tests
wrote this file from the operation's design contract, so a change of the contract reaches the file
only through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation import errors
from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="keep_partial_work",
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
            "A person with this identifier exists in the organisation (UC-16 pre).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.precondition(
            "P2",
            "A field of a sequence with this identifier exists in Annotation's store (UC-16 E3.1).",
            ocl="fields[field_of_a_sequence]->notEmpty()",
            param="field_of_a_sequence",
        ),
        Clause.precondition(
            "P3",
            (
                "Every track, box and value that the unsaved work names exists, and every track "
                "belongs to the field's sequence (UC-16 E3.1)."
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
                "escalation (UC-16 pre, UC-16 E3.1)."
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
    ),
)

TestContract = CONTRACT.tests()
