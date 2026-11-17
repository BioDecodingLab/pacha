"""The contract tests of get_last_batch_size, an operation of Annotation.

The operation returns the batch size the coordinator used last for batches of the kind, or 100 the
first time. The generator tools/contract_tests wrote this file from the operation's design contract,
so a change of the contract reaches the file only through the generator; a coder's pull request
never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_last_batch_size",
    query=True,
    definitions=(
        Definition(
            "lastSize",
            ocl="partitionsBy[coordinator]->select(p | p.kind = kind)->last().batch_size",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-06 main.1).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            (
                "The size she gives next lies between 1 and the size of the scope; this value is "
                "only the size that the screen offers first (UC-06 main.1, UC-06 E4)."
            ),
            ocl="true",
            param=None,
        ),
        Clause.precondition(
            "P3",
            (
                "The scope asked may be locked by another coordinator, and the request may leave "
                "nothing to batch; the screen then shows the refusals of E1 and E3 (UC-06 E1, "
                "UC-06 E3)."
            ),
            ocl="true",
            param=None,
        ),
        Clause.result(
            "The query returns its result.",
            ocl="if lastSize->isEmpty() then 100 else lastSize endif",
        ),
    ),
)

TestContract = CONTRACT.tests()
