"""The contract tests of undo_survey_restore, an operation of FieldRegister.

The coordinator undoes the restore of a survey and its fixes in one act, until a change, an added or
removed deployment, or an export depends on it. The generator tools/contract_tests wrote this file
from the operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register import errors
from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="undo_survey_restore",
    query=False,
    definitions=(
        Definition(
            "a_survey",
            ocl="surveys[survey]",
            reads="own store",
        ),
        Definition(
            "beforeRestore",
            ocl="the survey's record that the restore superseded",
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
            "A survey with this identifier exists and is not deleted (UC-35 V2.4c).",
            ocl="surveys[survey]->notEmpty() and surveys[survey].deletedAt->isEmpty()",
            param="survey",
        ),
        Clause.precondition(
            "P3",
            "The survey was restored, and no undo has reversed that restore (UC-35 V2.4a).",
            ocl="restoreStands(a_survey)",
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.RestoreUndoBlocked,
            "A record made after the restore depends on it (UC-35 V2.4b, D-674, D-711).",
            ocl="restoreHasDependents(a_survey) IMPLIES raise RestoreUndoBlocked",
        ),
        Clause.postcondition(
            "Q1",
            "The survey is deleted again, with the time of its first deletion.",
            ocl="a_survey^set_deletedAt(beforeRestore.deletedAt)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The survey takes back the name it had before the fix.",
            ocl="a_survey^set_name(beforeRestore.name)",
            guard="the restore changed the name",
        ),
    ),
)

TestContract = CONTRACT.tests()
