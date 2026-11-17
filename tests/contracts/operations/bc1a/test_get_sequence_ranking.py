"""The contract tests of get_sequence_ranking, an operation of Annotation.

The operation returns the unannotated sequences of the scope ranked by how much the current species
model would learn from them, and the set of the requested size. The generator tools/contract_tests
wrote this file from the operation's design contract, so a change of the contract reaches the file
only through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation import errors
from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_sequence_ranking",
    query=True,
    definitions=(
        Definition(
            "unannotated",
            ocl=(
                "fields->select(f | f.state = #Unannotated)->collect(f | "
                "f.sequence)->asSet()->select(s | scopeCovers(scope, s))"
            ),
            reads="own store, Sequence.fields; the scope through the Field register view",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-20 pre, UC-20 main.1).",
            ocl="PeopleView[expert]->notEmpty()",
            param="expert",
        ),
        Clause.precondition(
            "P2",
            (
                "Every survey, station and deployment that the scope names exists, read through "
                "the Field register view (UC-20 main.1, UC-20 V1.1)."
            ),
            ocl=(
                "scope.survey->isEmpty() or SurveyView[scope.survey]->notEmpty() and "
                "scope.stations->forAll(s | SurveyView[s]->notEmpty()) and "
                "scope.deployments->forAll(d | SurveyView[d]->notEmpty())"
            ),
            param="scope",
        ),
        Clause.precondition(
            "P3",
            "The size is at least 1 (UC-20 E7).",
            ocl="size >= 1",
            param="size",
        ),
        Clause.precondition(
            "P4",
            "When a criterion names a deployment, that deployment exists (UC-20 V1.1).",
            ocl=(
                "criterion->isEmpty() or criterion.deployment->isEmpty() or "
                "SurveyView[criterion.deployment]->notEmpty()"
            ),
            param="criterion",
        ),
        Clause.exception(
            "X1",
            errors.NoCurrentSpeciesModel,
            "No species model is current (UC-20 E1, UC-26).",
            ocl="ModelsView.currentSpeciesModel()->isEmpty() IMPLIES raise NoCurrentSpeciesModel",
        ),
        Clause.exception(
            "X2",
            errors.NothingToPrioritise,
            "The scope holds no unannotated sequence (UC-20 E2).",
            ocl="unannotated->isEmpty() IMPLIES raise NothingToPrioritise",
        ),
        Clause.exception(
            "X3",
            errors.SequencesLackResults,
            (
                "Some sequences of the scope have no stored result of the current models, and "
                "with_proposals_only is false (UC-20 E3)."
            ),
            ocl=(
                "not with_proposals_only and unannotated->exists(s | "
                "ModelsView.storedResult(s)->isEmpty()) IMPLIES raise SequencesLackResults"
            ),
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: model, comparison_model, "
                "detection_threshold, ranked, proposed_set."
            ),
            ocl=(
                "Tuple{model = ModelsView.currentSpeciesModel().summary(), comparison_model = "
                "ModelsView.comparisonModel().summary(), detection_threshold = "
                "ModelsView.usualDetectionThreshold(), ranked = rankable->sortedBy(s | "
                "ModelsView.rankKey(s, criterion)), proposed_set = "
                "ranked->first(size).sequenceIds()}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
