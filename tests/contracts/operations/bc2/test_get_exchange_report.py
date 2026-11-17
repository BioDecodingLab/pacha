"""The contract tests of get_exchange_report, an operation of Synchronisation.

The operation returns what the last synchronisation sent, received and refused. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Synchronisation,
    operation="get_exchange_report",
    query=True,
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
                "A synchronisation has ended on this computer, and the cases it met are among "
                "those that UC-10 lists at step 2: two computers changing one field, an answer "
                "before the record it depends on, media that did not fit, access or role changed, "
                "an open folder, a restored copy, a damaged, missing, forged, repeated, renamed or "
                "misplaced file, a revoked key, a clock set wrong, an act not allowed, an unknown "
                "file, a bundle that no longer matches, an old person file, or no coordinator "
                "synchronised for three days (UC-10 E4, UC-10 E5, UC-10 E7, UC-10 E8, UC-10 E9, "
                "UC-10 E10, UC-10 E12, UC-10 E13, UC-10 E14, UC-10 E15, UC-10 E16, UC-10 E17, "
                "UC-10 E18, UC-10 E19, UC-10 E20, UC-10 E21, UC-10 E22, UC-10 E23, UC-10 E24, "
                "UC-10 E25, UC-10 E26, UC-10 E28)."
            ),
            ocl="ExchangeLog.last()->notEmpty()",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: synchronised_at, "
                "records_sent, records_received, media_sent, media_received, fields_changed, "
                "media_waiting, records_not_counted, media_not_fitted, files_missing."
            ),
            ocl=(
                "let x = ExchangeLog.last() in Tuple{synchronised_at = x.synchronisedAt, "
                "records_sent = x.recordsSent, records_received = x.recordsReceived, media_sent = "
                "x.mediaSent, media_received = x.mediaReceived, fields_changed = "
                "FieldView.changedBy(x), media_waiting = MediaView.waiting(), records_not_counted "
                "= RefusedAct.allInstances()->select(r | r.arrivedIn(x))->size(), media_not_fitted "
                "= MediaView.notFitted(x), files_missing = x.filesMissing}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
