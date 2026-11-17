"""The contract tests of get_field_disagreements, an operation of Annotation.

The operation returns the sequences of the scope where people disagree on the field, its pairs of
values most often confused and its hidden value lines. The generator tools/contract_tests wrote this
file from the operation's design contract, so a change of the contract reaches the file only through
the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_field_disagreements",
    query=True,
    definitions=(
        Definition(
            "scope_sequences",
            ocl="MediaView.sequencesInScope(scope)",
            reads="BC5 view; the batches and people of the scope narrow it in the own store",
        ),
        Definition(
            "a_type",
            ocl="observationFields[field]",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds both the coordinator and the "
                "expert role (UC-09 V3, UC-09 V3.2)."
            ),
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->exists(r | r = #Coordinator) and "
                "PeopleView[coordinator].rolesInForce->exists(r | r = #Expert)"
            ),
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            (
                "Every survey, deployment, batch and person of the scope exists (UC-09 main.1, "
                "UC-09 V3.3)."
            ),
            ocl=(
                "scope.surveys->forAll(s | SurveyView[s]->notEmpty()) and "
                "scope.deployments->forAll(x | DeploymentView[x]->notEmpty()) and "
                "scope.batches->forAll(b | batches[b]->notEmpty()) and scope.people->forAll(p | "
                "PeopleView[p]->notEmpty())"
            ),
            param="scope",
        ),
        Clause.precondition(
            "P3",
            "An observation field with this identifier exists (UC-09 V3.2).",
            ocl="observationFields[field]->notEmpty()",
            param="field",
        ),
        Clause.precondition(
            "P4",
            (
                "She confirmed the warning that the answers shown are what others answered (UC-09 "
                "V3.2, D-744)."
            ),
            ocl="warning_confirmed",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: field, "
                "disagreeing_sequences, confused_pairs, hidden_value_lines."
            ),
            ocl=(
                "Tuple{field = field, disagreeing_sequences = "
                "disagreeingSequences(scope_sequences, a_type, taxon_rank), confused_pairs = "
                "confusedPairs(scope_sequences, a_type), hidden_value_lines = "
                "a_type.valueLines(scope_sequences)}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
