"""The contract tests of list_survey_restore_conflicts, an operation of FieldRegister.

The operation lists what stops a deleted survey from coming back, each with a proposed fix. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="list_survey_restore_conflicts",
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
            "A survey with this identifier exists and is deleted (UC-35 V2.1).",
            ocl="surveys[survey]->notEmpty() and surveys[survey].deletedAt->notEmpty()",
            param="survey",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: kind, proposed_name, "
                "resolvable."
            ),
            ocl=(
                "if Survey.allInstances()->exists(s | s <> a and s.deletedAt->isEmpty() and s.name "
                "= a.name) then Sequence{Tuple{kind = #NameTaken, proposed_name = "
                "freeNameLike(a.name), resolvable = true}} else Sequence{} endif"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
