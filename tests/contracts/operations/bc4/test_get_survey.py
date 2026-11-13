"""The contract tests of get_survey, an operation of FieldRegister.

The operation returns one survey with its area, contributors, deployments and trap-nights; what a
role sees follows the survey's rules. The generator tools/contract_tests wrote this file from the
operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="get_survey",
    query=True,
    definitions=(
        Definition(
            "a",
            ocl="surveys[survey]",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-35 pre).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.precondition(
            "P2",
            (
                "A survey with this identifier exists (UC-35 main-update.2, UC-35 main-retrieve.1, "
                "UC-35 V2.4, UC-35 V3.4, UC-35 E5.1)."
            ),
            ocl="surveys[survey]->notEmpty()",
            param="survey",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: survey, code, name, "
                "period, design, state, area, contributors, deployments, trap_nights, species."
            ),
            ocl="detailOfSurvey(a)",
        ),
    ),
)

TestContract = CONTRACT.tests()
