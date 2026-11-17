"""The contract tests of get_join_code, an operation of Synchronisation.

The operation returns the join code that members paste at Sign up; it carries the client and the
fingerprint of the founding record. The generator tools/contract_tests wrote this file from the
operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Synchronisation,
    operation="get_join_code",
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
            "A person with this identifier exists in the organisation (UC-46 pre).",
            ocl="people[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "The actor holds the coordinator role in force (UC-46 V3.2).",
            ocl="people[coordinator].rolesInForce()->includes(#coordinator)",
            param=None,
        ),
        Clause.result(
            "The result holds the fields that its definition gives: code.",
            ocl="JoinCode.of(the_org).text()",
        ),
    ),
)

TestContract = CONTRACT.tests()
