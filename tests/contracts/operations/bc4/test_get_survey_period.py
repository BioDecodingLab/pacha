"""The contract tests of get_survey_period, an operation of FieldRegister.

The operation returns the period of a survey. The generator tools/contract_tests wrote this file
from the operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="get_survey_period",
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
            "A person with this identifier exists in the organisation (UC-23 pre).",
            ocl="PeopleView[expert]->notEmpty()",
            param="expert",
        ),
        Clause.precondition(
            "P2",
            "A survey with this identifier exists (UC-23 E7.1).",
            ocl="surveys[survey]->notEmpty()",
            param="survey",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: start, end.",
            ocl="a.period",
        ),
    ),
)

TestContract = CONTRACT.tests()
