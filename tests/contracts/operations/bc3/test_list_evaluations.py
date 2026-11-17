"""The contract tests of list_evaluations, an operation of Models.

The operation lists the evaluations that match the filter, each with its place, state, figures and
verdicts, and the Failed ones when asked. The generator tools/contract_tests wrote this file from
the operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="list_evaluations",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the expert or the ML practitioner "
                "role (UC-39 pre)."
            ),
            ocl=(
                "PeopleView[member]->notEmpty() and PeopleView[member].rolesInForce->exists(r | r "
                "= #Expert or r = #MLPractitioner)"
            ),
            param="member",
        ),
        Clause.precondition(
            "P2",
            "The computer key names this computer (UC-39 main.2, UC-39 V2.1).",
            ocl=(
                "ComputerKeyView[this_computer]->notEmpty() and "
                "ComputerKeyView[this_computer].isThisComputer"
            ),
            param="this_computer",
        ),
        Clause.precondition(
            "P3",
            "The model and the dataset version of the filter, when given, exist (UC-39 main.1).",
            ocl=(
                "(filter.model->notEmpty() implies models[filter.model]->notEmpty()) and "
                "(filter.dataset_version->notEmpty() implies "
                "datasetVersions[filter.dataset_version]->notEmpty())"
            ),
            param="filter",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: evaluation, model, "
                "dataset_version, date, runs_on, state, progress, retry_offered, tests_ran, "
                "main_figure, figures, core_score, extended_score, no_test_at_new_place, "
                "recommended_verdict, expert_verdict, failure."
            ),
            ocl=(
                "evaluations->select(e | (filter.model->isEmpty() or e.model.id = filter.model) "
                "and (filter.dataset_version->isEmpty() or e.datasetVersion.id = "
                "filter.dataset_version) and (filter.period->isEmpty() or (e.ranAt.date >= "
                "filter.period.start and e.ranAt.date <= filter.period.end)) and "
                "(filter.review_status->isEmpty() or ((filter.review_status = #Reviewed) = "
                "e.verdict->notEmpty())) and (failed_included or e.state <> #Failed))->collect(e | "
                "Tuple{evaluation = e.id, model = e.model.name, dataset_version = "
                "e.datasetVersion.name, date = e.ranAt.date, runs_on = TaskView.placeOf(e), state "
                "= e.state, progress = TaskView.progressOf(e), retry_offered = e.state = "
                "#Interrupted and PeopleView[member].rolesInForce->includes(#MLPractitioner) and "
                "TaskView.computerOf(e) = this_computer, tests_ran = e.level, main_figure = "
                "e.mainFigure(), figures = e.stationFigures(), core_score = e.coreScore, "
                "extended_score = e.extendedScore(), no_test_at_new_place = not "
                "e.datasetVersion.hasTestStations, recommended_verdict = e.recommendedVerdict, "
                "expert_verdict = e.verdict.value, failure = e.stopReason})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
