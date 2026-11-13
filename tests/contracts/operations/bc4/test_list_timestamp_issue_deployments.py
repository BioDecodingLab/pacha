"""The contract tests of list_timestamp_issue_deployments, an operation of FieldRegister.

The operation lists the deployments of the survey whose timestamps cannot be trusted over some
spans. The generator tools/contract_tests wrote this file from the operation's design contract, so a
change of the contract reaches the file only through the generator; a coder's pull request never
changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="list_timestamp_issue_deployments",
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
            "A survey with this identifier exists (UC-23 E3.1).",
            ocl="surveys[survey]->notEmpty()",
            param="survey",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: deployment, "
                "unrecoverable_spans."
            ),
            ocl=(
                "a.deployments->select(x | x.deletedAt->isEmpty() and "
                "x.timestampIssues)->collect(x | Tuple{deployment = x.id, unrecoverable_spans = "
                "unrecoverableSpans(x, period)})->asSet()"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
