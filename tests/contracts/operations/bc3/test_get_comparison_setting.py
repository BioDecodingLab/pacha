"""The contract tests of get_comparison_setting, an operation of Models.

The operation returns the species model and the comparison model now in use, with who set the
comparison and when. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="get_comparison_setting",
    query=True,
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
        Clause.result(
            (
                "The result holds the fields that its definition gives: current_species_model, "
                "comparison_model, set_by, set_at."
            ),
            ocl=(
                "Tuple{current_species_model = species.currentModel.id, comparison_model = "
                "species.comparisonModel.id, set_by = species.comparisonRecord().signedBy, set_at "
                "= species.comparisonRecord().madeAt}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
