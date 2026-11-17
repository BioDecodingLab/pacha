"""The contract tests of get_person_invitation, an operation of Synchronisation.

The operation returns the invitation that the coordinator sends to the contact. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Synchronisation,
    operation="get_person_invitation",
    query=True,
    definitions=(
        Definition(
            "the_org",
            ocl="organisation",
            reads="own store; one organisation for each local store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-36 pre).",
            ocl="people[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            (
                "A person who carries this contact exists, recorded by the coordinator (UC-36 "
                "main-create.2, UC-36 V11.1)."
            ),
            ocl="people->exists(p | p.contact = contact)",
            param=None,
        ),
        Clause.precondition(
            "P3",
            "The actor holds the coordinator role in force (UC-36 main-create.2).",
            ocl="people[coordinator].rolesInForce()->includes(#coordinator)",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: person, full_name, roles, "
                "status, shared_folders, join_code."
            ),
            ocl=(
                "let p = people->any(q | q.contact = contact) in Tuple{person = p.id, full_name = "
                "p.fullName, roles = p.rolesInForce(), status = p.status, shared_folders = "
                "p.rolesInForce()->collect(r | foldersOf(r))->asSet(), join_code = if "
                "the_org.storageNeedsJoinCode() then JoinCode.of(the_org) else None endif}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
