"""The contract tests of synchronise, an operation of Synchronisation.

The computer sends what waits in its outbox and receives and checks the records of the folders it
may read. The generator tools/contract_tests wrote this file from the operation's design contract,
so a change of the contract reaches the file only through the generator; a coder's pull request
never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation import errors
from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Synchronisation,
    operation="synchronise",
    query=False,
    definitions=(
        Definition(
            "a_member",
            ocl="people[member]",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-10 pre).",
            ocl="people[member]->notEmpty()",
            param="member",
        ),
        Clause.precondition(
            "P2",
            (
                "A cloud store is configured for the organisation: Google Drive, OneDrive or a "
                "network drive (UC-10 pre, D-812)."
            ),
            ocl="StorageProviderPort.isConfigured()",
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.KeyFilesNotRemembered,
            (
                "The cloud store holds a record file of this computer's key that this computer "
                "does not remember sending (UC-10 E12)."
            ),
            ocl=(
                "StorageProviderPort.filesOfKey(thisKey)->exists(f | not "
                "outbox.remembersSending(f)) IMPLIES raise KeyFilesNotRemembered"
            ),
        ),
        Clause.postcondition(
            "Q1",
            (
                "One signed record file exists in the cloud store for each folder that has new "
                "records (UC-10 main.2; D-581)."
            ),
            ocl=(
                "folders->select(f | outbox.holdsRecordsFor(f))->forAll(f | "
                "new_file.new_instance_of(RecordFile) and new_file^add_folder(f))"
            ),
            guard=(
                "trigger = #Request or trigger = #UrgentAct or trigger = #Closing or trigger = "
                "#ConnectionReturned or minutesSinceLastSend() >= 15"
            ),
        ),
        Clause.postcondition(
            "Q2",
            (
                "Each sent file carries the stamps of two notaries; the later one is its arrival "
                "time (D-370, D-597)."
            ),
            ocl=(
                "new_file.notaries()->forAll(n | new_stamp.new_instance_of(NotaryStamp) and "
                "new_stamp^add_file(new_file))"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q3",
            "The records of the files that reached the cloud store leave the outbox.",
            ocl="sentRecords->forAll(r | outbox^remove_record(r))",
            guard=None,
        ),
        Clause.postcondition(
            "Q4",
            (
                "Each received record that fails the check stays in the history, marked not "
                "counted with its reason (D-370)."
            ),
            ocl=(
                "receivedRecords->select(r | r.verdict = #notCounted)->forAll(r | "
                "new_refusal.new_instance_of(RefusedAct) and new_refusal^add_record(r) and "
                "new_refusal^set_reason(r.reason))"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q5",
            (
                "Once the last medium that this computer imported of a card has reached the cloud "
                "store with its fingerprint, the computer writes a CardUpload record that names "
                "the card, and its next record file carries it (UC-10 V3.2; D-584)."
            ),
            ocl=(
                "importedCards()->select(c | c.media->forAll(m | store.matches(m, m.fingerprint)) "
                "and c.media->exists(m | uploadedNow(m)))->forAll(c | "
                "new_upload.new_instance_of(CardUpload) and new_upload^set_card(c))"
            ),
            guard="scope = #RecordsAndMedia",
        ),
    ),
)

TestContract = CONTRACT.tests()
