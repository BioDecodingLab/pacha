"""The contract tests of update_characteristic, an operation of Annotation.

An expert corrects the wording of a characteristic; every individual that carries it shows the new
wording. The generator tools/contract_tests wrote this file from the operation's design contract, so
a change of the contract reaches the file only through the generator; a coder's pull request never
changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation import errors
from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="update_characteristic",
    query=False,
    definitions=(
        Definition(
            "a_characteristic",
            ocl="characteristics[characteristic]",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the expert role (UC-49 pre).",
            ocl=(
                "PeopleView[expert]->notEmpty() and PeopleView[expert].rolesInForce->exists(r | r "
                "= #Expert)"
            ),
            param="expert",
        ),
        Clause.precondition(
            "P2",
            "A characteristic with this identifier exists (UC-49 V4.1).",
            ocl="characteristics[characteristic]->notEmpty()",
            param="characteristic",
        ),
        Clause.exception(
            "X1",
            errors.CharacteristicAlreadyListed,
            (
                "The list of the species already holds another characteristic with this wording "
                "(UC-49 V4.1)."
            ),
            ocl=(
                "characteristics->exists(c | c <> a_characteristic and c.species = "
                "a_characteristic.species and c.wording.holds(wording)) IMPLIES raise "
                "CharacteristicAlreadyListed"
            ),
        ),
        Clause.postcondition(
            "Q1",
            "The characteristic takes the corrected wording; the history keeps the earlier one.",
            ocl="a_characteristic^set_wording(wording)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
