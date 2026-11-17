"""The contract tests of restore_survey, an operation of FieldRegister.

The coordinator restores a deleted survey after she accepts or changes the fix that PACHA proposed
for a name conflict. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register import errors
from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="restore_survey",
    query=False,
    definitions=(
        Definition(
            "a_survey",
            ocl="surveys[survey]",
            reads="own store",
        ),
        Definition(
            "name_after_fixes",
            ocl=(
                "if fixes->exists(f | f.survey_name->notEmpty()) then fixes->any(f | "
                "f.survey_name->notEmpty()).survey_name else a_survey.name endif"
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
            "A survey with this identifier exists and is deleted (UC-35 V2.3).",
            ocl="surveys[survey]->notEmpty() and surveys[survey].deletedAt->notEmpty()",
            param="survey",
        ),
        Clause.exception(
            "X1",
            errors.RestoreConflictUnresolved,
            (
                "A conflict recorded since the deletion remains after the fixes (UC-35 V2.2, UC-35 "
                "E1, D-674)."
            ),
            ocl=(
                "Survey.allInstances()->exists(s | s <> a_survey and s.deletedAt->isEmpty() and "
                "s.name = name_after_fixes) IMPLIES raise RestoreConflictUnresolved"
            ),
        ),
        Clause.postcondition(
            "Q1",
            (
                "The survey leaves the deleted list, and its deployments count through it again; "
                "those deleted since stay out (D-674, D-390)."
            ),
            ocl="a_survey^set_deletedAt(None)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The survey takes the other name she accepted, when a new survey now uses its name.",
            ocl="a_survey^set_name(name_after_fixes)",
            guard="a fix gives another name",
        ),
    ),
)

TestContract = CONTRACT.tests()
