"""The contract tests of get_person, an operation of Synchronisation.

The operation returns one person with her roles, assignments, devices and activity. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Synchronisation,
    operation="get_person",
    query=True,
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
            "The actor holds the coordinator role in force (UC-36 main-retrieve.1).",
            ocl="people[coordinator].rolesInForce()->includes(#coordinator)",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: person, full_name, "
                "contact, display_name, roles, status, specialty, assignments, devices, imported, "
                "started, accepted, shared_folders."
            ),
            ocl=(
                "let p = people[person] in Tuple{person = p.id, full_name = p.fullName, contact = "
                "p.contact, display_name = p.displayName, roles = p.roleGrants->collect(g | "
                "Tuple{role = g.role, granted_by = Record.authorName(g), granted_at = "
                "Record.timeOf(g), ends_on = g.validity.end(), escalation_days = g.escalationDays, "
                "review_batch_days = g.reviewBatchDays}), status = p.status, specialty = "
                "p.specialties.id, assignments = AssignmentView.openOf(person), devices = "
                "ComputerKey.allInstances()->select(k | k.person = person), imported = "
                "MediaView.importedBy(person) + EpicollectEntryView.importedBy(person), started = "
                "ModelsView.startedBy(person), accepted = ModelsView.acceptedBy(person), "
                "shared_folders = p.rolesInForce()->collect(r | foldersOf(r))->asSet()}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
