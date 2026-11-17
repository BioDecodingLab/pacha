"""The contract tests of get_experts_check_setting, an operation of Annotation.

The operation returns the setting of the experts' check in force. The generator tools/contract_tests
wrote this file from the operation's design contract, so a change of the contract reaches the file
only through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_experts_check_setting",
    query=True,
    definitions=(
        Definition(
            "the_organisation",
            ocl="PeopleView[coordinator].organisation",
            reads="BC2 view",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the coordinator role (UC-47 pre).",
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->exists(r | r = #Coordinator)"
            ),
            param="coordinator",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: triggers, "
                "final_sequences_needed, experts, sequences."
            ),
            ocl=(
                "Tuple{triggers = checkSetting(the_organisation).triggers, final_sequences_needed "
                "= checkSetting(the_organisation).finalSequencesNeeded, experts = "
                "checkSetting(the_organisation).experts, sequences = "
                "the_organisation.expertsCheckSize}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
