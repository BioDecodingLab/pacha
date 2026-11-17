"""The contract tests of get_card_import_preview, an operation of MediaService.

The operation returns what importing the card would create: the visit, the deployment, the files and
the sequences, before PACHA copies anything. The generator tools/contract_tests wrote this file from
the operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="get_card_import_preview",
    query=True,
    definitions=(
        Definition(
            "files",
            ocl="SourceFolder.files(request.card_folder)",
            reads="the card folder",
        ),
        Definition(
            "station",
            ocl="StationView[request.folder_station]",
            reads="BC4 view",
        ),
        Definition(
            "candidates",
            ocl="VisitView.takingCardOut(station, files->collect(f | f.time)->min())",
            reads="BC4 view",
        ),
        Definition(
            "the_visit",
            ocl="candidates->first()",
            reads="BC4 view",
        ),
        Definition(
            "a_visits",
            ocl="VisitView.revisedOrRetrieved(the_visit.deployment)",
            reads="BC4 view",
        ),
        Definition(
            "a_camera",
            ocl="CameraView[the_visit.camera]",
            reads="BC4 view",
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
            (
                "Every deployment, station, visit and medium that the request names exists (UC-14 "
                "main.1, UC-14 V4.1, UC-14 E2.2, UC-14 E7.2, UC-14 E11.2, UC-14 E19.2)."
            ),
            ocl=(
                "(request.deployment->isEmpty() or DeploymentView[request.deployment]->notEmpty()) "
                "and (request.folder_station->isEmpty() or "
                "StationView[request.folder_station]->notEmpty()) and "
                "request.file_placements->forAll(p | DeploymentView[p.deployment]->notEmpty()) and "
                "request.arrival_photo_answers->forAll(a | VisitView[a.visit]->notEmpty()) and "
                "request.control_photo_times->forAll(c | not c.control_photo.oclIsKindOf(MediaId) "
                "or allMedia[c.control_photo]->notEmpty())"
            ),
            param="request",
        ),
        Clause.precondition(
            "P3",
            "The grouping interval, when given, is more than 0 seconds (UC-14 E9, UC-14 E9.1).",
            ocl="request.grouping_interval->isEmpty() or request.grouping_interval > 0",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: card_label, visit, "
                "other_visit_candidates, file_count, total_size, span, carries_gps, "
                "files_outside_period, files_already_imported, clock_errors_on_arrival, "
                "grouping_interval, sequence_count, suggested_interval, interval_chart, "
                "camera_proposal, metadata_warnings."
            ),
            ocl=(
                "Tuple{card_label = request.card_folder, visit = the_visit, other_visit_candidates "
                "= candidates, file_count = files->size(), total_size = files->collect(f | "
                "f.size_bytes)->sum(), span = Tuple{first = files->collect(f | f.time)->min(), "
                "last = files->collect(f | f.time)->max()}, carries_gps = files->exists(f | "
                "f.carriesGps), files_outside_period = files->select(f | f.problem = "
                "#OutsideDeploymentPeriod)->size(), files_already_imported = files->select(f | "
                "allMedia->exists(m | m.fingerprint = f.fingerprint))->size(), "
                "clock_errors_on_arrival = a_visits->collect(v | Tuple{visit = v.id, source = "
                "arrivalSource(v), error = v.clockOffsetOnArrival}), grouping_interval = "
                "request.grouping_interval, sequence_count = groupByInterval(files, "
                "interval)->size(), suggested_interval = suggestInterval(files), interval_chart = "
                "intervals->collect(i | Tuple{grouping_interval = i, sequence_count = "
                "groupByInterval(files, i)->size()}), camera_proposal = cameraDetails(files), "
                "metadata_warnings = warnings(cameraDetails(files), a_camera)}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
