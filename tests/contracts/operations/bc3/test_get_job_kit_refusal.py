"""The contract tests of get_job_kit_refusal, an operation of Models.

The operation returns why no job kit can be made: her account opens the coordinators' folder or the
third folder, or a model is for local use only. The generator tools/contract_tests wrote this file
from the operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="get_job_kit_refusal",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists (UC-29 pre).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.precondition(
            "P2",
            "Every model named exists (UC-29 V6.2, UC-32 V3.2, UC-33 V6.2, UC-33 E11.1).",
            ocl="models->forAll(m | models[m]->notEmpty())",
            param="models",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: reason, licence.",
            ocl=(
                "if accountOpensFolder(member, #CoordinatorsFolder) then Tuple{reason = "
                "#AccountOpensCoordinatorsFolder, licence = null} else if "
                "accountOpensFolder(member, #ThirdFolder) then Tuple{reason = "
                "#AccountOpensThirdFolder, licence = null} else models->any(m | "
                "models[m].localUseOnly)->collect(m | Tuple{reason = #ModelForLocalUseOnly, "
                "licence = m.licence}) endif endif"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
