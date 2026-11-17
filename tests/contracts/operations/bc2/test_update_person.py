"""The contract tests of update_person, an operation of Synchronisation.

The coordinator grants or removes roles, changes a specialty, or sets a person inactive or active
again. The generator tools/contract_tests wrote this file from the operation's design contract, so a
change of the contract reaches the file only through the generator; a coder's pull request never
changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation import errors
from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Synchronisation,
    operation="update_person",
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
            "The actor holds the coordinator role in force (UC-36 main-update.1).",
            ocl="people[coordinator].rolesInForce()->includes(#coordinator)",
            param=None,
        ),
        Clause.precondition(
            "P4",
            (
                "Every taxonomic group named in the changes exists in the organisation's species "
                "list (UC-36 main-update.1, UC-36 V2.1, D-768)."
            ),
            ocl=(
                "(changes.specialty->union(changes.roles_to_grant.specialty))->forAll(g | "
                "TaxonomicGroupView[g]->notEmpty())"
            ),
            param="changes",
        ),
        Clause.precondition(
            "P5",
            (
                "A role to remove is held by the person, and a specialist grant carries its end "
                "date and both time limits (UC-36 main-update.1, UC-36 V2.1, I-02)."
            ),
            ocl=(
                "changes.roles_to_remove->forAll(r | a_person.rolesInForce()->includes(r)) and "
                "changes.roles_to_grant->select(g | g.role = #specialist)->forAll(g | "
                "g.ends_on->notEmpty() and g.escalation_days->notEmpty() and "
                "g.review_batch_days->notEmpty())"
            ),
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.PersonHoldsOpenAssignment,
            (
                "The person to set inactive holds an assignment that is Issued or Being worked "
                "(UC-36 E3)."
            ),
            ocl=(
                "changes.status = #Inactive and AssignmentView.openOf(person)->notEmpty() IMPLIES "
                "raise PersonHoldsOpenAssignment"
            ),
        ),
        Clause.exception(
            "X2",
            errors.OwnChangeNeedsAnotherCoordinator,
            (
                "The coordinator selected herself to set inactive or strip of the coordinator role "
                "while another active coordinator exists (UC-36 E6)."
            ),
            ocl=(
                "coordinator = person and (changes.status = #Inactive or "
                "changes.roles_to_remove->includes(#coordinator)) and people->exists(p | p.id <> "
                "person and p.status = #Active and p.rolesInForce()->includes(#coordinator)) "
                "IMPLIES raise OwnChangeNeedsAnotherCoordinator"
            ),
        ),
        Clause.exception(
            "X3",
            errors.LastActiveCoordinator,
            (
                "The change would leave the organisation without an active coordinator (UC-36 E9, "
                "UC-36 main-update.1)."
            ),
            ocl=(
                "people->select(p | p.id <> person and p.status = #Active and "
                "p.rolesInForce()->includes(#coordinator))->isEmpty() and (changes.status = "
                "#Inactive or changes.roles_to_remove->includes(#coordinator)) IMPLIES raise "
                "LastActiveCoordinator"
            ),
        ),
        Clause.exception(
            "X4",
            errors.PersonChangedMeanwhile,
            (
                "Another coordinator changed the person after the version this coordinator read "
                "(UC-36 E8)."
            ),
            ocl="a_person.supersededSince(readVersion) IMPLIES raise PersonChangedMeanwhile",
        ),
        Clause.exception(
            "X5",
            errors.AnonymisedStaysInactive,
            "The person to set active again is anonymised (UC-36 E13).",
            ocl=(
                "a_person.anonymised and (changes.status = #Active or "
                "changes.roles_to_grant->notEmpty()) IMPLIES raise AnonymisedStaysInactive"
            ),
        ),
        Clause.postcondition(
            "Q1",
            "One role grant exists for each role to grant.",
            ocl="changes.roles_to_grant->forAll(g | new_grant.new_instance_of(RoleGrant))",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "Each grant holds its role.",
            ocl="new_grant^set_role(g.role)",
            guard=None,
        ),
        Clause.postcondition(
            "Q3",
            (
                "Each grant is valid from now to the end date of a specialist, and with no end for "
                "the other roles."
            ),
            ocl="new_grant^set_validity(intervalFrom(TrustedClock.now(), g.ends_on))",
            guard=None,
        ),
        Clause.postcondition(
            "Q4",
            "Each grant belongs to the person.",
            ocl="new_grant^add_person(a_person)",
            guard=None,
        ),
        Clause.postcondition(
            "Q5",
            "A specialist grant holds the time limit of each escalation.",
            ocl="new_grant^set_escalationDays(g.escalation_days)",
            guard="g.role = #specialist",
        ),
        Clause.postcondition(
            "Q6",
            "A specialist grant holds the time limit of each review batch.",
            ocl="new_grant^set_reviewBatchDays(g.review_batch_days)",
            guard="g.role = #specialist",
        ),
        Clause.postcondition(
            "Q7",
            "Each grant of a role to remove records when it was removed.",
            ocl=(
                "changes.roles_to_remove->forAll(r | a_person.roleGrants->select(g | g.role = r "
                "and g.removedAt->isEmpty())->forAll(g | g^set_removedAt(TrustedClock.now())))"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q8",
            "The person holds exactly the taxonomic groups of the new specialty.",
            ocl="a_person^replace_specialties(changes.specialty)",
            guard="changes.specialty->notEmpty()",
        ),
        Clause.postcondition(
            "Q9",
            "The person has the status the coordinator chose.",
            ocl="a_person^set_status(changes.status)",
            guard="changes.status->notEmpty()",
        ),
        Clause.postcondition(
            "Q10",
            "A person set inactive becomes active again when a role is granted to her.",
            ocl="a_person^set_status(#Active)",
            guard=(
                "a_person.status = #Inactive and changes.roles_to_grant->notEmpty() and "
                "changes.status->isEmpty()"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
