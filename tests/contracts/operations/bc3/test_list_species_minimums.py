"""The contract tests of list_species_minimums, an operation of Models.

The operation lists the species minimums of test tracks in force, each with the value it replaces,
its signer and the default. The generator tools/contract_tests wrote this file from the operation's
design contract, so a change of the contract reaches the file only through the generator; a coder's
pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="list_species_minimums",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the expert role (UC-25 pre).",
            ocl=(
                "PeopleView[expert]->notEmpty() and PeopleView[expert].rolesInForce->exists(r | r "
                "= #Expert)"
            ),
            param="expert",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: species, minimum, "
                "replaces, signed_by, signed_at, default."
            ),
            ocl=(
                "acceptanceTargets->select(t | t.kind = #MinimumTestTracksForF1 and "
                "t.species->notEmpty() and t.replacedBy->isEmpty())->collect(t | Tuple{species = "
                "t.species.id, minimum = t.line, replaces = t.replaces.line, signed_by = "
                "t.signedBy.id, signed_at = t.signedAt, default = defaultMinimum()})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
