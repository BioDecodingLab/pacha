"""The contract tests of delete_survey, an operation of FieldRegister.

The coordinator deletes a survey and keeps its record for restoring; its deployments keep the
reference and stop counting through it. The generator tools/contract_tests wrote this file from the
operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register import errors
from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="delete_survey",
    query=False,
    definitions=(
        Definition(
            "a_survey",
            ocl="surveys[survey]",
            reads="own store",
        ),
        Definition(
            "grouped",
            ocl="a_survey.deployments->select(x | x.deletedAt->isEmpty())",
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
                "A survey with this identifier exists and is not deleted (UC-35 main-delete.1, "
                "UC-35 E2.2)."
            ),
            ocl="surveys[survey]->notEmpty() and surveys[survey].deletedAt->isEmpty()",
            param="survey",
        ),
        Clause.exception(
            "X1",
            errors.WarningNotConfirmed,
            (
                "The survey groups deployments and the warning is not confirmed (UC-35 E2, D-608, "
                "D-609)."
            ),
            ocl="(grouped->notEmpty() and not warning_confirmed) IMPLIES raise WarningNotConfirmed",
        ),
        Clause.postcondition(
            "Q1",
            (
                "The survey keeps the time of its deletion and leaves the lists; its deployments "
                "keep the reference (D-228, D-608)."
            ),
            ocl="a_survey^set_deletedAt(TrustedClock.now())",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
