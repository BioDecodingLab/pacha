"""The contract tests of create_person, an operation of Synchronisation.

The coordinator records a person with her roles and specialty, so that her sign-up can match her
storage account. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation import errors
from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Synchronisation,
    operation="create_person",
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
            "The actor holds the coordinator role in force (UC-36 main-create.1).",
            ocl="people[coordinator].rolesInForce()->includes(#coordinator)",
            param=None,
        ),
        Clause.precondition(
            "P3",
            (
                "Every taxonomic group of the specialty exists in the organisation's species list "
                "(UC-36 main-create.1, D-768)."
            ),
            ocl="person.specialty->forAll(g | TaxonomicGroupView[g]->notEmpty())",
            param="person",
        ),
        Clause.precondition(
            "P4",
            "The full name and the contact are not empty (UC-36 E5).",
            ocl="person.full_name <> '' and person.contact <> ''",
            param=None,
        ),
        Clause.precondition(
            "P5",
            (
                "The roles hold no specialist, which is granted apart with its end date (UC-36 "
                "main-create.1, UC-36 V2)."
            ),
            ocl="person.roles->excludes(#specialist)",
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.ContactAlreadyRegistered,
            "A person with the same storage account already exists, whatever her name (UC-36 E1).",
            ocl=(
                "people->exists(p | p.contact = person.contact) IMPLIES raise "
                "ContactAlreadyRegistered"
            ),
        ),
        Clause.postcondition(
            "Q1",
            "A new person exists.",
            ocl="new_person.new_instance_of(Person)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The person has the full name the coordinator gave.",
            ocl="new_person^set_fullName(person.full_name)",
            guard=None,
        ),
        Clause.postcondition(
            "Q3",
            "The person has the contact the coordinator gave.",
            ocl="new_person^set_contact(person.contact)",
            guard=None,
        ),
        Clause.postcondition(
            "Q4",
            (
                "The language starts as the language of this computer when it is Spanish or "
                "English, and English otherwise."
            ),
            ocl="new_person^set_language(LocalSettings.computerLanguage())",
            guard=None,
        ),
        Clause.postcondition(
            "Q5",
            "The person belongs to the organisation.",
            ocl="new_person^add_organisation(the_org)",
            guard=None,
        ),
        Clause.postcondition(
            "Q6",
            "The person holds each taxonomic group of her specialty.",
            ocl="new_person^add_specialties(g)",
            guard="person.specialty->notEmpty()",
        ),
        Clause.postcondition(
            "Q7",
            "One role grant exists for each role the coordinator gave.",
            ocl="person.roles->forAll(r | new_grant.new_instance_of(RoleGrant))",
            guard=None,
        ),
        Clause.postcondition(
            "Q8",
            "Each grant holds its role r.",
            ocl="new_grant^set_role(r)",
            guard=None,
        ),
        Clause.postcondition(
            "Q9",
            (
                "Each grant is valid from now with no end, since only a specialist grant has an "
                "end date (I-02)."
            ),
            ocl="new_grant^set_validity(openFrom(TrustedClock.now()))",
            guard=None,
        ),
        Clause.postcondition(
            "Q10",
            "Each grant belongs to the new person.",
            ocl="new_grant^add_person(new_person)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
