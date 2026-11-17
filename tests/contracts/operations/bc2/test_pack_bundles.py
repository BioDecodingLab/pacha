"""The contract tests of pack_bundles, an operation of Synchronisation.

A coordinator's computer packs the record files of each past week not yet bundled into one bundle
for each folder. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Synchronisation,
    operation="pack_bundles",
    query=False,
    definitions=(
        Definition(
            "a_coordinator",
            ocl="people[coordinator]",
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
            "The actor holds the coordinator role in force (UC-10 V4.1).",
            ocl="people[coordinator].rolesInForce()->includes(#coordinator)",
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            (
                "One bundle exists for each folder and each past week not yet bundled; its "
                "fingerprint is recorded in a signed record (UC-10 V4.2)."
            ),
            ocl=(
                "unbundledWeeks()->forAll(w | folders->forAll(f | "
                "new_bundle.new_instance_of(Bundle) and new_bundle^add_folder(f) and "
                "new_bundle^set_hash(hashOf(w, f))))"
            ),
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
