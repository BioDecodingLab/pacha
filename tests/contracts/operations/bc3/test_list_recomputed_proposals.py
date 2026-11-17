"""The contract tests of list_recomputed_proposals, an operation of Models.

The operation lists the proposals that the detector made again for the sequence at her request, each
with the threshold and the input that produced it. The generator tools/contract_tests wrote this
file from the operation's design contract, so a change of the contract reaches the file only through
the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="list_recomputed_proposals",
    query=True,
    definitions=(
        Definition(
            "recomputes",
            ocl=(
                "inferenceRuns[annotator]->select(r | not r.usesUsualSettings and "
                "r.coveredSequences->includes(sequence))"
            ),
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists (UC-02 pre).",
            ocl="PeopleView[annotator]->notEmpty()",
            param="annotator",
        ),
        Clause.precondition(
            "P2",
            "A sequence with this identifier exists (UC-02 V16.2).",
            ocl="SequenceView[sequence]->notEmpty()",
            param="sequence",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: proposal, "
                "detection_threshold, input."
            ),
            ocl=(
                "recomputes->collect(r | r.observations->collect(o | Tuple{proposal = "
                "o.asTrackProposalView(), detection_threshold = "
                "r.modelUse[r.detector].detectionThreshold, input = if r.usesBrighterCopy then "
                "#BrighterCopy else #AsTaken endif}))->flatten()"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
