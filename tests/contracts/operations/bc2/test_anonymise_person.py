"""The contract tests of anonymise_person, an operation of Synchronisation.

The coordinator erases the name and contact of an inactive person and keeps her work under the
anonymised record. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation import errors
from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Synchronisation,
    operation="anonymise_person",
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
            "The actor holds the coordinator role in force (UC-36 main-update.1b).",
            ocl="people[coordinator].rolesInForce()->includes(#coordinator)",
            param=None,
        ),
        Clause.precondition(
            "P4",
            "The person is inactive (UC-36 E7).",
            ocl="a_person.status = #Inactive",
            param=None,
        ),
        Clause.precondition(
            "P5",
            (
                "The coordinator saw the warning of every destructive effect and confirmed it "
                "(UC-36 main-update.1a, UC-36 main-update.1b)."
            ),
            ocl="warningConfirmed",
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.PersonChangedMeanwhile,
            (
                "Another coordinator changed the person after the version this coordinator read "
                "(UC-36 E8)."
            ),
            ocl="a_person.supersededSince(readVersion) IMPLIES raise PersonChangedMeanwhile",
        ),
        Clause.postcondition(
            "Q1",
            "The person is marked anonymised, and her records keep naming her by identifier.",
            ocl="a_person^set_anonymised(true)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "Her full name is gone.",
            ocl="a_person^set_fullName(null)",
            guard=None,
        ),
        Clause.postcondition(
            "Q3",
            "Her contact is gone.",
            ocl="a_person^set_contact(null)",
            guard=None,
        ),
        Clause.postcondition(
            "Q4",
            "Her display name is gone from the person.",
            ocl="a_person^set_displayName(null)",
            guard=None,
        ),
        Clause.postcondition(
            "Q5",
            "A blanking act exists for the person, so the record series still checks.",
            ocl="new_blanking.new_instance_of(BlankingAct) and new_blanking^add_person(a_person)",
            guard=None,
        ),
        Clause.postcondition(
            "Q6",
            (
                "Her person files are erased, and a signed note of their erasure goes into the "
                "records so that every computer deletes its copy."
            ),
            ocl="a_file^destroy()",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
