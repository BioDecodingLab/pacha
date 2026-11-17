"""The contract tests of get_first_synchronisation_plan, an operation of Synchronisation.

The operation returns what the first synchronisation on this computer will download. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Synchronisation,
    operation="get_first_synchronisation_plan",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-10 pre).",
            ocl="people[member]->notEmpty()",
            param="member",
        ),
        Clause.precondition(
            "P2",
            "This computer has not synchronised before (UC-10 V2).",
            ocl="not ExchangeLog.hasSucceeded()",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: computer_key, "
                "volume_to_receive, time_to_receive."
            ),
            ocl=(
                "Tuple{computer_key = ComputerKey.ofThisComputer(people[member]).computer_key, "
                "volume_to_receive = StorageProviderPort.sizeToReceive(people[member]), "
                "time_to_receive = StorageProviderPort.timeToReceive(people[member])}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
