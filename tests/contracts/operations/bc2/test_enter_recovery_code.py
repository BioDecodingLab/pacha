"""The contract tests of enter_recovery_code, an operation of Synchronisation.

The coordinator types the recovery code, so that her spare key countersigns the registration of her
new computer key. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation import errors
from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Synchronisation,
    operation="enter_recovery_code",
    query=False,
    definitions=(
        Definition(
            "a_coordinator",
            ocl="people[coordinator]",
            reads="own store",
        ),
        Definition(
            "a_spare",
            ocl="SpareKey.allInstances()->any(s | s.person = coordinator)",
            reads="own store",
        ),
        Definition(
            "a_new_key",
            ocl=(
                "ComputerKey.allInstances()->any(k | k.person = coordinator and not "
                "k.isCountersigned())"
            ),
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-10 pre).",
            ocl="people[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            (
                "The registration of her new computer key waits and no trusted coordinator's "
                "computer can countersign it (UC-10 E30, UC-10 E30.1)."
            ),
            ocl=(
                "ComputerKey.allInstances()->exists(k | k.person = coordinator and not "
                "k.isCountersigned())"
            ),
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.RecoveryCodeNotRecognised,
            "The recovery code does not spell the spare key of the coordinator (UC-10 E30.2).",
            ocl="not a_spare.spells(recovery_code) IMPLIES raise RecoveryCodeNotRecognised",
        ),
        Clause.postcondition(
            "Q1",
            (
                "The registration of her new key carries the countersignature of her spare key, "
                "and every computer applies the acts that waited (UC-10 E30.3, E30.4; D-1004)."
            ),
            ocl=(
                "new_countersignature.new_instance_of(Countersignature) and "
                "new_countersignature^add_key(a_new_key) and "
                "new_countersignature^add_signedBy(a_spare)"
            ),
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
