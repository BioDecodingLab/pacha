"""The contract tests of get_media_move_result, an operation of MediaService.

The operation returns where the moved media and their sequences ended up. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="get_media_move_result",
    query=True,
    definitions=(
        Definition(
            "a_source",
            ocl="DeploymentView[allMedia[media->any(true)].deployment]",
            reads="BC4 view",
        ),
        Definition(
            "movedCards",
            ocl="media->collect(m | allMedia[m].card)->asSet()",
            reads="own store",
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
            "Every medium named exists (UC-14 V3.2, UC-14 V12.3).",
            ocl="media->forAll(m | allMedia[m]->notEmpty())",
            param="media",
        ),
        Clause.precondition(
            "P3",
            "A deployment with this identifier exists (UC-14 V3.2).",
            ocl="DeploymentView[deployment]->notEmpty()",
            param="deployment",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: moved_media, source, "
                "target, card_moved_to, target_station_protected, marked_dataset_versions."
            ),
            ocl=(
                "Tuple{moved_media = media->size(), source = figures(a_source), target = "
                "figures(DeploymentView[deployment]), card_moved_to = movedCards->collect(c | "
                "c.takenOutAt)->any(true), target_station_protected = "
                "StationView[DeploymentView[deployment].station].protectedSince->notEmpty(), "
                "marked_dataset_versions = DatasetVersionView.marksFor(media)}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
