"""The contract tests of get_continuation_proposal, an operation of Models.

The operation returns the configuration that continues an Interrupted run, or a run cancelled within
the last seven days, with the changes PACHA proposes and the check of it. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="get_continuation_proposal",
    query=True,
    definitions=(
        Definition(
            "old",
            ocl="trainingRuns[continued_from]",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the ML practitioner role (UC-29 pre).",
            ocl=(
                "PeopleView[ml_practitioner]->notEmpty() and "
                "PeopleView[ml_practitioner].rolesInForce->exists(r | r = #MLPractitioner)"
            ),
            param="ml_practitioner",
        ),
        Clause.precondition(
            "P2",
            "A training run with this identifier exists (UC-29 V4.2, UC-29 E1).",
            ocl="trainingRuns[continued_from]->notEmpty()",
            param="continued_from",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: configuration, continues, "
                "check, training_run."
            ),
            ocl=(
                "Tuple{configuration = old.continuationConfiguration(), continues = "
                "continued_from, check = checkOf(old.continuationConfiguration()), training_run = "
                "continued_from}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
