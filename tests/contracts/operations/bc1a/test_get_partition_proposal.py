"""The contract tests of get_partition_proposal, an operation of Annotation.

The operation returns the batches that the partition would create for the scope and the request. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_partition_proposal",
    query=True,
    definitions=(
        Definition(
            "plan",
            ocl="planPartition(request)",
            reads="own store and views",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-06 main.2).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            (
                "A partition lock with this identifier exists and the coordinator holds it (UC-06 "
                "main.2)."
            ),
            ocl="partitionLocks[lock]->notEmpty() and partitionLocks[lock].holder = coordinator",
            param="lock",
        ),
        Clause.precondition(
            "P3",
            (
                "Every survey, station, deployment, camera, field and set that the request names "
                "exists (UC-06 main.2)."
            ),
            ocl="request.fields->forAll(f | fields[f]->notEmpty())",
            param="request",
        ),
        Clause.precondition(
            "P4",
            (
                "The proposal leaves out the sequences that open annotation batches hold and those "
                "whose medium is unverified or unreadable (UC-06 E2, UC-06 E5)."
            ),
            ocl=(
                "plan.batches->forAll(p | p.sequences->forAll(s | not heldByOpenBatch(s) and "
                "mediaVerified(s)))"
            ),
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: batches, "
                "sequences_entering, left_out, model_unproven."
            ),
            ocl=(
                "Tuple{batches = plan.batches, sequences_entering = plan.sequences_entering, "
                "left_out = plan.left_out, model_unproven = plan.model_unproven}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
