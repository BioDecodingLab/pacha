"""The contract tests of free_space, an operation of MediaService.

The coordinator removes the local files of the media of the chosen deployments from this computer,
which keeps their verified copies, and the media show «sin copia local». The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="free_space",
    query=False,
    definitions=(
        Definition(
            "files_here",
            ocl="allMedia->select(m | deployments->includes(m.deployment) and MediaStore.holds(m))",
            reads="own store and the local store",
        ),
        Definition(
            "passes(m)",
            ocl=(
                "m.verifiedCopy->exists(c | c.countsAsVerified) and CloudStore.hashOf(m) = "
                "m.fingerprint"
            ),
            reads="own store and the cloud store",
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
            "Every deployment named exists (UC-41 main.1, UC-41 main.3).",
            ocl="deployments->forAll(d | DeploymentView[d]->notEmpty())",
            param="deployments",
        ),
        Clause.precondition(
            "P4",
            (
                "Each deployment chosen still has files on this computer, and every one of them "
                "has a verified backup and a whole copy in the cloud store (UC-41 E1, UC-41 E4, "
                "UC-41 main.2)."
            ),
            ocl=(
                "deployments->forAll(d | files_here->select(m | m.deployment = d)->notEmpty() and "
                "files_here->select(m | m.deployment = d)->forAll(m | m.verifiedCopy->exists(c | "
                "c.countsAsVerified) and CloudStore.hashOf(m) = m.fingerprint))"
            ),
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            "The medium shows «sin copia local» on this computer (UC-41 main.4; D-969).",
            ocl="m^set_status(#NotOnThisComputer)",
            guard="for each m of files_here with passes(m)",
        ),
    ),
)

TestContract = CONTRACT.tests()
