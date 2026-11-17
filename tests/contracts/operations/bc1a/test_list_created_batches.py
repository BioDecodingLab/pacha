"""The contract tests of list_created_batches, an operation of Annotation.

The operation lists the batches that the partition created. The generator tools/contract_tests wrote
this file from the operation's design contract, so a change of the contract reaches the file only
through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="list_created_batches",
    query=True,
    definitions=(
        Definition(
            "createdBatches",
            ocl="batches->select(b | b.createdWith(lock))",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-06 main.4).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            (
                "A partition lock with this identifier exists and the coordinator holds it (UC-06 "
                "main.4)."
            ),
            ocl="partitionLocks[lock]->notEmpty() and partitionLocks[lock].holder = coordinator",
            param="lock",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: batch, code, kind, state, "
                "survey, card_or_station, species_group, cameras, period, sequences, "
                "doubtful_fields, fields, carries_proposals, night_share, difficulty, "
                "difficulty_reasons, priority, progress, share_complete, answers_still_needed, "
                "expected_minutes, holders."
            ),
            ocl="createdBatches->collect(b | b.summarise())",
        ),
    ),
)

TestContract = CONTRACT.tests()
