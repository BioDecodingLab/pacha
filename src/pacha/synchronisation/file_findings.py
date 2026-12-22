"""The record files and answer copies that fail the arrival check, which every coordinator hears of.

A file rejected, signed by a key that nobody registered, missing from its series, renamed or
lying in another folder concerns the coordinators (UC-10 E13 to E16, E21, E22; D-267). No record
carries these findings: every computer judges each file alike (D-370), so each coordinator's
computer finds them in its own rows of ``received_file`` and tells its own person, as it tells
her of the store's room (D-591). The notices travel through the port ``StoreNotices`` to the
Desktop shell, whose code alone writes the shell's file (D-1057, D-1059).

An answer copy whose line does not match the fingerprint that it names reports the same fault one
level deeper: its file passed the check and the line that it carries did not. The coordinators
hear of the copy in the same way (UC-10 E13).
"""

import datetime as dt
import json
from dataclasses import dataclass, replace
from typing import Final

from pacha.shared_kernel.enumerations import NoticeKind, RefusedActReason, Role
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId
from pacha.shared_kernel.services import TrustedClock
from pacha.synchronisation.answer_copies import ANSWER_COPY
from pacha.synchronisation.exchange_store import ExchangeStore, FileState, ReceivedFile
from pacha.synchronisation.incoming import MISPLACEMENT_REASONS
from pacha.synchronisation.key_trust import waiting_registrations
from pacha.synchronisation.room_ports import StoreNotices
from pacha.synchronisation.store import MembershipRows

# A key's first file carries its registration, and that file may reach this computer an exchange
# after a later file of the key, as a record may arrive before the record it depends on. A file
# whose key no registration names therefore waits a day, as UC-10 E5.1 lets a record wait, before
# the coordinators hear of it as a file of a key that nobody registered (UC-10 E15.1).
_REGISTRATION_WAIT: Final = dt.timedelta(days=1)
# A copy that fails for its author's role stays out of the findings: she alone hears of it, as of
# any act that her role does not allow (UC-10 E18).
_FALSE_COPIES: Final = (
    "SELECT record.id, record.reason, MIN(received_file.path) FROM record"
    " JOIN refused_act ON refused_act.id = record.id"
    " JOIN received_file ON received_file.fingerprint = record.file"
    " WHERE record.type = ? AND refused_act.reason = ?"
    " GROUP BY record.id ORDER BY record.arrived_at, record.id"
)
_UNREGISTERED_KEY: Final = "no registration of the file's key reached this computer within a day"


@dataclass(frozen=True, slots=True)
class FileFinding:
    """One record file or answer copy that a coordinator hears of, with what its notice shows.

    Attributes:
        kind: RecordFileRejected, RecordFileMissing, FileNameMismatch or MisplacedFile, or
            RecordNotCounted for an answer copy.
        occasion: Names the file by the key, folder and number of its first line, or by its path
            when that line does not read; names an answer copy by its record. The shell's identifier
            of the notice comes from it, so a file renamed after its finding is still the same
            finding.
        details: The notice's text: for a file, JSON with the keys ``computer_key``, ``folder`` and
            ``number`` of the first line, and ``path`` and ``reason`` where the finding has them.
            An answer copy gives the check's words and the path of its file instead, since the
            notices of its kind carry plain words.
    """

    kind: NoticeKind
    occasion: str
    details: str


def findings_in(own: OwnFile, now: dt.datetime) -> list[FileFinding]:
    """List every finding that the exchange's rows hold.

    Args:
        own: The module's own file, which holds the exchange's rows.
        now: The trusted clock's instant, which tells how long each file waited for its key.

    Returns:
        One finding for each rejected file, each file of a key that nobody registered, each gap in a
        series, each misnamed file and each answer copy with a false line. A byte copy kept under
        its own name, a file that waits for its stamps and a file whose key's registration waits are
        no findings.
    """
    store = ExchangeStore(own)
    rejected = store.files_in(FileState.REJECTED)
    # A key numbers one series in each folder (D-581). A rejected file that lies in the folder of
    # its first line holds its place in that folder's series, and its own notice names it with
    # the reason, so the coordinators hear of that place once.
    # A misplaced copy holds no place there, so a gap that it covers stays a missing file
    # (UC-10 E13.1, E14.1, E22.1).
    in_place = {
        (file.key, file.folder, file.number)
        for file in rejected
        if file.reason not in MISPLACEMENT_REASONS
    }
    findings = [_rejected(file) for file in rejected]
    findings += [_rejected(file) for file in _unregistered(own, store, now)]
    findings += [
        _missing(key, folder, number)
        for key, folder, number in store.missing_files()
        if (key, folder, number) not in in_place
    ]
    findings += [_misnamed(file) for file in store.misnamed_files()]
    findings += [
        _false_copy(*(str(value) for value in row))
        for row in own.connection.execute(
            _FALSE_COPIES, (ANSWER_COPY, RefusedActReason.UNREADABLE.value)
        )
    ]
    return findings


class FileFindings:
    """Hands the shell a notice of each finding for this computer's person, if a coordinator."""

    def __init__(self, own: OwnFile, *, clock: TrustedClock, notices: StoreNotices) -> None:
        """Set the findings over the module's file and the shell's notices.

        Args:
            own: The module's own file.
            clock: The trusted clock, which dates the roles in force (D-371).
            notices: The Desktop shell's notices.
        """
        self._own = own
        self._clock = clock
        self._notices = notices

    def tell(self, member: PersonId) -> None:
        """Hand the shell every finding, at the end of each exchange.

        Each exchange hands every finding again, and the shell lists one notice for each person,
        kind and file. A second exchange or a replay therefore adds nothing, and a coordinator
        who takes the role later hears of the files found before (C52 of D-1079).

        Args:
            member: The person of this computer, whose act or clock started the exchange; only
                a coordinator in force hears of the files (UC-10 E13.1).
        """
        now = self._clock.now()
        roles = MembershipRows(self._own.connection).roles_in_force(member, now)
        if Role.COORDINATOR not in roles:
            return
        for finding in findings_in(self._own, now):
            self._notices.tell(member, finding.kind, finding.details, finding.occasion)


def _unregistered(own: OwnFile, store: ExchangeStore, now: dt.datetime) -> list[ReceivedFile]:
    """List the files that waited a day for a key that no registration names (UC-10 E15.1).

    A file of a key registered but not yet countersigned keeps waiting without a finding (UC-10
    E15.2). A listed file stays waiting in the rows too, so a registration that arrives later
    still applies it.
    """
    old = [
        file
        for file in store.files_in(FileState.WAITING_FOR_KEY)
        if now - file.seen_at >= _REGISTRATION_WAIT
    ]
    # The registrations come from the Rust check of every waiting file, so the check runs only
    # when a file has waited a day (D-1046).
    registered = waiting_registrations(own) if old else {}
    return [replace(file, reason=_UNREGISTERED_KEY) for file in old if file.key not in registered]


def _rejected(file: ReceivedFile) -> FileFinding:
    # A misplaced file names the folder where it belongs in its first line (UC-10 E22.1).
    misplaced = file.reason in MISPLACEMENT_REASONS
    return FileFinding(
        kind=NoticeKind.MISPLACED_FILE if misplaced else NoticeKind.RECORD_FILE_REJECTED,
        occasion=_occasion(file),
        details=_text(
            path=file.path,
            computer_key=file.key,
            folder=file.folder,
            number=file.number,
            reason=file.reason,
        ),
    )


def _missing(key: ComputerKeyId, folder: str, number: int) -> FileFinding:
    # The file is gone, so only its computer and its number name it (UC-10 E14.1, D-581).
    return FileFinding(
        kind=NoticeKind.RECORD_FILE_MISSING,
        occasion=f"{key}|{folder}|{number}",
        details=_text(computer_key=key, folder=folder, number=number),
    )


def _misnamed(file: ReceivedFile) -> FileFinding:
    return FileFinding(
        kind=NoticeKind.FILE_NAME_MISMATCH,
        occasion=_occasion(file),
        details=_text(
            path=file.path, computer_key=file.key, folder=file.folder, number=file.number
        ),
    )


def _false_copy(identifier: str, reason: str, path: str) -> FileFinding:
    return FileFinding(
        kind=NoticeKind.RECORD_NOT_COUNTED,
        # A file's occasion never holds one word alone, so a copy's never equals it.
        occasion=identifier,
        details=f"{reason}: {path}",
    )


def _occasion(file: ReceivedFile) -> str:
    if file.key is None or file.folder is None or file.number is None:
        # A key is a fingerprint in hexadecimal, so this text never equals a file's key.
        return f"unread|{file.path}"
    return f"{file.key}|{file.folder}|{file.number}"


def _text(**details: str | int | None) -> str:
    return json.dumps(details, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
