"""The contract tests of get_next_doubtful_field, an operation of Annotation.

The operation returns the next doubtful field that waits for the person, with its sequence, media,
place, reasons and her unsaved work on it, and shows nothing of the earlier answers. The generator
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
    operation="get_next_doubtful_field",
    query=True,
    definitions=(
        Definition(
            "held",
            ocl=(
                "assignments[member]->select(a | (a.state = #Issued or a.state = #BeingWorked) and "
                "(assignment->isEmpty() or a.id = assignment))"
            ),
            reads="own store, Assignment.holder",
        ),
        Definition(
            "left_for_her",
            ocl=(
                "held->collect(a | a.heldFields())->select(f | f.queueEntries->exists(e | "
                "e.waiting))->reject(f | f.answeredBy(member) or f.flaggedBy(member) or "
                "f.shownTo(member))->select(f | not local_media_only or "
                "LocalStore.holds(f.sequence))"
            ),
            reads=(
                "own store, ReviewBatch.fields, Escalation.escalatedFields, "
                "FieldOfASequence.queueEntries"
            ),
        ),
        Definition(
            "recovered_fields",
            ocl="LocalWorkStore.leftOpen(member)",
            reads=(
                "the fields on which her computer keeps work that she neither saved nor set aside, "
                "the latest first"
            ),
        ),
        Definition(
            "aside_fields",
            ocl="LocalWorkStore.setAsideFields(member)",
            reads="the fields that she set aside, in her order",
        ),
        Definition(
            "next",
            ocl=(
                "left_for_her->sortedBy(f | Tuple{recovered = recovered_fields->indexOf(f), aside "
                "= aside_fields->indexOf(f), later = not f.escalatedTo(member), lead = "
                "f.lead})->first()"
            ),
            reads=(
                "own store; a recovered field comes first, and a field that she set aside comes "
                "last"
            ),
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
            (
                "When an assignment is given, it exists in Annotation's store and the person holds "
                "it (UC-16 main.1, UC-16 V5.2, UC-16 E1.2, UC-16 E10.2, UC-16 E4.1)."
            ),
            ocl=(
                "assignment->isEmpty() or (assignments[assignment]->notEmpty() and "
                "assignments[assignment].holder.id = member)"
            ),
            param="assignment",
        ),
        Clause.exception(
            "X1",
            errors.AssignmentNoLongerOpen,
            "The assignment passed is closed as Reassigned, Handed back or Cancelled (UC-16 E8).",
            ocl=(
                "assignment->notEmpty() and (assignments[assignment].state = #Reassigned or "
                "assignments[assignment].state = #HandedBack or assignments[assignment].state = "
                "#Cancelled) IMPLIES raise AssignmentNoLongerOpen"
            ),
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: sequence, assignment, "
                "batch, media, place, fields, tracks, position, sequences_left, kept_work, "
                "recovered."
            ),
            ocl=(
                "if next->isEmpty() then None else Tuple{sequence = next.sequence.id, assignment = "
                "next.holdingAssignment(member).id, batch = "
                "next.holdingAssignment(member).batchId(), media = "
                "MediaView.summaries(next.sequence), place = MediaView.place(next.sequence), "
                "fields = left_for_her->select(g | g.sequence = next.sequence)->collect(g | "
                "g.doubtfulField()), tracks = next.sequence.tracks->collect(t | t.summary()), "
                "position = next.positionIn(held), sequences_left = left_for_her->collect(g | "
                "g.sequence.id)->asSet()->excluding(next.sequence.id), kept_work = "
                "LocalWorkStore.workOn(member, next), recovered = "
                "recovered_fields->includes(next)} endif"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
