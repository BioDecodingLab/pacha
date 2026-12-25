"""The contract tests of export_analysis_inputs, an operation of Publication.

The coordinator writes the files for R that the request names to her destination, all together, and
PACHA keeps one signed release record of the export. The generator tools/contract_tests wrote this
file from the operation's design contract, so a change of the contract reaches the file only through
the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.publication.service import Publication
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Publication,
    operation="export_analysis_inputs",
    query=False,
    definitions=(
        Definition(
            "input_files",
            ocl="AnalysisInputKind.filesFor(request)",
            reads="own service: the files that get_analysis_input_files names",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role in force "
                "(UC-11 pre, UC-11 V3.2, D-190)."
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
                "The request names at least one kind of file, and its occasion length is above "
                "zero days (UC-11 V3.1, D-1114)."
            ),
            ocl="input_files->notEmpty() and request.occasion_length > 0",
            param="request",
        ),
        Clause.precondition(
            "P3",
            (
                "A password is given when the files carry the exact places (UC-11 V3.1, D-951, "
                "D-1002)."
            ),
            ocl="request.exact_places implies request.password->notEmpty()",
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            "The files stand at the destination together, or none of them does.",
            ocl=(
                "input_files->forAll(f | ExportDestinationPort.holds(request.destination, f)) or "
                "input_files->forAll(f | not ExportDestinationPort.holds(request.destination, f))"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            (
                "The export carries one signed record of the rule version and the record files it "
                "used (D-587, TC-12)."
            ),
            ocl=(
                "new_release.new_instance_of(ReleaseRecord) and "
                "new_release^set_consensus_rule_version(ConsensusRuleView.version()) and "
                "new_release^set_record_files_read(RecordFileView.used())"
            ),
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
