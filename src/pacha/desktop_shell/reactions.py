"""The shell's reactions that list a notice for the people another module's act concerns.

Each reaction reads one record type of another module and lists notices in the shell's own file
(D-1056, D-1059). A reaction handles only a record that arrived and counts, because every
computer judges a record alike and a record that fails the check tells only its author
(D-370). A take of a batch is the one exception. It may move the fields of the answers that came
before it although it does not count, so the people of those fields are told as well (CE-7).

Several commands write some record types, so the writer puts the name of its command in the body
key ``act``, and a reaction answers only the commands whose design row names it. The notice's
identifier comes from the record, the person and what the notice names, so a second handing adds
nothing (C52 of D-1079).

The commands of the Field register, Media and Synchronisation that start long work have no
reaction here: they list their task through ``BackgroundWork.start`` of the shared kernel, and
the task shows within the second that QA-9 allows (pacha.shared_kernel.work).
"""

import datetime as dt
import json
import uuid
from collections.abc import Callable, Mapping
from types import MappingProxyType
from typing import Final, Literal

from pydantic import AwareDatetime, Field

from pacha.desktop_shell.audience import NoticeAudience
from pacha.desktop_shell.individual_notices import ONLY_STOPPING, IndividualStoppedNotice
from pacha.desktop_shell.notice_board import (
    NoticeBoard,
    Reading,
    access_text,
    counted,
    read_body,
)
from pacha.desktop_shell.role_notices import RoleRemovedNotice
from pacha.shared_kernel.bus import RecordHandler
from pacha.shared_kernel.enumerations import FolderKind, HandBackReason, NoticeKind
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BackupPlaceId,
    FieldOfASequenceId,
    MediaId,
    ModelId,
    PersonId,
    SequenceId,
)
from pacha.shared_kernel.records import KeyFingerprint, Record, Verdict
from pacha.shared_kernel.values import ArrivalKey

_TAKE: Final = "BatchAssignment"
"""The type of the record by which a person takes a batch, by the text it carries."""


class GiveBackBody(Reading):
    """The keys of a GiveBack that the notice to the escalating expert needs (UC-19 E8.2)."""

    escalation: AssignmentId
    field: FieldOfASequenceId
    reason: str


class ComputerAddedBody(Reading):
    """The keys of a ComputerKeyRegistration that the coordinators' notice names.

    A sign-up also writes the registration of the person's first key, and its row asks for another
    notice, so only the two commands that add a computer to a person who has a key list this one
    (UC-44 V4.1, UC-10 E12.3).

    Attributes:
        act: The command that wrote the registration.
        person: The person whose computer the key belongs to.
        computer_key: The new key's fingerprint.
    """

    act: Literal["register_computer_key", "make_computer_key"]
    person: PersonId
    computer_key: KeyFingerprint


class RepairBody(Reading):
    """The keys of a CardMedium that sends a sequence or an animal to repair (UC-02 E1.2).

    Nine commands write a CardMedium, and only the two that send a medium to repair have a row.
    ``send_sequence_to_repair`` writes one record for each medium that fails, all with the same
    ``since``, which is the instant that each of them became unreadable (Q2 of that contract). The
    sequence and that instant name the notice, so a sequence with three failing photos tells each
    coordinator once.
    """

    act: Literal["send_sequence_to_repair", "send_track_to_repair"]
    media: MediaId
    sequence: SequenceId
    since: AwareDatetime


class BackupPlaceLostBody(Reading):
    """The keys of a BackupPlace that records the place lost (UC-15 V6.2).

    Four commands write a BackupPlace, and only ``record_backup_place_lost`` has a row.
    """

    act: Literal["record_backup_place_lost"]
    backup_place: BackupPlaceId


class FreedSpaceBody(Reading):
    """The keys of a FileDeletedForGood that the notice of the space freed needs (UC-27 V2.2)."""

    model: ModelId
    space_freed: int = Field(ge=0)


class CopyRemovalBody(Reading):
    """The keys of a MisplacedCopyRemoval that the coordinators' notice names (UC-10 E22.1).

    Attributes:
        computer_key: The key of the series that the removed file belongs to.
        folder: The folder that the file's first line names, where the file belongs.
        number: The file's place in that key's series in that folder.
        found_in: The folder that the copy was removed from.
    """

    computer_key: KeyFingerprint
    folder: str = Field(min_length=1)
    number: int = Field(ge=1)
    found_in: FolderKind


class RemovedAccessReading(Reading):
    """The keys of one access that a coordinator's access check removed (UC-10 E10.2).

    Attributes:
        folder: The folder that the access opened.
        audience: Who the access opened the folder to, such as «Account» or «Anyone».
        holder: The person of PACHA whom the access named; None for anyone else.
        account: The account or the group's address that names no person of PACHA; None for a
            person and for a link open to anyone.
        granter: The person of PACHA who gave the access; None for anyone else.
        granted_by: The account that gave the access, where the storage reported it and it
            names no person of PACHA.
        granted_at: When the access was given, where the storage reported it.
    """

    folder: FolderKind
    audience: str = Field(min_length=1)
    holder: PersonId | None
    account: str | None
    granter: PersonId | None
    granted_by: str | None
    granted_at: AwareDatetime | None


class AccessRemovalBody(Reading):
    """The keys of a FolderAccessRemoval that the coordinators' notice names (UC-10 E10.1).

    Attributes:
        accesses: Each access removed.
        sharing_turned_off: Each folder whose «editors can share» the check turned off.
    """

    accesses: tuple[RemovedAccessReading, ...]
    sharing_turned_off: tuple[FolderKind, ...]


class UploadFailureReading(Reading):
    """What the notice of a file that PACHA stopped sending takes from its record (UC-10 E29).

    Attributes:
        path: The file's path: a medium's inside the media folder, a bundle's in the store.
        medium: The medium that failed; None for a weekly bundle.
    """

    path: str
    medium: MediaId | None


class ModelTimingBody(Reading):
    """The keys of a ModelTiming that the measurement log keeps (time_models; IFR-10).

    Attributes:
        model: The model timed on this computer.
        minutes_per_1000_media: The minutes the model takes for 1,000 media.
    """

    model: ModelId
    minutes_per_1000_media: float = Field(ge=0, allow_inf_nan=False)


class GiveBackNotice:
    """Tells the expert who escalated a field that the specialist gave it back (UC-19 E8.2).

    The notice carries the specialist's reason, and it names the field and the escalation, so the
    expert reads why the field returned to the review queue.
    """

    def __init__(self, own: OwnFile, audience: NoticeAudience) -> None:
        """Write the notice into the shell's file, and ask the audience who escalated.

        Args:
            own: The shell's own file.
            audience: Who the other modules say issued the escalation.
        """
        self._board = NoticeBoard(own)
        self._audience = audience

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """List the expert's notice, once.

        Args:
            record: A GiveBack record.
            arrival: The record's arrival key, or None while the record waits.
        """
        body = read_body(GiveBackBody, record)
        if arrival is None or not counted(record, arrival) or body is None:
            return
        expert = self._audience.escalating_expert(body.escalation)
        if expert is not None:
            self._board.tell(
                record,
                arrival,
                expert,
                NoticeKind.HANDED_BACK_ELSEWHERE,
                text=body.reason,
                field=body.field,
                assignment=body.escalation,
            )


class _ClosingBody(Reading):
    """The key of a Cancellation or a Reassignment that its notice shows: the reason."""

    reason: str


class _HandBackBody(Reading):
    """The key of a HandBack that tells PACHA's own from the holder's (D-511)."""

    reason: str


class CancellationNotice:
    """Tells the holder that her assignment was cancelled, and the escalating expert.

    UC-16 E8.1 and UC-19 E10.1 ask PACHA to tell these people. The design contract of
    ``cancel_assignment`` names no reaction, so this one follows the use cases.
    """

    def __init__(self, own: OwnFile, audience: NoticeAudience) -> None:
        """Write the notices into the shell's file, and ask the audience what was closed.

        Args:
            own: The shell's own file.
            audience: What the other modules say the record closed.
        """
        self._board = NoticeBoard(own)
        self._audience = audience

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """List the notice of each person, once.

        Args:
            record: A Cancellation record.
            arrival: The record's arrival key, or None while the record waits.
        """
        body = read_body(_ClosingBody, record)
        if arrival is None or not counted(record, arrival) or body is None:
            return
        closed = self._audience.closed_by(record.identifier)
        if closed is None:
            return
        for person in (closed.holder, closed.escalating_expert):
            if person is not None:
                self._board.tell(
                    record,
                    arrival,
                    person,
                    NoticeKind.ASSIGNMENT_CANCELLED,
                    text=body.reason,
                    assignment=closed.assignment,
                )


class ReassignmentNotice:
    """Tells the person replaced, the new one and the escalating expert (UC-16 E8, UC-19 E10).

    The new person's notice takes the kind of an assignment given to them (UC-51 main.2, D-1114).
    It names the assignment that PACHA issued to them, and the other two notices name the
    replaced one. An escalation hands on fields, so the new person gets one notice for each, which
    names the field and lets the window call it a field (UC-19 E10.1).
    """

    def __init__(self, own: OwnFile, audience: NoticeAudience) -> None:
        """Write the notices into the shell's file, and ask the audience what was replaced.

        Args:
            own: The shell's own file.
            audience: What the other modules say the record closed.
        """
        self._board = NoticeBoard(own)
        self._audience = audience

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """List the notice of each person, once.

        Args:
            record: A Reassignment record.
            arrival: The record's arrival key, or None while the record waits.
        """
        body = read_body(_ClosingBody, record)
        if arrival is None or not counted(record, arrival) or body is None:
            return
        closed = self._audience.closed_by(record.identifier)
        if closed is None:
            return
        told = (
            (closed.holder, NoticeKind.REPLACED, closed.assignment, None),
            (closed.escalating_expert, NoticeKind.REPLACED, closed.assignment, None),
            *(
                (closed.successor_holder, NoticeKind.BATCH_ASSIGNED, closed.successor, field)
                for field in closed.successor_fields or (None,)
            ),
        )
        for person, kind, assignment, field in told:
            if person is not None:
                self._board.tell(
                    record,
                    arrival,
                    person,
                    kind,
                    text=body.reason,
                    assignment=assignment,
                    field=field,
                )


class TimeRanOutNotice:
    """Tells the holder that her time limit passed and her work went back (UC-16 E8.1).

    The expert who escalated the fields is told too (UC-19 E5.1). A review batch has no such expert,
    so its hand-back tells the coordinators, who may name another person (UC-05 V4, D-511).

    An escalated field's notice names the field and no assignment, since it returns to the review
    queue. A holder's own hand-back tells nobody here.
    """

    def __init__(self, own: OwnFile, audience: NoticeAudience) -> None:
        """Write the notices into the shell's file, and ask the audience what was closed.

        Args:
            own: The shell's own file.
            audience: What the other modules say the record closed.
        """
        self._board = NoticeBoard(own)
        self._audience = audience

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """List the notices of the holder and of the escalating expert or the coordinators, once.

        Args:
            record: A HandBack record.
            arrival: The record's arrival key, or None while the record waits.
        """
        body = read_body(_HandBackBody, record)
        if arrival is None or not counted(record, arrival) or body is None:
            return
        if body.reason != HandBackReason.HER_TIME_RAN_OUT.value:
            return
        closed = self._audience.closed_by(record.identifier)
        if closed is None:
            return
        others = (
            self._audience.coordinators(arrival)
            if closed.escalating_expert is None
            else {closed.escalating_expert}
        )
        for field in closed.fields or (None,):
            for person in sorted({closed.holder, *others}):
                self._board.tell(
                    record,
                    arrival,
                    person,
                    NoticeKind.TIME_LIMIT_PASSED,
                    text=body.reason,
                    field=field,
                    assignment=None if field else closed.assignment,
                )


def _may_move_fields(record: Record) -> bool:
    """Tell whether an arrived record may have changed the state of a field.

    A coordinator's decision may count the answers of a take before the take arrives. The take then
    shows in which role they vote, whether or not it counts itself, so its arrival may finish their
    fields or take one out of Final (CE-7). No other record that does not count changes a field.

    Args:
        record: The record, which arrived.

    Returns:
        True for a record that counts, and for every take.
    """
    return record.verdict is Verdict.COUNTS or record.type == _TAKE


class SettledEscalationNotice:
    """Tells a person named and the escalating expert that no answer is needed (UC-19 E7.1)."""

    def __init__(self, own: OwnFile, audience: NoticeAudience) -> None:
        """Write the notices into the shell's file, and ask the audience what was completed.

        Args:
            own: The shell's own file.
            audience: What the other modules say the record completed.
        """
        self._board = NoticeBoard(own)
        self._audience = audience

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """List the notices of each escalation that the record completed, once.

        Args:
            record: A record that changes a field's state, an escalation or a replacement. A take
                may do so although it does not count.
            arrival: The record's arrival key, or None while the record waits.
        """
        if arrival is None or not _may_move_fields(record):
            return
        for closed in self._audience.settled_escalations(arrival):
            for person in (closed.holder, closed.escalating_expert):
                if person is not None:
                    self._board.tell(
                        record,
                        arrival,
                        person,
                        NoticeKind.COMPLETED,
                        assignment=closed.assignment,
                        subject=f"{record.identifier}|{closed.assignment}",
                    )


class _FieldsReopened:
    """Lists a notice for the authors of the answers on each field that left Final."""

    def __init__(self, own: OwnFile, audience: NoticeAudience) -> None:
        self._board = NoticeBoard(own)
        self._audience = audience

    def tell_authors(self, record: Record, arrival: ArrivalKey) -> int:
        """List the notice of each author of an answer on each reopened field.

        Args:
            record: The record that reopened the fields.
            arrival: The record's arrival key.

        Returns:
            The number of fields that left Final.
        """
        reopened = self._audience.reopened_fields(arrival)
        for reopening in reopened:
            for author in sorted(reopening.authors):
                self._board.tell(
                    record, arrival, author, NoticeKind.FIELD_REOPENED, field=reopening.field
                )
        return len(reopened)

    def tell_coordinators(self, record: Record, arrival: ArrivalKey, fields: int) -> None:
        """List one notice for each coordinator, with the number of fields that left Final.

        Args:
            record: The record that reopened the fields.
            arrival: The record's arrival key.
            fields: The number of fields that left Final; none lists no notice.
        """
        if fields == 0:
            return
        for coordinator in sorted(self._audience.coordinators(arrival)):
            self._board.tell(
                record, arrival, coordinator, NoticeKind.FIELD_REOPENED, text=str(fields)
            )


class LateAnswerNotice(_FieldsReopened):
    """Tells of the fields that a late answer, a match or a new rule took out of Final (D-943).

    One more answer may disagree with the final value (UC-19 E7.1). A coordinator's decision may
    count such an answer later, and a take may give it its vote (CE-7). A track, a box, the record
    of a field or a removal may change which tracks show one animal, whose answers count together.
    A new version of the consensus rule judges every field again (UC-37 main.4). The authors of the
    answers on such a field check them again, and the coordinators read how many fields left Final.
    """

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """List a notice for each author of an answer on a reopened field, and for each coordinator.

        Args:
            record: A record of one of the types that the class names, such as Answer or Track. A
                take tells of its fields whether or not it counts.
            arrival: The record's arrival key, or None while the record waits.
        """
        if arrival is None or not _may_move_fields(record):
            return
        self.tell_coordinators(record, arrival, self.tell_authors(record, arrival))


class AnswersDiscardedNotice(_FieldsReopened):
    """Tells of the fields that a coordinator's discard of answers took out of Final (D-943).

    A coordinator discards answers when she cancels or reassigns an assignment, cancels a batch,
    explains a count or removes an expert's role (UC-06 V6.2, UC-07 V1.2, V2.2 and V5.2,
    UC-36 V12.4). Each field that leaves Final goes back for the answers it still needs, and the
    authors of the other answers on it check them again.
    """

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """List a notice for each author of an answer on a reopened field, and for each coordinator.

        Args:
            record: A Discard record, whichever command wrote it.
            arrival: The record's arrival key, or None while the record waits.
        """
        if arrival is None or not counted(record, arrival):
            return
        self.tell_coordinators(record, arrival, self.tell_authors(record, arrival))


class MergeUndoneNotice(_FieldsReopened):
    """Tells the authors of the answers on each field that an undone merge reopened (UC-49 V5).

    An expert who undoes a merge gives each answer back to the code it names. A field that the
    merge made Final may then fall short of the rule, so its authors and every coordinator are
    told (D-943). The merge itself takes no field out of Final, so its own record tells nobody.
    """

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """List a notice for each author of an answer on a reopened field, and each coordinator.

        Args:
            record: A Merge record; only a version that records an undoing counts.
            arrival: The record's arrival key, or None while the record waits.
        """
        if arrival is None or not counted(record, arrival) or record.body.get("undone_at") is None:
            return
        self.tell_coordinators(record, arrival, self.tell_authors(record, arrival))


class CalibrationAcceptedNotice(_FieldsReopened):
    """Tells the authors of the answers on each field that stopped being Final (UC-47 main.4).

    A coordinator who accepts a calibration, or returns to an earlier one, judges every field
    again with the new values. The authors of the answers on a field that stopped being Final
    check their answers. The notice to every coordinator waits, since NoticeKind holds no value
    for it.
    """

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """List a notice for each author of an answer on a field that stopped being Final.

        Args:
            record: A Calibration record.
            arrival: The record's arrival key, or None while the record waits.
        """
        if arrival is None or not counted(record, arrival):
            return
        self.tell_authors(record, arrival)


class CalibrationAwaitsNotice:
    """Tells every coordinator that a calibration awaits, with no values (UC-47 V1.2)."""

    def __init__(self, own: OwnFile, audience: NoticeAudience) -> None:
        """Write the notices into the shell's file, and ask the audience for the coordinators.

        Args:
            own: The shell's own file.
            audience: Who the coordinators are.
        """
        self._board = NoticeBoard(own)
        self._audience = audience

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """List one notice for each coordinator.

        Args:
            record: A CalibrationPrepared record.
            arrival: The record's arrival key, or None while the record waits.
        """
        if arrival is None or not counted(record, arrival):
            return
        for coordinator in sorted(self._audience.coordinators(arrival)):
            self._board.tell(record, arrival, coordinator, NoticeKind.CALIBRATION_AWAITS)


# The class once named its notice by the record and gave the person alone as its text. A file of
# that time would keep the old notice beside the new one, so the reaction's name says what names
# the notice now, and the shell replays every record at its next start (C52 of D-1079).
_NAMED_BY_THE_NEW_KEY: Final = f"{__name__}.ComputerAddedNotice named by the new key"


class ComputerAddedNotice:
    """Tells the coordinators that a person added a computer (UC-44 V4.1, UC-10 E12.3).

    A new computer's key counts once a coordinator's computer countersigns it (D-954). Until then
    the exchange of each coordinator's computer that received the registration hands her the same
    notice through ``ShellStoreNotices``. This reaction tells the coordinators whose computers
    never saw the registration wait. Both paths name the notice by the new key and write one text,
    so a coordinator has one notice for each key, which stays read once she read it.

    The text names the person and the command, so the window tells a new key from a second
    computer. The person who added the computer needs no notice of her own act, so a coordinator
    who adds one tells the others. A person's first key, which her sign-up writes, lists no such
    notice: the row of that command alerts the coordinators that a member awaits a role, which
    another task lists.
    """

    def __init__(self, own: OwnFile, audience: NoticeAudience) -> None:
        """Write the notices into the shell's file, and ask the audience for the coordinators.

        Args:
            own: The shell's own file.
            audience: Who the coordinators are.
        """
        self._board = NoticeBoard(own)
        self._audience = audience

    @property
    def reaction(self) -> str:
        """The name of the reaction, which says that the new key names its notice."""
        return _NAMED_BY_THE_NEW_KEY

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """List one notice for each coordinator other than the author.

        Args:
            record: A ComputerKeyRegistration record; only that of a command that adds a computer
                counts.
            arrival: The record's arrival key, or None while the record waits.
        """
        body = read_body(ComputerAddedBody, record)
        if arrival is None or not counted(record, arrival) or body is None:
            return
        named = body.model_dump(mode="json", include={"person", "act"})
        text = json.dumps(named, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        for coordinator in sorted(self._audience.coordinators(arrival) - {record.author}):
            self._board.tell(
                record,
                arrival,
                coordinator,
                NoticeKind.COMPUTER_ADDED,
                text=text,
                occasion=body.computer_key,
            )


class MediumInRepairNotice:
    """Tells the coordinators that a sequence or an animal waits in repair (UC-02 E1.2, UC-48 E7.2).

    A member who cannot open a medium sets its sequence aside, and the coordinator restores the
    file from the verified backup or decides what happens to it (D-301). The notice names the
    sequence that the medium belongs to, and the member who found the problem needs none. The
    notice follows the command that sends the medium to repair, never a later record of a medium
    that is already unreadable, and a sequence with several failing media gets one notice.
    """

    def __init__(self, own: OwnFile, audience: NoticeAudience) -> None:
        """Write the notices into the shell's file, and ask the audience for names.

        Args:
            own: The shell's own file.
            audience: Who the coordinators are and what the medium's sequence is called.
        """
        self._board = NoticeBoard(own)
        self._audience = audience

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """List one notice for each coordinator other than the author, once for each sequence.

        Args:
            record: A CardMedium record; only that of a command that sends a medium to repair
                counts.
            arrival: The record's arrival key, or None while the record waits.
        """
        body = read_body(RepairBody, record)
        if arrival is None or not counted(record, arrival) or body is None:
            return
        name = self._audience.medium_name(body.media, arrival)
        # The instant goes into the name in UTC, so two spellings of one instant name one notice.
        subject = f"{body.sequence}|{body.since.astimezone(dt.UTC).isoformat()}"
        for coordinator in sorted(self._audience.coordinators(arrival) - {record.author}):
            self._board.tell(
                record,
                arrival,
                coordinator,
                NoticeKind.MEDIUM_MISSING_OR_ALTERED,
                text=name,
                subject=subject,
            )


class BackupPlaceLostNotice:
    """Tells the coordinators how many deployments need a new backup (UC-15 V6.2, E8.1).

    A place recorded lost stops counting as verified, so each deployment whose verified copy lived
    only there needs a new one (D-913). The notice carries the number of such deployments and
    lists none when no deployment is left without a copy. The store's item limit lists a bare
    number under the same kind (UC-10 E27.1), so this count goes under a key and the window words
    the two apart.
    """

    def __init__(self, own: OwnFile, audience: NoticeAudience) -> None:
        """Write the notices into the shell's file, and ask the audience what the loss left.

        Args:
            own: The shell's own file.
            audience: Who the coordinators are and how many deployments lost their copy.
        """
        self._board = NoticeBoard(own)
        self._audience = audience

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """List one notice for each coordinator other than the author.

        Args:
            record: A BackupPlace record; only that of ``record_backup_place_lost`` counts.
            arrival: The record's arrival key, or None while the record waits.
        """
        body = read_body(BackupPlaceLostBody, record)
        if arrival is None or not counted(record, arrival) or body is None:
            return
        left = self._audience.deployments_without_verified_copy(body.backup_place, arrival)
        if left == 0:
            return
        text = json.dumps({"deployments": left}, separators=(",", ":"))
        for coordinator in sorted(self._audience.coordinators(arrival) - {record.author}):
            self._board.tell(record, arrival, coordinator, NoticeKind.ITEMS_REMAINING, text=text)


class FreedSpaceNotice:
    """Tells the member whose PACHA deleted retired weights for good how much space it freed.

    PACHA shows the space as freed only once the file is gone from the cloud store, and the first
    PACHA whose account may delete the file does so, often while its member does something else
    (UC-27 main.4, V2.2; D-895). The notice therefore goes to the record's author, and its text is
    the bytes freed.
    """

    def __init__(self, own: OwnFile, audience: NoticeAudience) -> None:
        """Write the notice into the shell's file.

        Args:
            own: The shell's own file.
            audience: Unused, since the notice goes to the record's author.
        """
        del audience
        self._board = NoticeBoard(own)

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """List the author's notice, once.

        Args:
            record: A FileDeletedForGood record.
            arrival: The record's arrival key, or None while the record waits.
        """
        body = read_body(FreedSpaceBody, record)
        if arrival is None or not counted(record, arrival) or body is None:
            return
        self._board.tell(
            record, arrival, record.author, NoticeKind.COPY_REMOVED, text=str(body.space_freed)
        )


class CopyRemovedNotice:
    """Tells every coordinator which misplaced copy PACHA removed and from where (UC-10 E22.1).

    The first coordinator's computer that finds a copy of a file in a folder with wider readers
    removes it and writes the record (D-970). Two such computers may remove one copy at once, so
    the notice takes its identifier from the copy: each coordinator hears of it once. The author
    hears too, since her computer removed the copy while she did something else. Only
    coordinators read the record's folder (D-354).
    """

    def __init__(self, own: OwnFile, audience: NoticeAudience) -> None:
        """Write the notices into the shell's file, and ask the audience for the coordinators.

        Args:
            own: The shell's own file.
            audience: Who the coordinators are.
        """
        self._board = NoticeBoard(own)
        self._audience = audience

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """List one notice for each coordinator at the record's arrival, once per copy.

        Args:
            record: A MisplacedCopyRemoval record.
            arrival: The record's arrival key, or None while the record waits.
        """
        body = read_body(CopyRemovalBody, record)
        if arrival is None or not counted(record, arrival) or body is None:
            return
        copy = f"{body.computer_key}|{body.folder}|{body.number}|{body.found_in.value}"
        text = json.dumps(
            body.model_dump(mode="json"), sort_keys=True, separators=(",", ":"), ensure_ascii=False
        )
        for coordinator in sorted(self._audience.coordinators(arrival)):
            self._board.tell(
                record, arrival, coordinator, NoticeKind.COPY_REMOVED, text=text, subject=copy
            )


class AccessRemovedNotice:
    """Tells every other coordinator what a coordinator's access check removed (UC-10 E10.1).

    The computer that removed an access told its own coordinator at once, and every other
    coordinator's computer finds the access already gone (D-877). The notice therefore goes to
    each coordinator at the record's arrival but its author. Its text has the form of the check's
    own notice, each access marked removed, so the window reads both alike. Only coordinators read
    the record's folder (D-354).
    """

    def __init__(self, own: OwnFile, audience: NoticeAudience) -> None:
        """Write the notices into the shell's file, and ask the audience for the coordinators.

        Args:
            own: The shell's own file.
            audience: Who the coordinators are.
        """
        self._board = NoticeBoard(own)
        self._audience = audience

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """List one notice for each coordinator other than the author.

        Args:
            record: A FolderAccessRemoval record.
            arrival: The record's arrival key, or None while the record waits.
        """
        body = read_body(AccessRemovalBody, record)
        if arrival is None or not counted(record, arrival) or body is None:
            return
        details = {
            "accesses": [
                {**access.model_dump(mode="json"), "removed": True} for access in body.accesses
            ],
            "sharing_turned_off": [kind.value for kind in body.sharing_turned_off],
        }
        text = access_text(details)
        for coordinator in sorted(self._audience.coordinators(arrival) - {record.author}):
            self._board.tell(record, arrival, coordinator, NoticeKind.FOLDER_ACCESS, text=text)


# Every computer names a timing alike from its record, so a replay keeps one event (D-1091).
_TIMINGS: Final = uuid.UUID("7a0d5e2c-91b4-4f63-8c27-3e6b1f4d9a58")


class UploadFailedNotice:
    """Tells the person and every coordinator which file PACHA stopped sending (UC-10 E29).

    The record comes from the computer that sends the file, since no other computer sees the
    failure. The file's local copy stays there (D-971).
    """

    def __init__(self, own: OwnFile, audience: NoticeAudience) -> None:
        """Write the notices into the shell's file, and ask the audience for the coordinators.

        Args:
            own: The shell's own file.
            audience: Who the coordinators are.
        """
        self._board = NoticeBoard(own)
        self._audience = audience

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """List one notice for the author and for each coordinator at the record's arrival.

        Args:
            record: An UploadFailure record.
            arrival: The record's arrival key, or None while the record waits.
        """
        body = read_body(UploadFailureReading, record)
        if arrival is None or not counted(record, arrival) or body is None:
            return
        text = json.dumps(
            body.model_dump(mode="json"), sort_keys=True, separators=(",", ":"), ensure_ascii=False
        )
        for person in sorted({record.author, *self._audience.coordinators(arrival)}):
            self._board.tell(record, arrival, person, NoticeKind.UPLOAD_FAILED, text=text)


class ModelTimingLog:
    """Keeps each timing of a model in the measurement log of the shell's file (D-1059; IFR-10).

    The timing runs on this computer as background work that Models and datasets lists through
    ``BackgroundWork.start``, since its record comes only once the timing ends. A timing that
    another computer measured also enters the log, because the log is the record of all of them.
    Each row names the computer that timed, and the comparison of models reads this computer's
    rows alone, since a timing says how fast one computer is (UC-26 E4).
    """

    def __init__(self, own: OwnFile, audience: NoticeAudience) -> None:
        """Write the timings into the shell's file.

        Args:
            own: The shell's own file.
            audience: Unused, since a timing tells no one.
        """
        del audience
        self._own = own

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the timing while it waits or once it counts.

        The computer that timed holds the record before any exchange sends it, and the expert
        reads the minutes there as soon as the timing ends (UC-26 E4.3). The later arrival adds
        no second row, and the replay that follows a refusal drops the row (D-370).

        Args:
            record: A ModelTiming record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while the record waits.
        """
        del arrival  # The verdict alone tells whether the timing enters the log.
        body = read_body(ModelTimingBody, record)
        if record.verdict is Verdict.NOT_COUNTED or body is None:
            return
        per_1000 = dt.timedelta(minutes=body.minutes_per_1000_media)
        self._own.connection.execute(
            "INSERT OR IGNORE INTO measurement_event"
            " (id, kind, record, model, per_1000_media, computer, measured_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                str(uuid.uuid5(_TIMINGS, str(record.identifier))),
                record.type,
                str(record.identifier),
                str(body.model),
                to_column(per_1000),
                record.key,
                to_column(record.time),
            ),
        )


type ReactionMaker = Callable[[OwnFile, NoticeAudience], RecordHandler]
"""Makes a reaction over the shell's file and its audience."""


# A record that can change a field's state may complete an escalation (UC-19 E7.1) and stop the
# answers on an animal's individual (UC-48 E2, E9).
_JUDGED_AGAIN: Final = (SettledEscalationNotice, IndividualStoppedNotice)
# The map from record type to the makers of its reactions. A new reaction is one class and one line
# here (C13 of D-1066); the subscriber hands a record to every maker of its type, after the notice
# that tells an author her act was refused (pacha.desktop_shell.subscriber). A changed reaction is
# a new class in place of the earlier one, so the shell's subscriber replays every record at its
# next start. The kind that a give-back lists is the design's nearest NoticeKind value, since the
# catalog holds no value of its own for it, and so is the kind of the space freed, which names a
# removed copy. The records that change a field's state may complete an escalation before its
# holder answers. A message and a revoked computer have no reaction yet: the nearest values belong
# to other events, and the planner decides their kinds (D-1114).
REACTIONS: Final[Mapping[str, tuple[ReactionMaker, ...]]] = MappingProxyType(
    {
        "Answer": (LateAnswerNotice, *_JUDGED_AGAIN),
        # A decision that counts late answers moves their fields as the answers would (CE-7).
        "LateActsDecision": (LateAnswerNotice, *_JUDGED_AGAIN),
        # A take that comes after its answers gives them their votes, so it moves their fields as
        # the answers would, even when the take itself does not count (CE-7).
        "BatchAssignment": (LateAnswerNotice, *_JUDGED_AGAIN),
        "Cancellation": (CancellationNotice,),
        # A replacement issues an escalation, which may have nothing left to answer (UC-19 E7.1).
        "Reassignment": (ReassignmentNotice, SettledEscalationNotice),
        "HandBack": (TimeRanOutNotice,),
        "RoleGrant": (RoleRemovedNotice,),
        # A new version of the rule, or a record that changes which tracks show one animal, may take
        # a field out of Final (D-943), complete an escalation (UC-19 E7.1) or stop the answers on
        # an animal's individual with its species (UC-48 E2, E9).
        "BoundingBox": (LateAnswerNotice, *_JUDGED_AGAIN),
        "ConsensusRule": (LateAnswerNotice, *_JUDGED_AGAIN),
        "FieldOfASequence": (LateAnswerNotice, *_JUDGED_AGAIN),
        "RemovalRecord": (LateAnswerNotice, *_JUDGED_AGAIN),
        "Track": (LateAnswerNotice, *_JUDGED_AGAIN),
        **dict.fromkeys(("FieldValue", "Message", "Species", "TaxonomicGroup"), _JUDGED_AGAIN),
        "Escalation": (SettledEscalationNotice,),
        # These records only tell the authors whose answers on an individual they stopped.
        **dict.fromkeys(ONLY_STOPPING, (IndividualStoppedNotice,)),
        "GiveBack": (GiveBackNotice, SettledEscalationNotice),
        "Discard": (AnswersDiscardedNotice, *_JUDGED_AGAIN),
        "Merge": (MergeUndoneNotice, SettledEscalationNotice),
        "Calibration": (CalibrationAcceptedNotice, *_JUDGED_AGAIN),
        "CalibrationPrepared": (CalibrationAwaitsNotice,),
        "ComputerKeyRegistration": (ComputerAddedNotice,),
        "CardMedium": (MediumInRepairNotice,),
        "BackupPlace": (BackupPlaceLostNotice,),
        "FileDeletedForGood": (FreedSpaceNotice,),
        "MisplacedCopyRemoval": (CopyRemovedNotice,),
        "FolderAccessRemoval": (AccessRemovedNotice,),
        "ModelTiming": (ModelTimingLog,),
        "UploadFailure": (UploadFailedNotice,),
    }
)
