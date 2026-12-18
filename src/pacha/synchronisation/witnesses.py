"""A coordinator's witness of a file sent stamp pending, and a file's earliest valid proof.

While no notary answers, a coordinator's computer witnesses each file marked stamp pending as soon
as it receives it. It first checks its clock against the cloud's, then signs a witness record with
the time it received the file (D-908, D-602). A file counts from its earliest valid proof: its
earliest valid witness, or the later of its two stamps (D-371). PACHA compares the proofs' times,
never the order in which they arrived, so every computer picks the same proof (D-694). For
example, a witness of 10:41 and stamps of 10:45:21 make the file count from 10:41, in either order.

A witness is valid when the following hold, each read from what every computer holds:

- the witness record itself counts: the arrival check of acts passed it, or its file still waits
  for its stamps and no counted revocation names that file's key (D-603, TC-9);
- the chain of trust names the witness's author as the holder of the key that signed its file
  (D-954);
- that key did not sign the witnessed file, so no computer dates its own file;
- the author held the coordinator role at the time that the witness gives.

A witness's own file may still wait for its stamps, so two coordinators witness each other's files
while no notary answers. A computer whose clock is more than two minutes off witnesses nothing and
tells its coordinator once per episode (``clock_rule``, D-602).
"""

import datetime as dt
import json
import sqlite3
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass
from typing import Final, Protocol, Self

from pacha.shared_kernel.enumerations import NoticeKind, Role
from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId
from pacha.shared_kernel.services import RecordOutbox, TrustedClock
from pacha.shared_kernel.values import Fingerprint
from pacha.synchronisation.act_check import KeyHolders
from pacha.synchronisation.clock_rule import (
    ClockEpisodes,
    ClockOffNotice,
    MeasuredError,
    clock_is_off,
)
from pacha.synchronisation.domain import RecordFile, StampAnswer
from pacha.synchronisation.exchange_parts import FolderPlan, ThisComputer
from pacha.synchronisation.exchange_store import (
    CarriedWitness,
    ExchangeStore,
    FileState,
    ReceivedFile,
)
from pacha.synchronisation.ports import NotaryPort, TimeCheck, TimeSourceError
from pacha.synchronisation.records import WITNESS_RECORD, RecordMaker
from pacha.synchronisation.room_ports import StoreNotices
from pacha.synchronisation.store import MembershipRows

WITNESSES_APART: Final = dt.timedelta(minutes=5)
"""Two valid witnesses of one file further apart than this are shown to the coordinators (D-908)."""

DAY_WITHOUT_STAMPS: Final = dt.timedelta(days=1)
"""How long a file goes without its two stamps before every coordinator hears of it (D-599)."""


class WitnessBody(FrozenModel):
    """The body of a witness record.

    Attributes:
        file: The fingerprint of the witnessed file.
        received_at: When the witness's computer received the file, by its trusted clock (D-371).
    """

    file: str
    received_at: dt.datetime


@dataclass(frozen=True, slots=True)
class SignedWitness:
    """One witness record, read from the file that carries it.

    Attributes:
        file: The witnessed file's fingerprint.
        received_at: When the witness's computer received the file.
        author: The person whose computer signed the witness.
        key: The key that the witness's envelope names.
        signed_by: The key that signed the file that carries the witness.
    """

    file: Fingerprint
    received_at: dt.datetime
    author: PersonId
    key: ComputerKeyId
    signed_by: ComputerKeyId

    @classmethod
    def read(cls, carried: CarriedWitness) -> Self | None:
        """Read a witness record whose body may not follow the model.

        Args:
            carried: The record as its file carries it.

        Returns:
            The witness, or None when its body does not read, which makes it no proof.
        """
        try:
            body = WitnessBody.model_validate_json(json.dumps(carried.body))
        except ValueError:  # Pydantic's ValidationError is a ValueError.
            return None
        if body.received_at.tzinfo is None:
            return None
        return cls(
            file=Fingerprint(body.file),
            received_at=body.received_at.astimezone(dt.UTC),
            author=carried.author,
            key=carried.key,
            signed_by=carried.signed_by,
        )


class CoordinatorRoles(Protocol):
    """Tells who held the coordinator role at an instant, as the counted records left it."""

    def is_coordinator(self, person: PersonId, at: dt.datetime) -> bool:
        """Tell whether a person held the coordinator role at an instant.

        Args:
            person: The person.
            at: The instant, in UTC.

        Returns:
            True when a grant of the coordinator role held at that instant.
        """


class RoleRows(CoordinatorRoles):
    """Reads the coordinator role from the module's own rows of role grants (D-1057)."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Read the rows through one connection of the module's own file.

        Args:
            connection: The connection.
        """
        self._rows = MembershipRows(connection)

    def is_coordinator(self, person: PersonId, at: dt.datetime) -> bool:
        """Tell whether a person held the coordinator role at an instant.

        Args:
            person: The person.
            at: The instant, in UTC.

        Returns:
            True when a grant of the coordinator role held at that instant.
        """
        return Role.COORDINATOR in self._rows.roles_in_force(person, at)


class ClockErrorCheck(Protocol):
    """Checks the time against the cloud's and gives the error of the computer's clock."""

    def measure(self) -> MeasuredError | None:
        """Ask the sources of the time and measure the computer's clock against them (D-371).

        Returns:
            What the check found, or None when no source gave a time, so that nothing was
            measured.
        """


class CheckedClockError(ClockErrorCheck):
    """Measures the error through the trusted clock's own check (``adapters.clock.StoreClock``)."""

    def __init__(self, time: TimeCheck, episodes: ClockEpisodes) -> None:
        """Join the check of the time with the store of the error that the check keeps.

        Args:
            time: The check, which keeps the error that it measures in ``episodes``.
            episodes: Where the check keeps the error, beside the episode it opens or ends.
        """
        self._time = time
        self._episodes = episodes

    def measure(self) -> MeasuredError | None:
        """Check the time now and give the error that the check kept.

        Returns:
            The error with its episode, or None when no source gave a time. A source that
            fails leaves the error of an earlier check kept, which this check did not measure.
        """
        try:
            self._time.check()
        except TimeSourceError:
            return None
        error = self._episodes.last()
        if error is None:
            return None
        return MeasuredError(error, self._episodes.off_since)


class NotaryWatch(NotaryPort):
    """Passes each request to the notaries and remembers whether one of them answered.

    The send and the stamps that an author carries ask the notaries during the exchange, so the
    witness reads their answers and asks nothing more. A second request would meet the pause of
    15 seconds that the list keeps for each notary (D-371), find no notary and witness while the
    notaries answer, or take the answers that the author's own pending files need (UC-10 E11.3).
    """

    def __init__(self, notaries: NotaryPort) -> None:
        """Watch the answers of a list of notaries.

        Args:
            notaries: The notaries that the exchange asks.
        """
        self._notaries = notaries
        self._answered: bool | None = None

    def stamp(self, file: RecordFile) -> list[StampAnswer]:
        """Ask two notaries to stamp a record file's fingerprint, and note whether one answered.

        Args:
            file: The record file to stamp.

        Returns:
            The notaries' answers, as the list gives them.
        """
        return self._note(self._notaries.stamp(file))

    def stamp_fingerprint(
        self, fingerprint: Fingerprint, besides: frozenset[str] = frozenset()
    ) -> list[StampAnswer]:
        """Ask two notaries to stamp a fingerprint, and note whether one answered.

        Args:
            fingerprint: The SHA-256 to stamp, in hexadecimal.
            besides: The notaries whose stamps the file already holds, by name.

        Returns:
            The notaries' answers, as the list gives them.
        """
        return self._note(self._notaries.stamp_fingerprint(fingerprint, besides))

    def heard(self) -> bool | None:
        """Give whether a notary answered since the last reading, and start the next count.

        Returns:
            True when a notary answered, False when every request found none, and None when
            nothing asked the notaries.
        """
        answered, self._answered = self._answered, None
        return answered

    def _note(self, answers: list[StampAnswer]) -> list[StampAnswer]:
        self._answered = bool(answers) or bool(self._answered)
        return answers


def valid_witnesses(
    carried: Iterable[CarriedWitness],
    holders: Mapping[ComputerKeyId, PersonId],
    coordinators: CoordinatorRoles,
) -> dict[Fingerprint, list[dt.datetime]]:
    """Give the times of the valid witnesses of each file, as the module docstring defines them.

    Args:
        carried: The witness records carried by the files that passed the arrival check.
        holders: The holder of each key that the chain of trust names (D-954).
        coordinators: Who held the coordinator role, and when.

    Returns:
        The times of each file's valid witnesses, under the file's fingerprint.
    """
    valid: dict[Fingerprint, list[dt.datetime]] = {}
    for record in carried:
        witness = SignedWitness.read(record)
        if (
            witness is not None
            and record.counts
            and record.witnessed_by != record.signed_by
            and holders.get(witness.signed_by) == witness.author
            and coordinators.is_coordinator(witness.author, witness.received_at)
        ):
            valid.setdefault(witness.file, []).append(witness.received_at)
    return valid


def earliest_proof(stamped_at: dt.datetime, witnessed_at: Iterable[dt.datetime]) -> dt.datetime:
    """Give the time from which a file with two valid stamps counts: its earliest proof (D-908).

    A witness made after the stamps therefore changes nothing (UC-10 E16).

    Args:
        stamped_at: The later of the file's two valid stamps.
        witnessed_at: The times of the file's valid witnesses.

    Returns:
        The earliest of these times.
    """
    return min([stamped_at, *witnessed_at])


def far_apart(witnessed_at: Collection[dt.datetime]) -> bool:
    """Tell whether a file's valid witnesses lie more than five minutes apart (D-908).

    Args:
        witnessed_at: The times of the file's valid witnesses.

    Returns:
        True when the latest lies more than five minutes after the earliest.
    """
    return bool(witnessed_at) and max(witnessed_at) - min(witnessed_at) > WITNESSES_APART


class Witnessing:  # pylint: disable=too-many-instance-attributes  # One field per service it reads.
    """Witnesses, on a coordinator's computer, the received files that wait for their stamps."""

    def __init__(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # The witness needs each of these services, none twice.
        self,
        *,
        computer: ThisComputer,
        store: ExchangeStore,
        outbox: RecordOutbox,
        folders: FolderPlan,
        notary: NotaryWatch,
        clock: TrustedClock,
        roles: CoordinatorRoles,
        clock_error: ClockErrorCheck,
        holders: KeyHolders,
        notices: StoreNotices | None = None,
    ) -> None:
        """Set the witnessing over its services.

        Args:
            computer: Who this computer is.
            store: The exchange's rows, which tell the files that wait for their stamps.
            outbox: Where a witness record waits to be sent.
            folders: The folders this computer writes, whose outbox records it reads.
            notary: The notaries that the exchange asked, which the witnessing reads first.
            clock: The trusted clock, which dates the witness record (D-371).
            roles: Who held the coordinator role, and when.
            clock_error: The check of this computer's clock against the cloud's (D-602).
            holders: The holder of each key that the chain of trust names (D-954).
            notices: The Desktop shell's notices to this computer's person; None tells no one.
        """
        self._computer = computer
        self._store = store
        self._outbox = outbox
        self._folders = folders
        self._notary = notary
        self._clock = clock
        self._roles = roles
        self._clock_error = clock_error
        self._holders = holders
        self._notices = notices
        self._clock_off = None if notices is None else ClockOffNotice(notices)

    def witness(self, member: PersonId) -> int:
        """Witness each file that waits for its stamps, when no notary answers (UC-10 E11.4).

        Only a coordinator's computer witnesses, and it witnesses each file once. The exchange
        runs it after the send and the author's stamps, whose requests tell whether a notary
        answers. When no request was made, the notaries are asked once with the first such
        file's fingerprint; their answers serve no file, since only the author's next file
        carries a file's stamps (D-597). When a notary answers, nothing is witnessed. Otherwise
        the computer checks its clock against the cloud's. When the clock lies more than two
        minutes off, or no source gives the time, nothing is witnessed, and the next exchange
        tries again (D-602).

        Args:
            member: This computer's person, who signs the witness records.

        Returns:
            The number of witness records put in the outbox.
        """
        heard = self._notary.heard()
        now = self._clock.now()
        if not self._roles.is_coordinator(member, now):
            return 0
        done = self._witnessed_here()
        pending = [
            file
            for file in self._store.files_in(FileState.WAITING_FOR_STAMPS)
            if file.key != self._computer.key
            and file.fingerprint is not None
            and file.fingerprint not in done
        ]
        if not pending:
            return 0
        if heard is None:
            heard = bool(self._notary.stamp_fingerprint(_fingerprint(pending[0])))
        if heard:
            return 0
        measured = self._clock_error.measure()
        if measured is None:
            return 0
        if clock_is_off(measured.error):
            if self._clock_off is not None:
                self._clock_off.tell(member, measured)
            return 0
        maker = RecordMaker(self._clock, self._computer.key)
        # One witness per file, with the time this computer first saw the file, which its
        # trusted clock gave from the cloud's time (D-371, D-908).
        for file in sorted(pending, key=lambda item: item.path):
            body = WitnessBody(file=_fingerprint(file), received_at=file.seen_at)
            self._outbox.append(maker.make(WITNESS_RECORD, body, author=member))
        return len(pending)

    def tell(self, member: PersonId) -> None:
        """Tell this computer's coordinator of the files that witnesses or stamps leave unclear.

        A coordinator hears of each file still without its two stamps a day after this computer
        first saw it, whether it waits, counts from a witness or holds one stamp (D-599, D-908).
        A coordinator also hears of each file whose valid witnesses lie more than five minutes
        apart. Each notice names its file, so a second exchange lists nothing new.

        Args:
            member: This computer's person.
        """
        now = self._clock.now()
        if self._notices is None or not self._roles.is_coordinator(member, now):
            return
        unstamped = [
            *self._store.files_in(FileState.WAITING_FOR_STAMPS),
            *(
                file
                for file in self._store.files_in(FileState.ACCEPTED)
                if file.provisional is not None
            ),
        ]
        for file in unstamped:
            if file.seen_at + DAY_WITHOUT_STAMPS <= now:
                text = json.dumps({"file": file.path, "since": file.seen_at.isoformat()})
                self._notices.tell(member, NoticeKind.STAMP_PENDING, text, file.path)
        witnessed = valid_witnesses(
            self._store.carried_witnesses(), self._holders.holders(), self._roles
        )
        for fingerprint, times in sorted(witnessed.items()):
            if far_apart(times):
                text = json.dumps(
                    {
                        "file": fingerprint,
                        "first": min(times).isoformat(),
                        "last": max(times).isoformat(),
                    }
                )
                occasion = f"witnesses of {fingerprint}"
                self._notices.tell(member, NoticeKind.WITNESSES_APART, text, occasion)

    def _witnessed_here(self) -> set[Fingerprint]:
        """Give the files that this computer's key witnessed, sent or still in the outbox."""
        done = {
            Fingerprint(str(record.body.get("file")))
            for folder in self._folders.written()
            for record in self._outbox.records_for(folder)
            if record.type == WITNESS_RECORD
        }
        for carried in self._store.carried_witnesses():
            witness = SignedWitness.read(carried)
            if witness is not None and witness.signed_by == self._computer.key:
                done.add(witness.file)
        return done


def _fingerprint(file: ReceivedFile) -> Fingerprint:
    if file.fingerprint is None:
        message = "a file waits for its stamps only after its check gave it a fingerprint"
        raise ValueError(message)
    return file.fingerprint
