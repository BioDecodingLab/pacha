"""The contract tests of get_preparation_progress, an operation of MediaService.

The operation returns how far this computer has got in preparing the media of the sequence. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=MediaService,
    operation="get_preparation_progress",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-02 pre).",
            ocl="PeopleView[annotator]->notEmpty()",
            param="annotator",
        ),
        Clause.precondition(
            "P2",
            "A sequence with this identifier exists (UC-02 E7.1).",
            ocl="sequences[sequence]->notEmpty()",
            param="sequence",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: stages, stages_left.",
            ocl=(
                "Tuple{stages = InferenceRunView.stagesOf(sequence)->collect(g | Tuple{stage = "
                "g.stage, usual_duration = g.usual_duration, done = g.done}), stages_left = "
                "InferenceRunView.stagesOf(sequence)->reject(g | g.done)->size()}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
