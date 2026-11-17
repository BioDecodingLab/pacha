"""The contract tests of count_media_showing_people, an operation of Annotation.

The operation counts the media of the scope that a track of a person lights, as an answer or a
proposal holds them. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="count_media_showing_people",
    query=True,
    definitions=(
        Definition(
            "scope_sequences",
            ocl="MediaView.sequencesInScope(scope)",
            reads="BC5 view",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the coordinator role (UC-11 pre).",
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->exists(r | r = #Coordinator)"
            ),
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "Every survey and deployment of the scope exists (UC-11 main.1, UC-11 E2).",
            ocl=(
                "scope.surveys->forAll(s | SurveyView[s]->notEmpty()) and "
                "scope.deployments->forAll(x | DeploymentView[x]->notEmpty())"
            ),
            param="scope",
        ),
        Clause.result(
            "The query returns its result.",
            ocl=(
                "scope_sequences->collect(s | tracks[s])->flatten()->select(t | t.kind = "
                "#person)->collect(t | t.boundingBoxes)->flatten()->collect(b | "
                "b.media)->asSet()->select(m | MediaView.inScope(m, scope))->size()"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
