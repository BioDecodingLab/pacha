"""The contract tests of get_signed_in_person, an operation of Synchronisation.

The operation returns the person who uses PACHA on this computer, with her organisation and roles.
The generator tools/contract_tests wrote this file from the operation's design contract, so a change
of the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Synchronisation,
    operation="get_signed_in_person",
    query=True,
    definitions=(
        Definition(
            "the_org",
            ocl="organisation",
            reads="own store; one organisation for each local store",
        ),
        Definition(
            "held",
            ocl=(
                "people->select(q | q.computerKeys->exists(k | not k.revoked and "
                "SecretStore.holds(k.computer_key)))"
            ),
            reads="own store and the secure store of this login",
        ),
        Definition(
            "named",
            ocl="people->any(q | q.contact = SecretStore.loginAccount())",
            reads="own store and the secure store of this login",
        ),
    ),
    clauses=(
        Clause.result(
            (
                "The result holds the fields that its definition gives: organisation, "
                "organisation_name, person, display_name, roles, this_computer."
            ),
            ocl=(
                "let p = if named.oclIsUndefined() then (if held->size() = 1 then held->any(true) "
                "else null endif) else (if held->includes(named) then named else null endif) endif "
                "in if the_org.oclIsUndefined() or p.oclIsUndefined() or "
                "p.displayName.oclIsUndefined() then None else Tuple{organisation = the_org.id, "
                "organisation_name = the_org.name, person = p.id, display_name = p.displayName, "
                "roles = p.rolesInForce(), this_computer = p.computerKeys->any(k | not k.revoked "
                "and SecretStore.holds(k.computer_key)).computer_key} endif"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
