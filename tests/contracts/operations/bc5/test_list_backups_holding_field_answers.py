"""The contract tests of list_backups_holding_field_answers, an operation of MediaService.

The operation lists the backup places that still hold the blanked answers of the field. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="list_backups_holding_field_answers",
    query=True,
    definitions=(
        Definition(
            "blankedAt",
            ocl="BlankingView.blankedAt(field)",
            reads="BC2 view",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-43 pre, "
                "UC-43 E8.2, D-953)."
            ),
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->includes(#Coordinator)"
            ),
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            (
                "An observation field with this identifier exists and a coordinator blanked its "
                "answers (UC-43 E8.3)."
            ),
            ocl="BlankingView.blankedAt(field)->notEmpty()",
            param="field",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: name.",
            ocl=(
                "backupPlaces->select(p | p.lastRunAt->isEmpty() or p.lastRunAt < "
                "blankedAt)->collect(p | p.name)"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
