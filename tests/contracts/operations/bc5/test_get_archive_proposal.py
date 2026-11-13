"""The contract tests of get_archive_proposal, an operation of MediaService.

The operation returns the deployments that an archive folder would create, with their cards at their
visits. The generator tools/contract_tests wrote this file from the operation's design contract, so
a change of the contract reaches the file only through the generator; a coder's pull request never
changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="get_archive_proposal",
    query=True,
    definitions=(
        Definition(
            "tree",
            ocl="SourceFolder.readTree(source)",
            reads="the archive folder",
        ),
        Definition(
            "proposals",
            ocl="archiveProposal(tree)",
            reads="the archive folder, BC4 views and own store",
        ),
        Definition(
            "mappings",
            ocl="folderMappings",
            reads="own store",
        ),
        Definition(
            "total",
            ocl="tree.files->collect(f | f.size_bytes)->sum()",
            reads="the archive folder",
        ),
        Definition(
            "daily_limit",
            ocl="805306368000",
            reads="Drive limit",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-14 pre, "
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
            "The pattern of the project's folder names is saved (UC-14 V9.1).",
            ocl="OrganisationView.current().folderName->notEmpty()",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: registered_deployments, "
                "new_deployments, cards_without_visit, unmatched_folders, estimate."
            ),
            ocl=(
                "Tuple{registered_deployments = proposals->select(p | p.deployment->notEmpty()), "
                "new_deployments = proposals->select(p | p.deployment->isEmpty()), "
                "cards_without_visit = proposals->collect(p | p.cards)->flatten()->select(c | "
                "c.visit->isEmpty()), unmatched_folders = tree.folders->reject(f | "
                "matchesPattern(f) or mappings->exists(m | m.folder_name = f)), estimate = "
                "Tuple{minimum_days = ceil(total / daily_limit), total_size = total, daily_limit = "
                "805306368000}}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
