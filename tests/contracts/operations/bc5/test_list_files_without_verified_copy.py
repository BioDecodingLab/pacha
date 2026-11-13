"""The contract tests of list_files_without_verified_copy, an operation of MediaService.

The operation lists the media of the deployment that have no verified copy. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=MediaService,
    operation="list_files_without_verified_copy",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-15 pre, "
                "QA-5, D-392)."
            ),
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->includes(#Coordinator)"
            ),
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "A deployment with this identifier exists (UC-15 E8.1).",
            ocl="DeploymentView[deployment]->notEmpty()",
            param="deployment",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: file_name, card, deployment.",
            ocl=(
                "allMedia->select(m | m.deployment = deployment and not m.verifiedCopy->exists(c | "
                "c.countsAsVerified))->collect(m | Tuple{file_name = m.fileName, card = "
                "m.card.label, deployment = m.deployment})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
