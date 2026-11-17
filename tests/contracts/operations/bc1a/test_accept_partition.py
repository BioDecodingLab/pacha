"""The contract tests of accept_partition, an operation of Annotation.

The operation creates the batches of the accepted proposal, annotation or review, puts their
sequences or doubtful fields in them and ends the coordinator's lock. The generator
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
    operation="accept_partition",
    query=False,
    definitions=(
        Definition(
            "a_lock",
            ocl="partitionLocks[lock]",
            reads="own store, partition lock (strike S12)",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-06 pre).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            (
                "A partition lock with this identifier exists and the coordinator holds it (UC-06 "
                "main.3)."
            ),
            ocl="partitionLocks[lock]->notEmpty() and partitionLocks[lock].holder = coordinator",
            param="lock",
        ),
        Clause.precondition(
            "P3",
            (
                "Every survey, camera, sequence, doubtful field and field that the proposed "
                "batches name exists (UC-06 main.3, UC-06 main.2)."
            ),
            ocl="batches->forAll(p | p.fields->forAll(f | fields[f]->notEmpty()))",
            param="batches",
        ),
        Clause.exception(
            "X1",
            errors.PartitionLockLapsed,
            "Her lock no longer holds when she accepts (UC-06 E6).",
            ocl=(
                "partitionLocks[lock]->isEmpty() or partitionLocks[lock].holder <> coordinator "
                "IMPLIES raise PartitionLockLapsed"
            ),
        ),
        Clause.postcondition(
            "Q1",
            "A new annotation batch exists.",
            ocl="new_batch.new_instance_of(AnnotationBatch)",
            guard="for each proposed batch p of the accepted proposal that is an annotation batch",
        ),
        Clause.postcondition(
            "Q2",
            "The batch gets its readable code, such as ST25-1002-7f3a.",
            ocl="new_batch^set_code(BatchCode.generate(p))",
            guard="for each proposed batch p of the accepted proposal",
        ),
        Clause.postcondition(
            "Q3",
            "The batch asks each field of the proposal.",
            ocl="new_batch^add_askedFields(f)",
            guard="for each proposed batch p of the accepted proposal and for each field it asks",
        ),
        Clause.postcondition(
            "Q4",
            "The batch is blind when she marked it so (UC-06 V7).",
            ocl="new_batch^set_blind(p.blind)",
            guard="for each proposed batch p of the accepted proposal marked blind",
        ),
        Clause.postcondition(
            "Q5",
            "The batch keeps the difficulty she set over the estimate.",
            ocl="new_batch^set_difficultyOverride(p.difficulty)",
            guard=(
                "for each proposed batch p of the accepted proposal whose difficulty she overrode "
                "(UC-06 V1.1)"
            ),
        ),
        Clause.postcondition(
            "Q6",
            "A new membership exists.",
            ocl="new_member.new_instance_of(BatchMembership)",
            guard=(
                "for each proposed batch p of the accepted proposal and for each sequence it holds"
            ),
        ),
        Clause.postcondition(
            "Q7",
            "The membership belongs to the new batch.",
            ocl="new_member^add_batch(new_batch)",
            guard=(
                "for each proposed batch p of the accepted proposal and for each sequence it holds"
            ),
        ),
        Clause.postcondition(
            "Q8",
            "The membership names its sequence.",
            ocl="new_member^add_sequence(s)",
            guard=(
                "for each proposed batch p of the accepted proposal and for each sequence it holds"
            ),
        ),
        Clause.postcondition(
            "Q9",
            "The membership starts now.",
            ocl="new_member^set_period(Interval(TrustedClock.now(), None))",
            guard=(
                "for each proposed batch p of the accepted proposal and for each sequence it holds"
            ),
        ),
        Clause.postcondition(
            "Q10",
            "A batch cut from a prioritised set keeps the rank of each sequence (UC-06 V3.2).",
            ocl="new_member^set_rank(p.rankOf(s))",
            guard="for each proposed batch p of the accepted proposal cut from a prioritised set",
        ),
        Clause.postcondition(
            "Q11",
            "A new review batch exists.",
            ocl="new_review.new_instance_of(ReviewBatch)",
            guard="for each proposed batch p of the accepted proposal that is a review batch",
        ),
        Clause.postcondition(
            "Q12",
            "The batch gets its readable code.",
            ocl="new_review^set_code(BatchCode.generate(p))",
            guard="for each proposed batch p of the accepted proposal that is a review batch",
        ),
        Clause.postcondition(
            "Q13",
            "The review batch holds each doubtful field of the proposal.",
            ocl="new_review^add_fields(a_doubt)",
            guard=(
                "for each proposed batch p of the accepted proposal that is a review batch, for "
                "each doubtful field"
            ),
        ),
        Clause.postcondition(
            "Q14",
            "A held field exists for each doubtful field.",
            ocl="new_held.new_instance_of(HeldField)",
            guard=(
                "for each proposed batch p of the accepted proposal that is a review batch, for "
                "each doubtful field"
            ),
        ),
        Clause.postcondition(
            "Q15",
            "The holding starts now.",
            ocl="new_held^set_period(Interval(TrustedClock.now(), None))",
            guard=(
                "for each proposed batch p of the accepted proposal that is a review batch, for "
                "each doubtful field"
            ),
        ),
        Clause.postcondition(
            "Q16",
            "Her lock ends once the batches exist (UC-06 main.4).",
            ocl="a_lock^destroy()",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
