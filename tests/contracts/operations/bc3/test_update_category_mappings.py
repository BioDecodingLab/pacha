"""The contract tests of update_category_mappings, an operation of Models.

The ML practitioner changes the mapping of a registered model's categories to the values its job
holds; the change applies to the proposals made from then on. The generator tools/contract_tests
wrote this file from the operation's design contract, so a change of the contract reaches the file
only through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="update_category_mappings",
    query=False,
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
            "A model with this identifier exists (UC-28 V4.1).",
            ocl="models[model]->notEmpty()",
            param="model",
        ),
        Clause.precondition(
            "P3",
            (
                "Every value named exists, and every category named is a category of the model "
                "(UC-28 V4.1)."
            ),
            ocl=(
                "mapping->forAll(c | FieldValueView[c.mapped_value]->notEmpty() and "
                "models[model].categories()->includes(c.model_category))"
            ),
            param="mapping",
        ),
        Clause.postcondition(
            "Q1",
            "Each category she changed stands for the value she chose.",
            ocl=(
                "mapping->forAll(c | models[model]^replace_mappedValue(c.model_category, "
                "c.mapped_value))"
            ),
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
