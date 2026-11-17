"""The contract tests of get_review_queue, an operation of Annotation.

The operation returns the review queue entries of the scope, narrowed by reason and field. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_review_queue",
    query=True,
    definitions=(
        Definition(
            "entries",
            ocl=(
                "reviewQueueEntries->select(e | e.waiting and scopeCovers(scope, "
                "e.fieldOfASequence.sequence) and (reason->isEmpty() or e.reason = reason) and "
                "(field->isEmpty() or e.fieldOfASequence.field.id = field))"
            ),
            reads="own store, FieldOfASequence.queueEntries, ObservationField.fieldsOfSequences",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-52 V2.1).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            (
                "Every survey, station, deployment and prioritised set that the scope names "
                "exists, read through the Field register view and Annotation's store (UC-52 V2.1)."
            ),
            ocl=(
                "scope.surveys->forAll(s | SurveyView[s]->notEmpty()) and scope.stations->forAll(s "
                "| SurveyView[s]->notEmpty()) and scope.deployments->forAll(d | "
                "SurveyView[d]->notEmpty()) and (scope.prioritised_set->isEmpty() or "
                "prioritisedSets[scope.prioritised_set]->notEmpty())"
            ),
            param="scope",
        ),
        Clause.precondition(
            "P3",
            "When a field is given, an observation field with this identifier exists (UC-52 V2.1).",
            ocl="field->isEmpty() or observationFields[field]->notEmpty()",
            param="field",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: lines, nothing_matches.",
            ocl=(
                "Tuple{lines = entries->collect(e | e.line()), nothing_matches = if "
                "entries->isEmpty() then NothingMatches.explain(scope, reason, field) else None "
                "endif}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
