"""The contract tests of list_imports, an operation of MediaService.

The operation lists the cards imported for the survey, each with its model run state. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="list_imports",
    query=True,
    definitions=(
        Definition(
            "cards_of_survey",
            ocl="cards->select(c | SurveyView[survey].deployments->includes(c.deployment))",
            reads="BC4 view and own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the coordinator role (UC-52 pre).",
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->includes(#Coordinator)"
            ),
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "A survey with this identifier exists (UC-52 V1.1).",
            ocl="SurveyView[survey]->notEmpty()",
            param="survey",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: card, deployment, "
                "period_start, period_end, imported_by, imported_at, computer, sequences, "
                "media_unverified, model_run."
            ),
            ocl=(
                "cards_of_survey->collect(c | Tuple{card = c.id, deployment = c.deployment, "
                "period_start = c.period.start, period_end = c.period.end, imported_by = "
                "c.importedBy, imported_at = c.importedAt, computer = RecordView.computerOf(c), "
                "sequences = c.sequences->size(), media_unverified = c.media->select(m | "
                "m.fileState = #unverified)->size(), model_run = InferenceRunView.stateAfter(c)})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
