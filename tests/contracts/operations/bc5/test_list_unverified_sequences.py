"""The contract tests of list_unverified_sequences, an operation of MediaService.

The operation lists the sequences of the scope that hold a medium not yet verified or that cannot be
read. The generator tools/contract_tests wrote this file from the operation's design contract, so a
change of the contract reaches the file only through the generator; a coder's pull request never
changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="list_unverified_sequences",
    query=True,
    definitions=(
        Definition(
            "scope_sequences",
            ocl="PartitionView.sequencesOf(request)->collect(id | sequences[id])",
            reads="BC1 view and own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the coordinator role (UC-06 pre).",
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->includes(#Coordinator)"
            ),
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            (
                "Every survey, station, deployment, prioritised set, batch, camera and field that "
                "the request names exists (UC-06 E5.1, UC-06 main.1)."
            ),
            ocl=(
                "request.scope.stations->forAll(s | StationView[s]->notEmpty()) and "
                "request.scope.deployments->forAll(d | DeploymentView[d]->notEmpty()) and "
                "(request.scope.survey->isEmpty() or SurveyView[request.scope.survey]->notEmpty()) "
                "and request.scope.batches->forAll(b | BatchView[b]->notEmpty()) and "
                "(request.filters->isEmpty() or request.filters.camera->isEmpty() or "
                "CameraView[request.filters.camera]->notEmpty())"
            ),
            param="request",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: sequence, medium, problem.",
            ocl=(
                "scope_sequences->collect(s | s.media->select(m | m.fileState = #unverified or "
                "m.fileState = #unreadable)->collect(m | Tuple{sequence = s.id, medium = m.id, "
                "problem = if m.fileState = #unreadable then #Unreadable else #Unverified "
                "endif}))->flatten()"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
