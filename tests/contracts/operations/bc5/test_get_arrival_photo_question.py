"""The contract tests of get_arrival_photo_question, an operation of MediaService.

The operation returns the arrival photo of the first visit that carries no answer on the clock, with
the time the camera wrote on it and the time typed in the visit. The generator tools/contract_tests
wrote this file from the operation's design contract, so a change of the contract reaches the file
only through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="get_arrival_photo_question",
    query=True,
    definitions=(
        Definition(
            "files",
            ocl="SourceFolder.files(request.card_folder)",
            reads="the card folder",
        ),
        Definition(
            "the_visit",
            ocl=(
                "VisitView.withoutClockAnswer(request.card_folder)->reject(v | "
                "request.arrival_photo_answers->exists(a | a.visit = v.id))->first()"
            ),
            reads="BC4 view",
        ),
        Definition(
            "arrival",
            ocl=(
                "if controlPhotosFromPhone(the_visit) then files->sortedBy(f | "
                "f.file_name)->last() else lastBeforeCorrectionJump(files->select(f | f.time < "
                "controlPhotoTime(the_visit))) endif"
            ),
            reads="the card folder",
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
            "Every visit that an arrival photo answer names exists (UC-14 E19.2).",
            ocl="request.arrival_photo_answers->forAll(a | VisitView[a.visit]->notEmpty())",
            param="request",
        ),
        Clause.precondition(
            "P3",
            (
                "A visit has no answer on the clock, and the time on its arrival photo lies "
                "farther from the visit time than the organisation's tolerance, 30 minutes by "
                "default (UC-14 E19, UC-14 E19.1, D-1036)."
            ),
            ocl=(
                "the_visit->notEmpty() and the_visit.clockFoundWrong->isEmpty() and "
                "(arrival.cameraTimestamp - the_visit.moment).abs() > "
                "OrganisationView.arrivalPhotoTolerance"
            ),
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: visit, arrival_photo, "
                "camera_time, visit_time."
            ),
            ocl=(
                "Tuple{visit = the_visit.id, arrival_photo = arrival.file, camera_time = "
                "arrival.cameraTimestamp, visit_time = the_visit.moment}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
