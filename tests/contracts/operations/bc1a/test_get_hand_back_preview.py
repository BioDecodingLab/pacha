"""The contract tests of get_hand_back_preview, an operation of Annotation.

The operation returns what the hand-back does to the assignment and to the sequences answered so
far. The generator tools/contract_tests wrote this file from the operation's design contract, so a
change of the contract reaches the file only through the generator; a coder's pull request never
changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation import errors
from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_hand_back_preview",
    query=True,
    definitions=(
        Definition(
            "a_assignment",
            ocl="assignments[assignment]",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-05 pre).",
            ocl="PeopleView[holder]->notEmpty()",
            param="holder",
        ),
        Clause.precondition(
            "P2",
            "An assignment with this identifier exists in Annotation's store (UC-05 main.1).",
            ocl="assignments[assignment]->notEmpty()",
            param="assignment",
        ),
        Clause.precondition(
            "P3",
            "She holds the assignment (UC-05 pre).",
            ocl="a_assignment.holder.id = holder",
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.AssignmentAlreadyComplete,
            "The assignment is already Complete (UC-05 E1).",
            ocl="a_assignment.state = #Complete IMPLIES raise AssignmentAlreadyComplete",
        ),
        Clause.exception(
            "X2",
            errors.AssignmentNoLongerOpen,
            (
                "Her assignment is Reassigned, Handed back or Cancelled, or its batch is Cancelled "
                "(UC-05 E2)."
            ),
            ocl=(
                "a_assignment.state = #Reassigned or a_assignment.state = #HandedBack or "
                "a_assignment.state = #Cancelled or a_assignment.batch.state = #Cancelled IMPLIES "
                "raise AssignmentNoLongerOpen"
            ),
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: answered, open_sequence, "
                "set_aside, open_field, set_aside_fields, outbox_warning, reasons."
            ),
            ocl=(
                "Tuple{answered = a_assignment.batch.sequencesAnsweredBy(holder)->size(), "
                "open_sequence = LocalWorkStore.openSequence(assignment), set_aside = "
                "LocalWorkStore.setAside(assignment), open_field = "
                "LocalWorkStore.openField(assignment), set_aside_fields = "
                "LocalWorkStore.setAsideFields(assignment), outbox_warning = "
                "a_assignment.answers->exists(o | o.arrivedAt->isEmpty()), reasons = "
                "a_assignment.offeredReasons()}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
