"""The contract tests of found_organisation, an operation of Synchronisation.

The founder creates the organisation with its folder, its first coordinator and its signed founding
record. The generator tools/contract_tests wrote this file from the operation's design contract, so
a change of the contract reaches the file only through the generator; a coder's pull request never
changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Synchronisation,
    operation="found_organisation",
    query=False,
    definitions=(
        Definition(
            "the_place",
            ocl="StorageProviderPort.placesFor(founder)->any(p | p.place = place)",
            reads="the storage place she picked",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "The storage account of the access is one the storage confirmed for her, or none "
                "where the storage has no accounts (UC-46 main.1, UC-46 E2)."
            ),
            ocl="founder.account->isEmpty() or StorageAccountView[founder.account]->notEmpty()",
            param="founder",
        ),
        Clause.precondition(
            "P2",
            (
                "The place is one of the places the storage offers for the organisation's folders "
                "(UC-46 main.1, UC-46 E2.3)."
            ),
            ocl="the_place->notEmpty()",
            param="place",
        ),
        Clause.precondition(
            "P3",
            (
                "The organisation's name, her full name and her display name are not empty (UC-46 "
                "E10, UC-46 main.3, D-811)."
            ),
            ocl=(
                "details.organisation_name <> '' and details.full_name <> '' and "
                "details.display_name <> ''"
            ),
            param=None,
        ),
        Clause.precondition(
            "P4",
            (
                "No folder with the organisation's name in the place holds a founding record, or "
                "the folder does not exist (UC-46 E12, UC-46 main.3)."
            ),
            ocl="FolderCheck.of(founder, place, details.organisation_name).state = #Free",
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            "A new organisation exists, with its default settings.",
            ocl="new_org.new_instance_of(Organisation)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            (
                "The organisation has the name the founder wrote; PACHA names the folder «PACHA · "
                "name» after it (D-779)."
            ),
            ocl="new_org^set_name(details.organisation_name)",
            guard=None,
        ),
        Clause.postcondition(
            "Q5",
            "The founder's person record exists.",
            ocl="new_person.new_instance_of(Person)",
            guard=None,
        ),
        Clause.postcondition(
            "Q6",
            "The person has her full name.",
            ocl="new_person^set_fullName(details.full_name)",
            guard=None,
        ),
        Clause.postcondition(
            "Q7",
            "The person has her contact.",
            ocl="new_person^set_contact(details.contact)",
            guard=None,
        ),
        Clause.postcondition(
            "Q8",
            "The person has her display name.",
            ocl="new_person^set_displayName(details.display_name)",
            guard=None,
        ),
        Clause.postcondition(
            "Q9",
            (
                "Her language starts as the language of this computer when it is Spanish or "
                "English, and English otherwise."
            ),
            ocl="new_person^set_language(LocalSettings.computerLanguage())",
            guard=None,
        ),
        Clause.postcondition(
            "Q10",
            "She belongs to the new organisation.",
            ocl="new_person^add_organisation(new_org)",
            guard=None,
        ),
        Clause.postcondition(
            "Q11",
            "A role grant exists for her.",
            ocl="new_grant.new_instance_of(RoleGrant)",
            guard=None,
        ),
        Clause.postcondition(
            "Q12",
            "The grant gives the coordinator role.",
            ocl="new_grant^set_role(#coordinator)",
            guard=None,
        ),
        Clause.postcondition(
            "Q13",
            "The grant is valid from now with no end.",
            ocl="new_grant^set_validity(openFrom(TrustedClock.now()))",
            guard=None,
        ),
        Clause.postcondition(
            "Q14",
            "The grant belongs to the founder.",
            ocl="new_grant^add_person(new_person)",
            guard=None,
        ),
        Clause.postcondition(
            "Q15",
            "The key of the founder's computer is registered under her record.",
            ocl="new_key.new_instance_of(ComputerKey) and new_key^add_person(new_person)",
            guard=None,
        ),
        Clause.postcondition(
            "Q16",
            (
                "The founder has a spare key that countersigns a new key of hers once every "
                "trusted coordinator's computer is gone (D-1004)."
            ),
            ocl="new_spare.new_instance_of(SpareKey) and new_spare^add_person(new_person)",
            guard=None,
        ),
        Clause.postcondition(
            "Q17",
            (
                "The founding record names the organisation and its first coordinator by "
                "identifier and carries the first trusted key (D-770, D-954)."
            ),
            ocl=(
                "new_founding.new_instance_of(FoundingRecord) and "
                "new_founding^add_organisation(new_org) and new_founding^add_computer_key(new_key)"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q18",
            (
                "With a storage account, the founding record carries the organisation's client; on "
                "a network drive it carries none (D-772, D-812)."
            ),
            ocl="new_client.new_instance_of(StorageClient) and new_founding^add_client(new_client)",
            guard="founder.client->notEmpty()",
        ),
        Clause.postcondition(
            "Q19",
            (
                "Members can paste a join code that carries the client and the fingerprint of the "
                "founding record."
            ),
            ocl="new_join.new_instance_of(JoinCode) and new_join^add_organisation(new_org)",
            guard="founder.client->notEmpty()",
        ),
    ),
)

TestContract = CONTRACT.tests()
