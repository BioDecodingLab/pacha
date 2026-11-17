"""The contract tests of get_open_assignment, an operation of Annotation.

The operation returns the unfinished assignment of the given kind that the person holds, if any. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_open_assignment",
    query=True,
    definitions=(
        Definition(
            "open_ones",
            ocl=(
                "assignments[holder]->select(kind = kind and (state = #Issued or state = "
                "#BeingWorked))"
            ),
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-01 pre).",
            ocl="PeopleView[holder]->notEmpty()",
            param="holder",
        ),
        Clause.precondition(
            "P2",
            (
                "The kind is annotation or review, so every assignment it selects is a batch "
                "assignment with a batch (UC-01 main.4, UC-01 V1.4, UC-01 E1.1, UC-01 E9.2, the "
                "catalog's AssignmentSummary.batch)."
            ),
            ocl="kind = #annotation or kind = #review",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: assignment, batch, code, "
                "kind, state, sequences_left, media_size, holder, sequence_count."
            ),
            ocl=(
                "if open_ones->isEmpty() then None else open_ones->any(true)->collect(a | "
                "Tuple{assignment = a.id, batch = a.batch.id, code = a.batch.code, kind = a.kind, "
                "state = a.state, sequences_left = a.batch.countSequencesLeft(holder), media_size "
                "= MediaView.totalSize(a.batch), holder = holder, sequence_count = "
                "a.batch.countSequences()}) endif"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
