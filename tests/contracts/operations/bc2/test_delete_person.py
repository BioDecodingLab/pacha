"""The contract tests of delete_person, an operation of Synchronisation.

The coordinator deletes a person who holds no records beyond her sign-up and her computers' keys.
The generator tools/contract_tests wrote this file from the operation's design contract, so a change
of the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation import errors
from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Synchronisation,
    operation="delete_person",
    query=False,
    definitions=(
        Definition(
            "a_person",
            ocl="people[person]",
            reads="own store",
        ),
        Definition(
            "a_coordinator",
            ocl="people[coordinator]",
            reads="own store",
        ),
        Definition(
            "records_signed",
            ocl="Record.allInstances()->select(r | r.author = person)",
            reads="own store",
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
            "A person with this identifier exists in the organisation (UC-36 pre).",
            ocl="people[person]->notEmpty()",
            param="person",
        ),
        Clause.precondition(
            "P3",
            "The actor holds the coordinator role in force (UC-36 main-delete.1).",
            ocl="people[coordinator].rolesInForce()->includes(#coordinator)",
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.PersonHoldsRecords,
            (
                "Something points at the person beyond her own sign-up and her computers' keys "
                "(UC-36 E2)."
            ),
            ocl=(
                "records_signed->reject(r | r.isSignUp() or r.isComputerKey())->notEmpty() IMPLIES "
                "raise PersonHoldsRecords"
            ),
        ),
        Clause.exception(
            "X2",
            errors.OwnChangeNeedsAnotherCoordinator,
            "The coordinator selected herself while another active coordinator exists (UC-36 E6).",
            ocl=(
                "coordinator = person and people->exists(p | p.id <> person and p.status = #Active "
                "and p.rolesInForce()->includes(#coordinator)) IMPLIES raise "
                "OwnChangeNeedsAnotherCoordinator"
            ),
        ),
        Clause.exception(
            "X3",
            errors.LastActiveCoordinator,
            (
                "The deletion would leave the organisation without an active coordinator (UC-36 "
                "E9, UC-36 main-delete.1)."
            ),
            ocl=(
                "people->select(p | p.id <> person and p.status = #Active and "
                "p.rolesInForce()->includes(#coordinator))->isEmpty() IMPLIES raise "
                "LastActiveCoordinator"
            ),
        ),
        Clause.postcondition(
            "Q1",
            (
                "The person no longer exists; the destruction is a record of removal and nothing "
                "is deleted in place (D-228)."
            ),
            ocl="a_person^destroy()",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            (
                "Her person files are erased, and a signed note of their erasure goes into the "
                "records."
            ),
            ocl="a_file^destroy()",
            guard=None,
        ),
        Clause.postcondition(
            "Q3",
            "The text of her display-name records is blanked and their fingerprints stay.",
            ocl="new_blanking.new_instance_of(BlankingAct) and new_blanking^add_person(a_person)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
