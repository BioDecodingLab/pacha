"""The contract tests of set_comparison_model, an operation of Models.

The expert sets the comparison model beside the current species model, or clears it when none is
given. The generator tools/contract_tests wrote this file from the operation's design contract, so a
change of the contract reaches the file only through the generator; a coder's pull request never
changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models import errors
from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="set_comparison_model",
    query=False,
    definitions=(
        Definition(
            "species",
            ocl="FieldView.speciesField()",
            reads="BC1 view",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the expert role (UC-26 pre).",
            ocl=(
                "PeopleView[expert]->notEmpty() and PeopleView[expert].rolesInForce->exists(r | r "
                "= #Expert)"
            ),
            param="expert",
        ),
        Clause.precondition(
            "P2",
            (
                "A comparison model, when given, exists, is Accepted and is not the species "
                "field's current model (UC-26 V2.3, I-39, D-306)."
            ),
            ocl=(
                "comparison_model->notEmpty() implies (models[comparison_model]->notEmpty() and "
                "models[comparison_model].state = #Accepted and models[comparison_model] <> "
                "species.currentModel)"
            ),
            param="comparison_model",
        ),
        Clause.exception(
            "X1",
            errors.ComparisonSettingChanged,
            "Another expert set the comparison model meanwhile (UC-26 E6, CE-5, D-832, D-841).",
            ocl=(
                "species.comparisonModel <> comparisonModelWhenShown() IMPLIES raise "
                "ComparisonSettingChanged"
            ),
        ),
        Clause.postcondition(
            "Q1",
            "The species model has a comparison model.",
            ocl="species^add_comparisonModel(models[comparison_model])",
            guard="a model is given and none was set",
        ),
        Clause.postcondition(
            "Q2",
            "The new comparison model replaces the one set before.",
            ocl="species^replace_comparisonModel(models[comparison_model])",
            guard="a model is given and one was set",
        ),
        Clause.postcondition(
            "Q3",
            "The species model has no comparison model.",
            ocl="species^remove_comparisonModel()",
            guard="none is given and one was set",
        ),
    ),
)

TestContract = CONTRACT.tests()
