"""The contract tests of get_survey_period_check, an operation of FieldRegister.

The operation returns whether the deployment's dates fall inside each survey's period, and how many
of its nights fall outside all of them. The generator tools/contract_tests wrote this file from the
operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="get_survey_period_check",
    query=True,
    definitions=(
        Definition(
            "surveyList",
            ocl="surveys->collect(s | surveys[s])",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-13 pre, "
                "QA-5)."
            ),
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->includes(#coordinator)"
            ),
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "Every survey exists (UC-13 E5.1).",
            ocl="surveys->forAll(s | surveys[s]->notEmpty())",
            param="surveys",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: survey_periods, "
                "nights_outside_all_surveys."
            ),
            ocl=(
                "Tuple{survey_periods = surveyList->collect(s | Tuple{survey = s.id, survey_name = "
                "s.name, period = s.period}), nights_outside_all_surveys = nightsOutside(start, "
                "end, surveyList)}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
