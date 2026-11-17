"""The contract tests of get_sequences_without_result, an operation of Models.

The operation returns how many sequences of the scope carry no stored result of the current models,
and the deployments, cards and batches that hold them. The generator tools/contract_tests wrote this
file from the operation's design contract, so a change of the contract reaches the file only through
the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="get_sequences_without_result",
    query=True,
    definitions=(
        Definition(
            "uncovered",
            ocl=(
                "SequenceView.inScope(scope)->select(s | currentModels()->exists(m | not "
                "s.hasUsualResultOf(m)))"
            ),
            reads="views of BC5 and BC1, own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the expert role (UC-20 pre).",
            ocl=(
                "PeopleView[expert]->notEmpty() and PeopleView[expert].rolesInForce->exists(r | r "
                "= #Expert)"
            ),
            param="expert",
        ),
        Clause.precondition(
            "P2",
            (
                "Every survey, station and deployment that the scope names exists (UC-20 main.1, "
                "UC-20 E3)."
            ),
            ocl=(
                "scope.survey->notEmpty() implies SurveyView[scope.survey]->notEmpty() and "
                "scope.stations->forAll(s | StationView[s]->notEmpty()) and "
                "scope.deployments->forAll(d | DeploymentView[d]->notEmpty())"
            ),
            param="scope",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: count, deployments, cards, "
                "batches."
            ),
            ocl=(
                "Tuple{count = uncovered->size(), deployments = uncovered.deployment->asSet(), "
                "cards = uncovered.card->asSet(), batches = BatchView.holding(uncovered)}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
