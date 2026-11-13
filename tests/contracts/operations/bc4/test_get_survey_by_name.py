"""The contract tests of get_survey_by_name, an operation of FieldRegister.

The operation returns the survey that carries the name, which is unique among the surveys that are
not deleted. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="get_survey_by_name",
    query=True,
    definitions=(
        Definition(
            "a",
            ocl=(
                "Survey.allInstances()->select(s | s.deletedAt->isEmpty() and s.name = "
                "name)->any(true)"
            ),
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-35 pre, "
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
            (
                "A survey that is not deleted carries the name (UC-35 main-create.2, UC-35 E1.1, "
                "I-82)."
            ),
            ocl="Survey.allInstances()->exists(s | s.deletedAt->isEmpty() and s.name = name)",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: survey, code, name, "
                "period, design, state, area, contributors, deployments, trap_nights, species."
            ),
            ocl=(
                "detailOfSurvey(Survey.allInstances()->select(s | s.deletedAt->isEmpty() and "
                "s.name = name)->any(true))"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
