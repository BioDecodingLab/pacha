"""The contract tests of assign_batch, an operation of Annotation.

The operation creates an assignment for each person named on a batch. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation import errors
from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="assign_batch",
    query=False,
    definitions=(
        Definition(
            "a_batch",
            ocl="batches[n.batch]",
            reads="own store",
        ),
        Definition(
            "named",
            ocl="n.people",
            reads="the request",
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
            "Every batch and every person that the namings name exists (UC-07 main.3, UC-07 V3.3).",
            ocl=(
                "namings->forAll(n | batches[n.batch]->notEmpty() and n.people->forAll(p | "
                "PeopleView[p.person]->notEmpty()))"
            ),
            param="namings",
        ),
        Clause.exception(
            "X1",
            errors.PersonMayNotHoldBatch,
            (
                "The person named is inactive, lacks the role the batch needs, her access as a "
                "specialist ended, or she may not see a field the batch asks (UC-07 E2, UC-07 "
                "V3.3)."
            ),
            ocl=(
                "PeopleView[named.person].status = #Inactive or not "
                "PeopleView[named.person].rolesInForce->includes(a_batch.neededRole()) or "
                "a_batch.asksFieldHiddenFrom(named.person) IMPLIES raise PersonMayNotHoldBatch"
            ),
        ),
        Clause.exception(
            "X2",
            errors.PersonAlreadyHoldsBatch,
            "The person named already holds the batch (UC-07 E3, UC-07 V3.3).",
            ocl=(
                "a_batch.assignments->exists(a | a.holder.id = named.person and (a.state = #Issued "
                "or a.state = #BeingWorked)) IMPLIES raise PersonAlreadyHoldsBatch"
            ),
        ),
        Clause.exception(
            "X3",
            errors.BatchNoLongerOnOffer,
            (
                "A selected batch is Cancelled or Deleted, was changed, or a coordinator is "
                "changing it (UC-07 E5, UC-06 V2, UC-06 V6, UC-06 V9)."
            ),
            ocl=(
                "a_batch.state = #Cancelled or a_batch.state = #Deleted or "
                "partitionLocks->exists(covers(a_batch)) IMPLIES raise BatchNoLongerOnOffer"
            ),
        ),
        Clause.exception(
            "X4",
            errors.PersonHasNothingLeftInBatch,
            (
                "The person named has a counted answer on every field still open in the batch "
                "(UC-07 E6, UC-07 V3.3)."
            ),
            ocl=(
                "a_batch.fieldsStillOpen()->forAll(g | g.answers->exists(o | o.classifiedBy.id = "
                "named.person and o.counted)) IMPLIES raise PersonHasNothingLeftInBatch"
            ),
        ),
        Clause.exception(
            "X5",
            errors.TooManyPeopleForBatch,
            (
                "The people named would be more than the consensus rule needs on a sequence if "
                "everyone agrees (UC-07 E7, UC-07 V3.3)."
            ),
            ocl=(
                "a_batch.peopleAfter(named.person) > a_batch.mostPeopleNeeded() IMPLIES raise "
                "TooManyPeopleForBatch"
            ),
        ),
        Clause.postcondition(
            "Q1",
            "A new batch assignment exists.",
            ocl="new_assignment.new_instance_of(BatchAssignment)",
            guard="for each person named on each batch (UC-07 main.3)",
        ),
        Clause.postcondition(
            "Q2",
            "The batch holds the new assignment.",
            ocl="a_batch^add_assignments(new_assignment)",
            guard="for each person named on each batch (UC-07 main.3)",
        ),
        Clause.postcondition(
            "Q3",
            "The person named works the assignment.",
            ocl="new_assignment^add_holder(named.person)",
            guard="for each person named on each batch (UC-07 main.3)",
        ),
        Clause.postcondition(
            "Q4",
            "The coordinator issued it.",
            ocl="new_assignment^add_assignedBy(coordinator)",
            guard="for each person named on each batch (UC-07 main.3)",
        ),
        Clause.postcondition(
            "Q5",
            "The assignment records when it was issued.",
            ocl="new_assignment^set_issuedAt(TrustedClock.now())",
            guard="for each person named on each batch (UC-07 main.3)",
        ),
        Clause.postcondition(
            "Q6",
            "A specialist's assignment carries her time limit.",
            ocl="new_assignment^set_timeLimit(named.time_limit)",
            guard=(
                "for each person named on each batch (UC-07 main.3) and the person is a specialist "
                "with a time limit (UC-07 V3.1)"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
