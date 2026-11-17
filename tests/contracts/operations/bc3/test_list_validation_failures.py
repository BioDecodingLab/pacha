"""The contract tests of list_validation_failures, an operation of Models.

The operation lists the checks that the declared model fails: a file PACHA cannot run, or a category
without a mapped value. The generator tools/contract_tests wrote this file from the operation's
design contract, so a change of the contract reaches the file only through the generator; a coder's
pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="list_validation_failures",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the ML practitioner role (UC-28 pre).",
            ocl=(
                "PeopleView[ml_practitioner]->notEmpty() and "
                "PeopleView[ml_practitioner].rolesInForce->exists(r | r = #MLPractitioner)"
            ),
            param="ml_practitioner",
        ),
        Clause.precondition(
            "P2",
            (
                "The job, the detector of a classifier, every mapped value, the declared dataset "
                "version and its stations all exist (UC-28 E1.1, UC-28 main.1)."
            ),
            ocl=(
                "FieldView[declaration.job]->notEmpty() and (declaration.detector->notEmpty() "
                "implies (models[declaration.detector]->notEmpty() and "
                "models[declaration.detector].oclIsKindOf(Detector))) and "
                "declaration.mapping->forAll(c | FieldValueView[c.mapped_value]->notEmpty()) and "
                "(declaration.declared_training.dataset_version->notEmpty() implies "
                "datasetVersions[declaration.declared_training.dataset_version]->notEmpty()) and "
                "declaration.declared_training.stations->forAll(s | StationView[s]->notEmpty())"
            ),
            param="declaration",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: reason, model_category.",
            ocl=(
                "(if runnable(declaration.model_to_import) then Set{} else Set{Tuple{reason = "
                "#NotRunnableModel, model_category = null}} "
                "endif)->union(categoriesOf(declaration.model_to_import)->reject(c | "
                "declaration.mapping->exists(m | m.model_category = c))->collect(c | Tuple{reason "
                "= #CategoryUnmapped, model_category = c}))"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
