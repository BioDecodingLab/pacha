"""The arrival check of each act: its key, its author's access and her roles at its arrival.

A record that a valid file carries still counts only when its author could make it at the moment
it arrived, which the later stamp of its file fixes (D-370, D-371). Every computer reads the same
records in the same arrival order and folds the same membership records, so every computer
reaches the same verdict, whatever order it downloaded the files in (D-694). A record that fails
stays in the history, marked not counted with its reason (UC-10 E18, E19, E23).

The check reads the following, each as the records that arrived before the act left it:

- the key that signed the act: revoked, or registered to another person;
- the author's access: removed from the organisation, or set inactive;
- her roles in force: one operation that writes the record's type must admit them;
- whether PACHA can read the act: a type that no operation writes, or a membership body that
  does not read.
"""

import datetime as dt
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final, Protocol

from pacha.shared_kernel.bus import Arrival
from pacha.shared_kernel.enumerations import PersonStatus, RefusedActReason, Role
from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId, RecordId
from pacha.shared_kernel.records import Record
from pacha.synchronisation import records
from pacha.synchronisation.act_writers import RECORD_WRITERS
from pacha.synchronisation.domain import points_beyond_sign_up
from pacha.synchronisation.role_matrix import ROLE_MATRIX

_FOUNDING: Final = "found_organisation"
# The operations that ask for no role act on the author herself: her sign-up, her names and
# language, and her own computers' keys. Each counts only about her (UC-44, UC-36 V8, D-954).
_ABOUT_HERSELF: Final = frozenset(
    {
        "change_display_name",
        "change_language",
        "sign_up",
        "make_computer_key",
        "register_computer_key",
        "disconnect_computer",
    }
)
# PACHA itself writes the record that carries a pending file's stamps, with no operation, so
# only the key rules judge it (D-597).
_WITHOUT_OPERATION: Final = frozenset({records.FILE_STAMPS})

_REVOKED: Final = "the key that signed it was revoked before it arrived"
_OTHER_KEY: Final = "the key that signed it is registered to another person"
_UNKNOWN_TYPE: Final = "no version of PACHA writes a record of this type"
_UNREADABLE_BODY: Final = "its body does not read as a record of its type"
_ACCESS_ENDED: Final = "its author's access had ended when it arrived"
_NO_MEMBER: Final = "its author was no member of the organisation when it arrived"
_NO_ROLE: Final = "its author held no role that allows it when it arrived"
_SECOND_FOUNDING: Final = "the organisation was already founded when it arrived"


@dataclass(frozen=True, slots=True)
class ActRefusal:
    """Why an act does not count.

    Attributes:
        reason: The cause that the coordinators' list of refused acts shows (UC-10 E18, E23).
        words: The reason in words, which the record keeps (D-370).
    """

    reason: RefusedActReason
    words: str


class ActCheck(Protocol):
    """Judges the acts that arrive against the membership that the earlier records left."""

    @property
    def types(self) -> frozenset[str]:
        """The record types whose earlier counted records the check folds."""

    def judge(
        self, earlier: Iterable[Record], arriving: Sequence[Arrival]
    ) -> list[ActRefusal | None]:
        """Judge each arriving record in arrival order.

        Args:
            earlier: The counted records of ``types`` that arrived before the first arriving
                record, in arrival order.
            arriving: The records to judge, in arrival order.

        Returns:
            For each arriving record, why it does not count, or None when it counts.
        """


@dataclass(frozen=True, slots=True)
class _Grant:
    role: Role
    valid_from: dt.datetime
    valid_to: dt.datetime | None

    def holds_at(self, moment: dt.datetime) -> bool:
        """Tell whether the grant is in force at an instant, its last instant included (D-265)."""
        return self.valid_from <= moment and (self.valid_to is None or moment <= self.valid_to)


class Membership:
    """Who belongs to the organisation, with which keys and roles, as the arrived records left it.

    Each counted membership record changes the membership from its own arrival on, never from the
    time it carries, so a computer whose clock was set back gains nothing (UC-10 E19, IFR-7).
    """

    def __init__(self) -> None:
        """Start before the founding, with nobody."""
        self.founder: PersonId | None = None
        self._members: set[PersonId] = set()
        self._inactive: set[PersonId] = set()
        self._removed: set[PersonId] = set()
        self._owners: dict[ComputerKeyId, PersonId] = {}
        self._revoked: set[ComputerKeyId] = set()
        self._grants: dict[RecordId, tuple[PersonId, _Grant]] = {}

    def refusal_of(
        self, record: Record, at: dt.datetime, founding: PersonId | None = None
    ) -> ActRefusal | None:
        """Judge one act against the membership at its arrival.

        Args:
            record: The act.
            at: Its arrival, the later stamp of its file (D-371).
            founding: The founder, when the act's own file founded the organisation.

        Returns:
            Why the act does not count, or None when it counts.
        """
        if record.key in self._revoked:
            return ActRefusal(RefusedActReason.KEY_REVOKED, _REVOKED)
        owner = self._owners.get(record.key)
        if owner is not None and owner != record.author:
            return ActRefusal(RefusedActReason.ACT_NOT_ALLOWED, _OTHER_KEY)
        if record.type in _WITHOUT_OPERATION:
            return None
        writers = RECORD_WRITERS.get(record.type)
        if writers is None:
            return ActRefusal(RefusedActReason.UNREADABLE, _UNKNOWN_TYPE)
        if not _readable(record):
            return ActRefusal(RefusedActReason.UNREADABLE, _UNREADABLE_BODY)
        return self._author_refusal(record, at, writers, founding)

    def _author_refusal(
        self,
        record: Record,
        at: dt.datetime,
        writers: tuple[str, ...],
        founding: PersonId | None,
    ) -> ActRefusal | None:
        author = record.author
        if author in self._removed or author in self._inactive:
            return ActRefusal(RefusedActReason.ACT_NOT_ALLOWED, _ACCESS_ENDED)
        if record.type == records.FOUNDING_RECORD:
            # Only the first founding counts; a later one would make its author a coordinator of
            # an organisation that someone else founded (UC-10 E23).
            founded = self.founder is not None
            return (
                ActRefusal(RefusedActReason.ACT_NOT_ALLOWED, _SECOND_FOUNDING) if founded else None
            )
        if founding == author and _FOUNDING in writers:
            # The file that founds the organisation carries the founder's own person, role and
            # organisation, which she writes before any role exists (UC-46).
            return None
        about_herself = _about_herself(record, self._owners)
        if author not in self._members and not about_herself:
            return ActRefusal(RefusedActReason.ACT_NOT_ALLOWED, _NO_MEMBER)
        held = self.roles_of(author, at)
        if any(_admits(operation, held, about_herself=about_herself) for operation in writers):
            return None
        return ActRefusal(RefusedActReason.ACT_NOT_ALLOWED, _NO_ROLE)

    def roles_of(self, person: PersonId, at: dt.datetime) -> frozenset[Role]:
        """Give the roles that a person holds at an instant.

        Args:
            person: The person.
            at: The instant.

        Returns:
            The roles of her grants in force at that instant.
        """
        return frozenset(
            grant.role
            for holder, grant in self._grants.values()
            if holder == person and grant.holds_at(at)
        )

    def take(self, record: Record) -> None:
        """Fold a counted record into the membership.

        Args:
            record: A record that counts; a type that changes no membership changes nothing.
        """
        folds: Mapping[str, Callable[[Record], None]] = {
            records.FOUNDING_RECORD: self._found,
            records.PERSON: self._person,
            records.ROLE_GRANT: self._grant,
            records.COMPUTER_KEY_REGISTRATION: self._registration,
            records.COMPUTER_KEY_REVOCATION: self._revocation,
            records.PERSON_REMOVAL: self._removal,
        }
        fold = folds.get(record.type)
        if fold is not None and _readable(record):
            fold(record)

    def _found(self, record: Record) -> None:
        body = records.read_body(records.FoundingBody, record)
        self.founder = body.coordinator
        self._members.add(body.coordinator)
        self._owners[body.computer_key] = body.coordinator

    def _person(self, record: Record) -> None:
        body = records.read_body(records.PersonBody, record)
        self._members.add(body.person)
        if body.status is PersonStatus.INACTIVE:
            self._inactive.add(body.person)
        elif body.status is PersonStatus.ACTIVE:
            self._inactive.discard(body.person)

    def _grant(self, record: Record) -> None:
        body = records.read_body(records.RoleGrantBody, record)
        # A record that ends or changes a grant supersedes the grant's record (D-265), and a
        # removal ends the grant from the removal's own arrival.
        if record.superseded_record is not None:
            self._grants.pop(record.superseded_record, None)
        if body.removed_at is None:
            grant = _Grant(body.role, body.valid_from, body.valid_to)
            self._grants[record.identifier] = (body.person, grant)

    def _registration(self, record: Record) -> None:
        body = records.read_body(records.ComputerKeyRegistrationBody, record)
        # The first registration of a key names its person; a later one cannot hand it over.
        self._owners.setdefault(body.computer_key, body.person)

    def _revocation(self, record: Record) -> None:
        body = records.read_body(records.ComputerKeyRevocationBody, record)
        self._revoked.add(body.computer_key)

    def _removal(self, record: Record) -> None:
        body = records.read_body(records.PersonRemovalBody, record)
        self._removed.add(body.person)


# Each membership type with the model of its body; ``Membership.take`` folds each of them.
_BODIES: Final[Mapping[str, type[FrozenModel]]] = MappingProxyType(
    {
        records.FOUNDING_RECORD: records.FoundingBody,
        records.PERSON: records.PersonBody,
        records.ROLE_GRANT: records.RoleGrantBody,
        records.COMPUTER_KEY_REGISTRATION: records.ComputerKeyRegistrationBody,
        records.COMPUTER_KEY_REVOCATION: records.ComputerKeyRevocationBody,
        records.PERSON_REMOVAL: records.PersonRemovalBody,
    }
)


class MembershipCheck(ActCheck):
    """The arrival check of acts that every computer runs (D-370)."""

    @property
    def types(self) -> frozenset[str]:
        """The membership types that the check folds."""
        return frozenset(_BODIES)

    def judge(
        self, earlier: Iterable[Record], arriving: Sequence[Arrival]
    ) -> list[ActRefusal | None]:
        """Judge each arriving record in arrival order, folding each one that counts.

        The records of one file share their arrival. When that file founds the organisation, its
        founding record counts first, and the founder's other records in it count as the founding
        writes them, before any role exists (UC-46).

        Args:
            earlier: The counted membership records that arrived before, in arrival order.
            arriving: The records to judge, in arrival order.

        Returns:
            For each arriving record, why it does not count, or None when it counts.
        """
        membership = Membership()
        for record in earlier:
            membership.take(record)
        verdicts: dict[RecordId, ActRefusal | None] = {}
        for group in _by_arrival(arriving):
            founded_before = membership.founder is not None
            # The founding record of a file goes first, since the founder's other records in
            # that file count by it; the sort keeps the arrival order of the rest.
            for arrival in sorted(
                group, key=lambda item: item.record.type != records.FOUNDING_RECORD
            ):
                founding = None if founded_before else membership.founder
                refusal = membership.refusal_of(arrival.record, arrival.key.stamp, founding)
                verdicts[arrival.record.identifier] = refusal
                if refusal is None:
                    membership.take(arrival.record)
        return [verdicts[arrival.record.identifier] for arrival in arriving]


def _admits(operation: str, held: frozenset[Role], *, about_herself: bool) -> bool:
    if operation == _FOUNDING:
        # Only the founding file admits what the founding writes, which ``founding`` says.
        return False
    if operation in _ABOUT_HERSELF:
        return about_herself
    return ROLE_MATRIX.admits(operation, held)


def _by_arrival(arriving: Sequence[Arrival]) -> list[list[Arrival]]:
    groups: list[list[Arrival]] = []
    for arrival in arriving:
        if groups and groups[-1][0].key.stamp == arrival.key.stamp:
            groups[-1].append(arrival)
        else:
            groups.append([arrival])
    return groups


def _about_herself(record: Record, owners: Mapping[ComputerKeyId, PersonId]) -> bool:
    # A sign-up, a change of her names or language and her own keys concern the author alone,
    # so they need no role; any other field of a Person record about her does (UC-36 E2).
    author = str(record.author)
    if record.type == records.PERSON:
        return record.body.get("person") == author and not points_beyond_sign_up(
            record, record.author
        )
    if record.type == records.COMPUTER_KEY_REGISTRATION:
        return record.body.get("person") == author
    if record.type == records.COMPUTER_KEY_REVOCATION:
        key = record.body.get("computer_key")
        return isinstance(key, str) and owners.get(ComputerKeyId(key)) == record.author
    return False


def _readable(record: Record) -> bool:
    model = _BODIES.get(record.type)
    if model is None:
        return True
    try:
        records.read_body(model, record)
    except ValueError:  # Pydantic's ValidationError is a ValueError.
        return False
    return True
