"""The contract tests of get_storage_client, an operation of Synchronisation.

The operation returns the organisation's client in force, with its storage and its secret's expiry
day. The generator tools/contract_tests wrote this file from the operation's design contract, so a
change of the contract reaches the file only through the generator; a coder's pull request never
changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Synchronisation,
    operation="get_storage_client",
    query=True,
    definitions=(
        Definition(
            "the_org",
            ocl="organisation",
            reads="own store; one organisation for each local store",
        ),
        Definition(
            "a_founding",
            ocl="FoundingRecord.allInstances()->any(f | f.organisation = the_org.id)",
            reads="own store",
        ),
        Definition(
            "a_replacement",
            ocl=(
                "ClientRecord.allInstances()->select(r | r.organisation = the_org.id)->sortedBy(r "
                "| r.id)->last()"
            ),
            reads=(
                "own store; the newest client record, undefined while no coordinator replaced the "
                "client"
            ),
        ),
        Definition(
            "the_client",
            ocl=(
                "if a_replacement.oclIsUndefined() then a_founding.client else "
                "a_replacement.client endif"
            ),
            reads="own store; the client in force (Q1 of replace_storage_client)",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-46 pre).",
            ocl="people[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "The actor holds the coordinator role in force (UC-46 V3.1).",
            ocl="people[coordinator].rolesInForce()->includes(#coordinator)",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: storage, client_id, "
                "audience, secret_expiry."
            ),
            ocl=(
                "if a_founding.oclIsUndefined() or a_founding.client.oclIsUndefined() then None "
                "else Tuple{storage = organisationFolder.storage, client_id = "
                "the_client.client_id, audience = the_client.audience, secret_expiry = "
                "the_client.secret_expiry} endif"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
