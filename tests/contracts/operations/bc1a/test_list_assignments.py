"""The contract tests of list_assignments, an operation of Annotation.

The operation lists the assignments that match the filter, read by batch or by person. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="list_assignments",
    query=True,
    definitions=(
        Definition(
            "matching",
            ocl=(
                "assignments->select(a | (filter.batch->isEmpty() or a.batch.id = filter.batch) "
                "and (filter.person->isEmpty() or a.holder.id = filter.person) and "
                "(filter.state->isEmpty() or a.state = filter.state) and (filter.period->isEmpty() "
                "or filter.period.includes(a.stateReachedAt())))"
            ),
            reads="own store, Batch.assignments, Assignment.holder",
        ),
        Definition(
            "noticeDays",
            ocl="Organisation.assignmentIdleDays",
            reads="the organisation's settings (Organisation.assignmentIdleDays, 14 by default)",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-42 main.1).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "When the filter names a batch or a person, each exists (UC-42 main.1).",
            ocl=(
                "(filter.batch->isEmpty() or batches[filter.batch]->notEmpty()) and "
                "(filter.person->isEmpty() or PeopleView[filter.person]->notEmpty())"
            ),
            param="filter",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: batch, person, kind, "
                "state, progress, issued_by, issued_on, last_answer_on, past_notice, time_left, "
                "escalated_from."
            ),
            ocl=(
                "matching->sortedBy(a | if filter.read_by = #Person then a.holder.id else "
                "a.batchCode() endif)->collect(a | a.row(noticeDays))"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
