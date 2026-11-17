"""The contract tests of reassign_assignment, an operation of Annotation.

The operation closes the assignment as Reassigned and issues a new one to the person named,
discarding the answers on the named fields. The generator tools/contract_tests wrote this file from
the operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation import errors
from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="reassign_assignment",
    query=False,
    definitions=(
        Definition(
            "a_assignment",
            ocl="assignments[assignment]",
            reads="own store",
        ),
        Definition(
            "a_batch",
            ocl="a_assignment.batch",
            reads="own store, Batch.assignments",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-07 pre).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "An assignment with this identifier exists in Annotation's store (UC-07 V1.1).",
            ocl="assignments[assignment]->notEmpty()",
            param="assignment",
        ),
        Clause.precondition(
            "P3",
            "A person with this identifier exists in the organisation (UC-07 V1.1).",
            ocl="PeopleView[new_holder]->notEmpty()",
            param="new_holder",
        ),
        Clause.precondition(
            "P4",
            "Every field named exists and the batch asks it (UC-07 V1.1).",
            ocl=(
                "discarded_fields->forAll(f | a_assignment.batch.askedFields->exists(g | g.id = f))"
            ),
            param="discarded_fields",
        ),
        Clause.precondition(
            "P5",
            "The assignment is Issued or Being worked (UC-07 V1.1).",
            ocl="a_assignment.state = #Issued or a_assignment.state = #BeingWorked",
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.PersonMayNotHoldBatch,
            (
                "The person named is inactive, lacks the role the batch needs, her access as a "
                "specialist ended, or she may not see a field the batch asks (UC-07 E2, UC-07 "
                "V1.1)."
            ),
            ocl=(
                "PeopleView[new_holder].status = #Inactive or not "
                "PeopleView[new_holder].rolesInForce->includes(a_batch.neededRole()) or "
                "a_batch.asksFieldHiddenFrom(new_holder) IMPLIES raise PersonMayNotHoldBatch"
            ),
        ),
        Clause.exception(
            "X2",
            errors.PersonAlreadyHoldsBatch,
            "The person named already holds the batch (UC-07 E3, UC-07 V1.1).",
            ocl=(
                "a_batch.assignments->exists(a | a.holder.id = new_holder and (a.state = #Issued "
                "or a.state = #BeingWorked)) IMPLIES raise PersonAlreadyHoldsBatch"
            ),
        ),
        Clause.exception(
            "X3",
            errors.PersonHasNothingLeftInBatch,
            (
                "The person named has a counted answer on every field still open in the batch "
                "(UC-07 E6, UC-07 V1.1)."
            ),
            ocl=(
                "a_batch.fieldsStillOpen()->forAll(g | g.answers->exists(o | o.classifiedBy.id = "
                "new_holder and o.counted)) IMPLIES raise PersonHasNothingLeftInBatch"
            ),
        ),
        Clause.exception(
            "X4",
            errors.TooManyPeopleForBatch,
            (
                "The people named would be more than the consensus rule needs on a sequence if "
                "everyone agrees (UC-07 E7, UC-07 V1.1)."
            ),
            ocl=(
                "a_batch.peopleAfter(new_holder) > a_batch.mostPeopleNeeded() IMPLIES raise "
                "TooManyPeopleForBatch"
            ),
        ),
        Clause.postcondition(
            "Q1",
            "A new reassignment exists.",
            ocl="new_closing.new_instance_of(Reassignment)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The reassignment closes her assignment.",
            ocl="new_closing^add_assignment(a_assignment)",
            guard=None,
        ),
        Clause.postcondition(
            "Q3",
            "The reassignment records when it closed the assignment.",
            ocl="new_closing^set_closedAt(TrustedClock.now())",
            guard=None,
        ),
        Clause.postcondition(
            "Q4",
            "The reassignment carries her reason.",
            ocl="new_closing^set_reason(reason)",
            guard=None,
        ),
        Clause.postcondition(
            "Q5",
            "A new batch assignment exists.",
            ocl="new_assignment.new_instance_of(BatchAssignment)",
            guard="for the new assignment",
        ),
        Clause.postcondition(
            "Q6",
            "The batch holds the new assignment.",
            ocl="a_batch^add_assignments(new_assignment)",
            guard="for the new assignment",
        ),
        Clause.postcondition(
            "Q7",
            "The person named works the assignment.",
            ocl="new_assignment^add_holder(new_holder)",
            guard="for the new assignment",
        ),
        Clause.postcondition(
            "Q8",
            "The coordinator issued it.",
            ocl="new_assignment^add_assignedBy(coordinator)",
            guard="for the new assignment",
        ),
        Clause.postcondition(
            "Q9",
            "The assignment records when it was issued.",
            ocl="new_assignment^set_issuedAt(TrustedClock.now())",
            guard="for the new assignment",
        ),
        Clause.postcondition(
            "Q10",
            "The reassignment names the new assignment that replaces hers.",
            ocl="new_closing^add_replacement(new_assignment)",
            guard=None,
        ),
        Clause.postcondition(
            "Q11",
            "A new discard exists.",
            ocl="new_discard.new_instance_of(Discard)",
            guard="she discards answers of some fields (discarded_fields is not empty)",
        ),
        Clause.postcondition(
            "Q12",
            "The discard names each answer of the assignment on the fields she discards.",
            ocl="new_discard^add_discardedAnswers(o)",
            guard=(
                "she discards answers of some fields (discarded_fields is not empty), for each "
                "such answer"
            ),
        ),
        Clause.postcondition(
            "Q13",
            "The discard records when it was made.",
            ocl="new_discard^set_discardedAt(TrustedClock.now())",
            guard="she discards answers of some fields (discarded_fields is not empty)",
        ),
        Clause.postcondition(
            "Q14",
            "The discard carries her reason.",
            ocl="new_discard^set_reason(reason)",
            guard="she discards answers of some fields (discarded_fields is not empty)",
        ),
    ),
)

TestContract = CONTRACT.tests()
