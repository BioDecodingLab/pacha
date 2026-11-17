"""The contract tests of replace_storage_client, an operation of Synchronisation.

A coordinator replaces the organisation's client by signing a client record. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Synchronisation,
    operation="replace_storage_client",
    query=False,
    definitions=(
        Definition(
            "a_coordinator",
            ocl="people[coordinator]",
            reads="own store",
        ),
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
        Clause.precondition(
            "P3",
            (
                "The new client carries a client identifier and passes PACHA's check (UC-46 V3.1, "
                "UC-46 V3.2, UC-46 E11)."
            ),
            ocl="client.client_id <> '' and ClientCheck.of(client).problems->isEmpty()",
            param="client",
        ),
        Clause.postcondition(
            "Q1",
            (
                "A client record signed by the coordinator replaces the client in the founding "
                "record; the founding record itself stays as it is (TC-15)."
            ),
            ocl="a_founding^replace_client(client)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
