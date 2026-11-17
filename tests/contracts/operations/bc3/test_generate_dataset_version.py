"""The contract tests of generate_dataset_version, an operation of Models.

The person confirms the categories and the split, and PACHA records the dataset version: in a new
line when it is drawn afresh, or in its parent's line when it extends a version. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models import errors
from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="generate_dataset_version",
    query=False,
    definitions=(
        Definition(
            "parent",
            ocl="datasetVersions[request.parent_version]",
            reads="own store",
        ),
        Definition(
            "the_line",
            ocl="if request.parent_version->isEmpty() then new_line else parent.line endif",
            reads="own store",
        ),
        Definition(
            "org",
            ocl="OrganisationView.current",
            reads="BC2 view",
        ),
        Definition(
            "draw",
            ocl=(
                "the categories, answers, stations, media and split that the preview drew and she "
                "confirmed at step 4"
            ),
            reads="own store and views",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists (UC-08 pre).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.precondition(
            "P2",
            (
                "Every survey, deployment, target field, parent version, retraining request and "
                "left-out medium that the request names exists (UC-08 main.1, UC-08 V4.1)."
            ),
            ocl=(
                "request.scope.surveys->forAll(s | SurveyView[s]->notEmpty()) and "
                "request.scope.deployments->forAll(d | DeploymentView[d]->notEmpty()) and "
                "request.target_fields->forAll(f | FieldView[f]->notEmpty()) and "
                "(request.parent_version->notEmpty() implies "
                "datasetVersions[request.parent_version]->notEmpty()) and "
                "(request.retraining_request->notEmpty() implies "
                "retrainingRequests[request.retraining_request]->notEmpty()) and "
                "request.left_out_media->forAll(m | MediaView[m]->notEmpty())"
            ),
            param="request",
        ),
        Clause.precondition(
            "P3",
            (
                "The request asks for the people's answers at a level that is not models only "
                "(UC-08 E1, I-60)."
            ),
            ocl="request.evidence_level <> #ModelsOnly",
            param=None,
        ),
        Clause.precondition(
            "P4",
            "A version drawn afresh comes with a line name (UC-08 main.4, D-643).",
            ocl="request.parent_version->isEmpty() implies line_name->notEmpty()",
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.LineNameTaken,
            (
                "A version drawn afresh names a line that already exists in the organisation "
                "(LineOfVersions, Object-Oriented Analysis and Design for Information Systems, "
                "§12.7.1)."
            ),
            ocl=(
                "request.parent_version->isEmpty() and lines->exists(l | l.name = line_name) "
                "IMPLIES raise LineNameTaken"
            ),
        ),
        Clause.exception(
            "X2",
            errors.EvidenceLevelModelsOnly,
            "The request asks for the evidence level models only (I-60, D-115, D-529).",
            ocl="request.evidence_level = #ModelsOnly IMPLIES raise EvidenceLevelModelsOnly",
        ),
        Clause.postcondition(
            "Q1",
            "A new line exists.",
            ocl="new_line.new_instance_of(LineOfVersions)",
            guard="the version is drawn afresh (D-643)",
        ),
        Clause.postcondition(
            "Q2",
            "The line takes the name she gave.",
            ocl="new_line^set_name(line_name)",
            guard="the version is drawn afresh",
        ),
        Clause.postcondition(
            "Q3",
            "The line belongs to the organisation.",
            ocl="new_line^add_organisation(org)",
            guard="the version is drawn afresh",
        ),
        Clause.postcondition(
            "Q4",
            "A new dataset version exists.",
            ocl="new_version.new_instance_of(DatasetVersion)",
            guard=None,
        ),
        Clause.postcondition(
            "Q5",
            "The line holds the version.",
            ocl="the_line^add_version(new_version)",
            guard=None,
        ),
        Clause.postcondition(
            "Q6",
            "The version takes the next number of its line, counting from v1.",
            ocl="new_version^set_number(the_line.nextNumber())",
            guard=None,
        ),
        Clause.postcondition(
            "Q7",
            "The version records when it was saved.",
            ocl="new_version^set_savedAt(TrustedClock.now())",
            guard=None,
        ),
        Clause.postcondition(
            "Q8",
            "The version takes the hash of its manifest, which identifies it.",
            ocl="new_version^set_hash(manifest(new_version).hash())",
            guard=None,
        ),
        Clause.postcondition(
            "Q9",
            "The version keeps the seed of the random order its test stations were drawn in.",
            ocl="new_version^set_seed(draw.seed)",
            guard=None,
        ),
        Clause.postcondition(
            "Q10",
            "The version keeps the evidence level of the request.",
            ocl="new_version^set_evidenceLevel(request.evidence_level)",
            guard=None,
        ),
        Clause.postcondition(
            "Q11",
            "The version takes the organisation's frames per second, or its parent's.",
            ocl=(
                "new_version^set_framesPerSecond(if request.parent_version->notEmpty() then "
                "parent.framesPerSecond else org.framesPerSecond endif)"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q12",
            "The version takes the organisation's crops per track, or its parent's.",
            ocl=(
                "new_version^set_cropsPerTrack(if request.parent_version->notEmpty() then "
                "parent.cropsPerTrack else org.cropsPerTrack endif)"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q13",
            "The version takes the organisation's test share, or its parent's.",
            ocl=(
                "new_version^set_testShare(if request.parent_version->notEmpty() then "
                "parent.testShare else org.testShare endif)"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q14",
            "The version keeps the fewest stations its split had to hold back.",
            ocl="new_version^set_minimumHeldBackStations(org.minimumHeldBackStations)",
            guard=None,
        ),
        Clause.postcondition(
            "Q15",
            "The version records whether it includes the media that show people.",
            ocl="new_version^set_peopleMediaIncluded(request.people_media = #Include)",
            guard=None,
        ),
        Clause.postcondition(
            "Q16",
            "The version keeps the period she gave as scope.",
            ocl="new_version^set_scopePeriod(request.scope.period)",
            guard="the scope names a period",
        ),
        Clause.postcondition(
            "Q17",
            "The version keeps the cap she put on the larger categories.",
            ocl=(
                "new_version^set_trainingCropCap(request.decisions->any(d | d.action = "
                "#CapTrainingCrops).training_crop_cap)"
            ),
            guard="a decision caps training crops",
        ),
        Clause.postcondition(
            "Q18",
            "The version names its author.",
            ocl="new_version^add_generatedBy(member)",
            guard=None,
        ),
        Clause.postcondition(
            "Q19",
            "The version names the version it extends.",
            ocl="new_version^add_parent(parent)",
            guard="the version extends an older one",
        ),
        Clause.postcondition(
            "Q20",
            "The version follows the retraining request.",
            ocl="new_version^add_retrainingRequest(request.retraining_request)",
            guard="the version follows a retraining request",
        ),
        Clause.postcondition(
            "Q21",
            "The version holds the answers of people that its scope and evidence level select.",
            ocl="new_version^add_observations(draw.answers)",
            guard=None,
        ),
        Clause.postcondition(
            "Q22",
            (
                "The version carries each target field as a target and each other field as riding "
                "along."
            ),
            ocl=(
                "request.target_fields->forAll(f | new_version^add_fields(f) and "
                "new_version.carriedField[f]^set_isTarget(true)) and draw.carriedFields->forAll(f "
                "| new_version^add_fields(f) and new_version.carriedField[f]^set_isTarget(false))"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q23",
            (
                "The version places each station of its scope in a group of the split and in the "
                "random order."
            ),
            ocl=(
                "draw.stations->forAll(st | new_version^add_stations(st) and "
                "new_version.stationPlacement[st]^set_group(draw.groupOf(st)) and "
                "new_version.stationPlacement[st]^set_drawOrder(draw.orderOf(st)))"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q24",
            "The version holds each medium with the station it stood at when saved.",
            ocl=(
                "draw.media->forAll(m | new_version^add_media(m) and "
                "new_version.heldMedium[m]^add_stationWhenSaved(m.station))"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q25",
            "The version lists each medium it left out with the reason.",
            ocl=(
                "request.left_out_media->forAll(m | new_version^add_excludedMedia(m) and "
                "new_version.excludedMedium[m]^set_reason(draw.reasonFor(m)))"
            ),
            guard="media were left out",
        ),
        Clause.postcondition(
            "Q26",
            "The version records what she decided for each category.",
            ocl=(
                "request.decisions->forAll(d | new_version^add_decidedCategories(d.category.value) "
                "and new_version.categoryDecision[d.category.value]^set_action(d.action))"
            ),
            guard="decisions were given",
        ),
        Clause.postcondition(
            "Q27",
            "One detector use exists for each detector that drew boxes of the version.",
            ocl="draw.detectors->forAll(u | u.a_detector_use.new_instance_of(DetectorUse))",
            guard=None,
        ),
        Clause.postcondition(
            "Q28",
            "Each detector use keeps its threshold.",
            ocl="a_detector_use^set_detectionThreshold(u.threshold)",
            guard=None,
        ),
        Clause.postcondition(
            "Q29",
            "Each detector use keeps how many sequences the detector drew.",
            ocl="a_detector_use^set_sequencesDrawn(u.sequences_drawn)",
            guard=None,
        ),
        Clause.postcondition(
            "Q30",
            "The version holds each detector use.",
            ocl="new_version^add_detectorUses(a_detector_use)",
            guard=None,
        ),
        Clause.postcondition(
            "Q31",
            "Each detector use names its detector.",
            ocl="a_detector_use^add_detector(u.detector)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
