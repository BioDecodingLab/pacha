"""The contract tests of list_correction_groups, an operation of Models.

The operation lists the corrections of the model grouped by survey or by deployment, each with its
proposals, corrections and correction rate. The generator tools/contract_tests wrote this file from
the operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="list_correction_groups",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the ML practitioner role (UC-34 pre).",
            ocl=(
                "PeopleView[ml_practitioner]->notEmpty() and "
                "PeopleView[ml_practitioner].rolesInForce->exists(r | r = #MLPractitioner)"
            ),
            param="ml_practitioner",
        ),
        Clause.precondition(
            "P2",
            "A model with this identifier exists (UC-34 V2.1).",
            ocl="models[model]->notEmpty()",
            param="model",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: grouping, survey, "
                "deployment, code, proposals, corrections, correction_rate."
            ),
            ocl=(
                "groupsOf(model, period, grouping)->collect(g | Tuple{grouping = grouping, survey "
                "= g.survey, deployment = g.deployment, code = g.code, proposals = g.proposals, "
                "corrections = g.corrections, correction_rate = g.corrections / g.proposals})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
