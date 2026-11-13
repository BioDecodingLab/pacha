"""The contract tests of list_free_space_previews, an operation of MediaService.

The operation lists the space that freeing each deployment would return on this computer. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="list_free_space_previews",
    query=True,
    definitions=(
        Definition(
            "here(d)",
            ocl="allMedia->select(m | m.deployment = d and MediaStore.holds(m))",
            reads="own store and the local store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-41 pre, "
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
            "The key is the key of the computer the coordinator works on (UC-41 main.1).",
            ocl="ComputerView.current() = this_computer",
            param="this_computer",
        ),
        Clause.precondition(
            "P3",
            "Every deployment named exists (UC-41 main.1).",
            ocl="deployments->forAll(d | DeploymentView[d]->notEmpty())",
            param="deployments",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: deployment, files_here, "
                "size_here, files_without_verified_backup, files_without_whole_cloud_copy, "
                "open_batches_here, dataset_versions, runs_reading."
            ),
            ocl=(
                "deployments->collect(d | Tuple{deployment = d, files_here = here(d)->size(), "
                "size_here = here(d)->collect(m | m.sizeBytes)->sum(), "
                "files_without_verified_backup = here(d)->reject(m | m.verifiedCopy->exists(c | "
                "c.countsAsVerified))->collect(m | m.fileName), files_without_whole_cloud_copy = "
                "here(d)->reject(m | CloudStore.hashOf(m) = m.fingerprint)->collect(m | "
                "m.fileName), open_batches_here = BatchView.openBatchesNeedingHere(here(d), "
                "coordinator)->collect(b | b.code), dataset_versions = "
                "DatasetVersionView.referencing(here(d))->collect(v | v.name), runs_reading = "
                "InferenceRunView.readingOnThisComputer(here(d), this_computer)})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
