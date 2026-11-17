"""The contract tests of list_scope_species, an operation of Annotation.

The operation lists the species that the export scope holds, the sensitive ones marked as the
organisation's list holds them. The generator tools/contract_tests wrote this file from the
operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="list_scope_species",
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
            "Every survey and deployment of the scope exists (UC-11 V1.1, UC-11 main.1).",
            ocl=(
                "scope.surveys->forAll(s | SurveyView[s]->notEmpty()) and "
                "scope.deployments->forAll(x | DeploymentView[x]->notEmpty())"
            ),
            param="scope",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: scientific_name, sensitive.",
            ocl=(
                "scope_sequences->collect(s | fields[s])->flatten()->select(g | g.field.kind = "
                "#species)->collect(g | g.finalValues)->flatten()->asSet()->collect(v | "
                "Tuple{scientific_name = v.scientificName, sensitive = v.sensitive})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
