"""The contract tests of get_opened_view, an operation of Publication.

The operation returns a kept view with the filters that no longer apply. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.publication.service import Publication
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Publication,
    operation="get_opened_view",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-21 pre).",
            ocl="PeopleView[expert]->notEmpty()",
            param="expert",
        ),
        Clause.precondition(
            "P2",
            "The actor holds the expert role in force (UC-21 E5.1).",
            ocl="PeopleView[expert].rolesInForce->includes(#expert)",
            param=None,
        ),
        Clause.precondition(
            "P3",
            "The expert keeps a view of this name (UC-21 E5.1).",
            ocl="NamedView.of(expert)->exists(x | x.name = name)",
            param="name",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: filters, not_applied.",
            ocl=(
                "let v = NamedView.of(expert)->any(x | x.name = name) in Tuple{filters = "
                "v.filters.stillApplying(), not_applied = v.filters.notApplying()}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
