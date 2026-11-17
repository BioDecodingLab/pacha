"""The contract tests of get_adjusted_proposal, an operation of Annotation.

The operation returns the proposal after the coordinator moves, merges or splits batches in it. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Annotation,
    operation="get_adjusted_proposal",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-06 V1.1).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "Every survey, camera, sequence and field that the proposal names exists (UC-06 V1.1).",
            ocl="proposal.batches->forAll(p | p.fields->forAll(f | fields[f]->notEmpty()))",
            param="proposal",
        ),
        Clause.precondition(
            "P3",
            (
                "Every batch key and sequence that the adjustment names is in the proposal (UC-06 "
                "V1.1)."
            ),
            ocl="adjustment.batches->forAll(k | proposal.batches->exists(p | p.key = k))",
            param="adjustment",
        ),
        Clause.precondition(
            "P4",
            (
                "Two batches merge, and sequences move between two batches, only when they ask the "
                "same fields and are both blind or both not (UC-06 V1.1)."
            ),
            ocl="adjustment.kind = #merge implies sameFieldsAndBlindness(adjustment.batches)",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: batches, "
                "sequences_entering, left_out, model_unproven."
            ),
            ocl="proposal.adjustedBy(adjustment)",
        ),
    ),
)

TestContract = CONTRACT.tests()
