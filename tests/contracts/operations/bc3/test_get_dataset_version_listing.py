"""The contract tests of get_dataset_version_listing, an operation of Models.

The operation returns the dataset versions in use that match the survey, period and target field,
newest first, with the count of matching versions left out because they are no longer in use. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="get_dataset_version_listing",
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
            "A survey, when given, exists (UC-38 main.1).",
            ocl="survey->notEmpty() implies SurveyView[survey]->notEmpty()",
            param="survey",
        ),
        Clause.precondition(
            "P3",
            "A target field, an observation field, when given, exists (UC-38 main.1).",
            ocl="target_field->notEmpty() implies FieldView[target_field]->notEmpty()",
            param="target_field",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: versions, versions_left_out.",
            ocl=(
                "Tuple{versions = matching->reject(v | v.noLongerInUse)->sortedBy(v | "
                "v.savedAt)->reverse()->collect(v | v.report()), versions_left_out = "
                "matching->select(v | v.noLongerInUse)->size()}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
