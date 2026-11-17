"""The contract tests of get_next_package_version, an operation of Publication.

The operation returns the version number that a new version of the package would take. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.publication.service import Publication
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Publication,
    operation="get_next_package_version",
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
            "The actor holds the coordinator role in force (UC-11 V2.1).",
            ocl="PeopleView[coordinator].rolesInForce->includes(#coordinator)",
            param=None,
        ),
        Clause.precondition(
            "P3",
            "A published package with this identifier exists (UC-11 V2.1).",
            ocl="PackageView[new_version_of]->notEmpty()",
            param="new_version_of",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: version.",
            ocl="PackageView[new_version_of].nextVersionNumber()",
        ),
    ),
)

TestContract = CONTRACT.tests()
