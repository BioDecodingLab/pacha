"""The contract tests of get_media_move_warning, an operation of MediaService.

The operation returns what moving the media would change in answers and batches. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="get_media_move_warning",
    query=True,
    definitions=(
        Definition(
            "moved_sequences",
            ocl="media->collect(m | allMedia[m].sequence)->asSet()",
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
            "Every medium named exists (UC-14 V12.1, UC-14 V3.1).",
            ocl="media->forAll(m | allMedia[m]->notEmpty())",
            param="media",
        ),
        Clause.precondition(
            "P3",
            "A deployment with this identifier exists (UC-14 V3.1).",
            ocl="DeploymentView[deployment]->notEmpty()",
            param="deployment",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: sequences_with_answers, "
                "sequences_in_open_batches."
            ),
            ocl=(
                "Tuple{sequences_with_answers = moved_sequences->select(s | "
                "ObservationView.answersOf(s)->notEmpty())->size(), sequences_in_open_batches = "
                "moved_sequences->select(s | BatchView.openBatchesHolding(s)->notEmpty())->size()}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
