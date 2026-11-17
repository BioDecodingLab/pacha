"""The contract tests of get_analysis_inputs, an operation of Publication.

The operation returns the analysis input files written to the destination. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.publication.service import Publication
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Publication,
    operation="get_analysis_inputs",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-11 pre).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "The actor holds the coordinator role in force (UC-11 V3.2).",
            ocl="PeopleView[coordinator].rolesInForce->includes(#coordinator)",
            param=None,
        ),
        Clause.precondition(
            "P3",
            "The destination holds analysis input files written by this computer (UC-11 V3.2).",
            ocl="destination <> ''",
            param=None,
        ),
        Clause.result(
            "The result holds the fields that its definition gives: files, release_record.",
            ocl=(
                "Tuple{files = ExportDestinationPort.analysisFilesAt(destination), release_record "
                "= ReleaseRecord.of(destination)}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
