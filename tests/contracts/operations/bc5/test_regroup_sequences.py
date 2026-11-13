"""The contract tests of regroup_sequences, an operation of MediaService.

The coordinator groups the media of an imported card into sequences again with a new grouping
interval, before anyone answers them. The generator tools/contract_tests wrote this file from the
operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media import errors
from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="regroup_sequences",
    query=False,
    definitions=(
        Definition(
            "a_card",
            ocl="cards[card]",
            reads="own store",
        ),
        Definition(
            "a_new_group",
            ocl="groupByInterval(a_card.media, grouping_interval)",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-14 pre, "
                "QA-5, D-392)."
            ),
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->includes(#Coordinator)"
            ),
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "A card with this identifier exists (UC-14 V8.1).",
            ocl="a_card->notEmpty()",
            param="card",
        ),
        Clause.precondition(
            "P3",
            (
                "The grouping interval is more than 0 seconds; it has no upper bound (UC-14 E9, "
                "UC-14 E9.1)."
            ),
            ocl="grouping_interval > 0",
            param=None,
        ),
        Clause.precondition(
            "P4",
            (
                "The card was not imported as time-lapse photos, which are one sequence each and "
                "never regroup (UC-14 V8.title, UC-14 V4.2)."
            ),
            ocl="a_card.media->forAll(m | m.captureMethod = #activityDetection)",
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.SequencesBlockRegroup,
            (
                "Some sequence of the card carries answers or sits in an open batch (UC-14 E12, "
                "UC-14 E12.1)."
            ),
            ocl=(
                "a_card.sequences->exists(s | ObservationView.answersOf(s)->notEmpty() or "
                "BatchView.openBatchesHolding(s)->notEmpty()) IMPLIES raise SequencesBlockRegroup"
            ),
        ),
        Clause.postcondition(
            "Q1",
            "The card records the new interval it used.",
            ocl="a_card^set_groupingInterval(grouping_interval)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "A new sequence exists for each group of the new grouping.",
            ocl="new_sequence.new_instance_of(Sequence)",
            guard="for each group g of a_new_group",
        ),
        Clause.postcondition(
            "Q3",
            "Each medium joins the sequence of its group.",
            ocl="m^replace_sequence(new_sequence)",
            guard="for each m of g",
        ),
        Clause.postcondition(
            "Q4",
            "Each old sequence ends as a record of removal once it holds no medium (D-228).",
            ocl="old_sequence^destroy()",
            guard="old_sequence.media->isEmpty()",
        ),
    ),
)

TestContract = CONTRACT.tests()
