"""The contract tests of get_effort_report_files, an operation of FieldRegister.

The operation returns the files that hold the effort report of the scope and period: a PDF to read
and a spreadsheet to reuse. The generator tools/contract_tests wrote this file from the operation's
design contract, so a change of the contract reaches the file only through the generator; a coder's
pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=FieldRegister,
    operation="get_effort_report_files",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-22 pre).",
            ocl="PeopleView[expert]->notEmpty()",
            param="expert",
        ),
        Clause.precondition(
            "P2",
            "The survey and every deployment of the scope exist (UC-22 V2.1).",
            ocl=(
                "(scope.survey->notEmpty() implies surveys[scope.survey]->notEmpty()) and "
                "scope.deployments->forAll(x | deployments[x]->notEmpty())"
            ),
            param="scope",
        ),
        Clause.precondition(
            "P3",
            "An effort report exists for the scope and period (UC-22 V2.1).",
            ocl="get_effort_report(expert, scope, period, evidence_level)->notEmpty()",
            param=None,
        ),
        Clause.result(
            "The result holds the fields that its definition gives: pdf, spreadsheet, stamp.",
            ocl=(
                "let r = get_effort_report(expert, scope, period, evidence_level) in Tuple{pdf = "
                "pdfOf(r), spreadsheet = spreadsheetOf(r), stamp = stampOf(r)}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
