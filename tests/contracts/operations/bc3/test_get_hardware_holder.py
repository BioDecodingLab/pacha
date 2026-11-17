"""The contract tests of get_hardware_holder, an operation of Models.

The operation returns the task that holds the hardware of this computer: a training run, an
evaluation or an inference run. The generator tools/contract_tests wrote this file from the
operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="get_hardware_holder",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists (UC-29 pre).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: task_kind, task, ends_about.",
            ocl="TaskView.holderOfHardware()",
        ),
    ),
)

TestContract = CONTRACT.tests()
