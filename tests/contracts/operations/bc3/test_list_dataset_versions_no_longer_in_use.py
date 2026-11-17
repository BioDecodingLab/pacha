"""The contract tests of list_dataset_versions_no_longer_in_use, an operation of Models.

The operation lists the dataset versions that match the survey, period and target field and are no
longer in use, each as a full report. The generator tools/contract_tests wrote this file from the
operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="list_dataset_versions_no_longer_in_use",
    query=True,
    definitions=(
        Definition(
            "matching",
            ocl=(
                "datasetVersions->select(v | (survey->isEmpty() or v.surveys->includes(survey)) "
                "and (period->isEmpty() or (v.scopePeriod->notEmpty() and v.scopePeriod.start <= "
                "period.end and v.scopePeriod.end >= period.start)) and (target_field->isEmpty() "
                "or v.fields->exists(f | f.id = target_field and f.carriedField.isTarget)))"
            ),
            reads=(
                "own store; a version matches a survey through DatasetVersion.surveys, a period "
                "through its scope period (DatasetVersion.scopePeriod) and a target field through "
                "DatasetVersion.fields with CarriedField.isTarget"
            ),
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the ML practitioner or the "
                "coordinator role (UC-38 pre)."
            ),
            ocl=(
                "PeopleView[member]->notEmpty() and PeopleView[member].rolesInForce->exists(r | r "
                "= #MLPractitioner or r = #Coordinator)"
            ),
            param="member",
        ),
        Clause.precondition(
            "P2",
            "A survey, when given, exists (UC-38 V3.1).",
            ocl="survey->notEmpty() implies SurveyView[survey]->notEmpty()",
            param="survey",
        ),
        Clause.precondition(
            "P3",
            "A target field, an observation field, when given, exists (UC-38 V3.1).",
            ocl="target_field->notEmpty() implies FieldView[target_field]->notEmpty()",
            param="target_field",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: version, name, hash, line, "
                "parent, replaces_line, generated_on, generated_by, generated_by_role, request, "
                "scope, target_fields, other_fields, evidence_level, detector, "
                "media_showing_people, categories, stations, runs, evaluations, deletable, "
                "deletion_blockers, labels_changed, media_moved, restricted_fields, "
                "blanked_values, split_notes, changes_from_parent, no_longer_in_use, absent_media."
            ),
            ocl=(
                "matching->select(v | v.noLongerInUse)->sortedBy(v | "
                "v.savedAt)->reverse()->collect(v | Tuple{version = v.id, name = v.name, hash = "
                "v.hash, line = v.line.name, parent = v.parent.name, replaces_line = "
                "v.replacedLine(), generated_on = v.savedAt, generated_by = "
                "PeopleView[v.generatedBy].displayName, generated_by_role = "
                "PeopleView[v.generatedBy].roleWhen(v.savedAt), request = v.retrainingRequest, "
                "scope = v.scope(), target_fields = v.fields->select(f | "
                "f.carriedField.isTarget).name, other_fields = v.fields->reject(f | "
                "f.carriedField.isTarget).name, evidence_level = v.evidenceLevel, detector = "
                "v.detectorUses, media_showing_people = v.mediaShowingPeople(), categories = "
                "v.categoryCounts(), stations = v.stationParts(), runs = v.trainingRuns->collect(r "
                "| Tuple{run = r.id, model = r.model.name, model_state = r.model.state}), "
                "evaluations = v.evaluations->collect(e | Tuple{evaluation = e.id, model = "
                "e.model.name}), deletable = v.deletionBlockers()->isEmpty(), deletion_blockers = "
                "v.deletionBlockers(), labels_changed = v.labelsChangedToday, media_moved = "
                "v.movedMedia(), restricted_fields = v.restrictedFields(), blanked_values = "
                "v.blankedValues, split_notes = v.splitNotes(), changes_from_parent = "
                "v.changesFrom(v.parent), no_longer_in_use = v.noLongerInUse, absent_media = "
                "v.absentMedia()})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
