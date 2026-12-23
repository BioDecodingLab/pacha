"""The arrival check of each act: its key, its author's access and her roles at its arrival.

A record that a valid file carries still counts only when its author could make it at the moment
it arrived, which the later stamp of its file fixes (D-370, D-371). Every computer reads the same
records in the same arrival order and folds the same membership records, so every computer
reaches the same verdict, whatever order it downloaded the files in (D-694). A record that fails
stays in the history, marked not counted with its reason (UC-10 E18, E19, E23).

The check reads the following, each as the records that arrived before the act left it:

- the key that signed the act's file: revoked, or held by another person; the key that the act's
  envelope names must also be its author's, since the sender writes the envelope;
- the author's access: removed from the organisation, or set inactive;
- her roles in force: one operation that writes the record's type must admit them;
- whether PACHA can read the act: a type that no operation writes, a membership body that does
  not read, or an answer copy whose line does not match its fingerprint.

A coordinator may later count an act that arrived too late: its author's access, or a role that
allowed the act, ended before the act arrived (CE-7, UC-10 E9). No coordinator can count an act
refused for any other cause (UC-10 E18, E23). The check therefore looks for the other causes
first. For example, an annotator who grants himself the coordinator role after his access ended
held no role that allows the grant, so the grant stays among the acts that nobody can count.
"""

import datetime as dt
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final, Protocol

from pacha.shared_kernel.bus import Arrival
from pacha.shared_kernel.enumerations import PersonStatus, RefusedActReason, Role
from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId, RecordId
from pacha.shared_kernel.records import Record
from pacha.synchronisation import records
from pacha.synchronisation.answer_copies import ANSWER_COPY, AnswerCopyBody
from pacha.synchronisation.domain import points_beyond_sign_up
from pacha.synchronisation.role_matrix import ROLE_MATRIX
from pacha.synchronisation.written_types import WRITERS

_FOUNDING: Final = "found_organisation"
# Six operations that ask for no role act on the author herself: her sign-up, her names and
# language, and her own computers' keys. Each counts only about her (UC-44, UC-36 V8, D-954).
# Any other operation without a row of the role matrix admits every member and checks its own
# input, as role_matrix.py says (D-190).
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
# PACHA itself writes the record that carries a pending file's stamps and a coordinator's witness
# of such a file, with no operation, so only the key rules judge them (D-597, D-908). The witness
# checks its author's coordinator role itself (pacha.synchronisation.witnesses).
_WITHOUT_OPERATION: Final = frozenset({records.FILE_STAMPS, records.WITNESS_RECORD})

_REVOKED: Final = "the key that signed it was revoked before it arrived"
_OTHER_KEY: Final = "the key that signed it is registered to another person"
_NAMED_KEY: Final = "the key that it names is registered to another person"
_UNKNOWN_TYPE: Final = "no version of PACHA writes a record of this type"
_UNREADABLE_BODY: Final = "its body does not read as a record of its type"
_FALSE_COPY: Final = "the answer that it carries is not the one that its fingerprint names"
_MEMBERSHIP_ENDED: Final = "its author's access had ended when it arrived"
_NO_MEMBER: Final = "its author was no member of the organisation when it arrived"
_NO_ROLE: Final = "its author held no role that allows it when it arrived"
_ROLE_ENDED: Final = "its author's role that allows it had ended when it arrived"
_SECOND_FOUNDING: Final = "the organisation was already founded when it arrived"


@dataclass(frozen=True, slots=True)
class ActRefusal:
    """Why an act does not count.

    Attributes:
        reason: The cause that the coordinators' list of refused acts shows (UC-10 E18, E23).
        words: The reason in words, which the record keeps (D-370).
        coordinator_may_count: Whether the act only arrived too late, after its author's access or
            a role that allowed it ended, so a coordinator may still count it (CE-7, UC-10 E9).
    """

    reason: RefusedActReason
    words: str
    coordinator_may_count: bool = False


@dataclass(frozen=True, slots=True)
class ArrivedAct:
    """One arrived record to judge, with the key that signed the file that carried it.

    The envelope's key is the sender's own text, while the Rust check verified the file's
    signature against the key that the file's first line names (D-581, D-1046). A copy of a
    record that its author sent again under a new key keeps naming the older key (UC-10 E12).

    Attributes:
        arrival: The record and its arrival key.
        signed_by: The key that signed the record's file.
    """

    arrival: Arrival
    signed_by: ComputerKeyId


class KeyHolders(Protocol):
    """Names the person who holds each key that the chain of trust makes trusted (D-954)."""

    def holders(self) -> Mapping[ComputerKeyId, PersonId]:
        """Give the holder of each key that the founding record or a countersignature names.

        Returns:
            Each such key's holder, under the key's fingerprint.
        """


class ActCheck(Protocol):
    """Judges the acts that arrive against the membership that the earlier records left."""

    @property
    def types(self) -> frozenset[str]:
        """The record types whose earlier counted records the check folds."""

    def judge(
        self,
        earlier: Iterable[ArrivedAct],
        arriving: Iterable[ArrivedAct],
        holders: Mapping[ComputerKeyId, PersonId],
    ) -> Iterator[tuple[ArrivedAct, ActRefusal | None]]:
        """Judge each arriving act in arrival order.

        The check reads the acts one arrival at a time, so a long history never sits in memory
        whole (QA-4).

        Args:
            earlier: The counted records of ``types`` that arrived before the first arriving
                act, in arrival order, each with the key that signed its file.
            arriving: The acts to judge, in arrival order.
            holders: The holder of each key that the chain of trust names (D-954).

        Yields:
            Each act with why it does not count, or with None when it counts. The acts of one
            arrival come out together, once the check has read them all.
        """


@dataclass(frozen=True, slots=True)
class _Grant:
    role: Role
    valid_from: dt.datetime
    valid_to: dt.datetime | None

    def holds_at(self, moment: dt.datetime) -> bool:
        """Tell whether the grant is in force at an instant, its last instant included (D-265)."""
        return self.valid_from <= moment and not self.expired_at(moment)

    def expired_at(self, moment: dt.datetime) -> bool:
        """Tell whether the grant's end date lies before an instant (D-278)."""
        return self.valid_to is not None and self.valid_to < moment


class _Holders:
    """Who holds each key, as the arrival check of acts reads it.

    The founding record or the coordinator's countersignature that made a key trusted names its
    holder once and for all, whenever that record arrives (D-954). A key that the chain of trust
    does not name, such as this computer's own key before its countersignature arrives, takes the
    person of the first counted registration that a file of that same key carried.
    """

    def __init__(self, chain: Mapping[ComputerKeyId, PersonId]) -> None:
        """Start from the holders that the chain of trust names.

        Args:
            chain: The holder of each key that the chain of trust names.
        """
        self._chain = chain
        self._registered: dict[ComputerKeyId, PersonId] = {}

    def of(self, key: ComputerKeyId) -> PersonId | None:
        """Give the person who holds a key, or None while no record names one.

        Args:
            key: The key, by its full fingerprint.

        Returns:
            The key's holder, or None.
        """
        holder = self._chain.get(key)
        return holder if holder is not None else self._registered.get(key)

    def found(self, key: ComputerKeyId, founder: PersonId) -> None:
        """Name the founder as the holder of the founding record's first key.

        Args:
            key: The founding record's first key.
            founder: The founder.
        """
        self._registered[key] = founder

    def register(self, key: ComputerKeyId, person: PersonId) -> None:
        """Name a key's holder from its first registration in a file of that key.

        Args:
            key: The registered key.
            person: The person whom the registration names; a later one cannot hand it over.
        """
        self._registered.setdefault(key, person)


class _RoleGrants:
    """The grants of roles, with the roles that each person held and lost."""

    def __init__(self) -> None:
        # An expired grant stays here, since its end date alone tells that it ended.
        self._given: dict[RecordId, tuple[PersonId, _Grant]] = {}
        # The roles that a removal ended, by the person who held them.
        self._removed: dict[PersonId, set[Role]] = {}

    def take(self, record: Record, arrived_at: dt.datetime) -> None:
        """Give a role, or end the grant whose record this one names."""
        body = records.read_body(records.RoleGrantBody, record)
        # A record that ends or changes a grant supersedes the grant's record (D-265), and a
        # removal ends the grant from the removal's own arrival.
        replaced = (
            None
            if record.superseded_record is None
            else self._given.pop(record.superseded_record, None)
        )
        if body.removed_at is None:
            grant = _Grant(body.role, body.valid_from, body.valid_to)
            self._given[record.identifier] = (body.person, grant)
        elif replaced is not None:
            holder, removed = replaced
            # A grant removed before its first instant never gave its role.
            if removed.valid_from <= arrived_at:
                self._removed.setdefault(holder, set()).add(removed.role)

    def in_force(self, person: PersonId, at: dt.datetime) -> frozenset[Role]:
        """Give the roles that a person holds at an instant."""
        return frozenset(
            grant.role
            for holder, grant in self._given.values()
            if holder == person and grant.holds_at(at)
        )

    def ended(self, person: PersonId, at: dt.datetime) -> frozenset[Role]:
        """Give the roles that a person held and that ended before an instant (UC-10 E9)."""
        expired = {
            grant.role
            for holder, grant in self._given.values()
            if holder == person and grant.expired_at(at)
        }
        return frozenset(expired | self._removed.get(person, set()))


class Membership:
    """Who belongs to the organisation, with which keys and roles, as the arrived records left it.

    Each counted membership record changes the membership from its own arrival on, never from the
    time it carries, so a computer whose clock was set back gains nothing (UC-10 E19, IFR-7). A
    key's holder is the exception: the record that made the key trusted names it once and for
    all, whenever that record arrives (D-954).
    """

    def __init__(self, holders: Mapping[ComputerKeyId, PersonId]) -> None:
        """Start before the founding, with nobody.

        Args:
            holders: The holder of each key that the chain of trust names (D-954).
        """
        self._holders = _Holders(holders)
        self.founder: PersonId | None = None
        self._members: set[PersonId] = set()
        self._inactive: set[PersonId] = set()
        self._removed: set[PersonId] = set()
        self._revoked: set[ComputerKeyId] = set()
        self._grants = _RoleGrants()

    def refusal_of(self, act: ArrivedAct, founding: PersonId | None = None) -> ActRefusal | None:
        """Judge one act against the membership at its arrival.

        Args:
            act: The act, with the key that signed its file.
            founding: The founder, when the act's own file founded the organisation.

        Returns:
            Why the act does not count, or None when it counts.
        """
        record = act.arrival.record
        refused_key = self._key_refusal(act)
        if refused_key is not None or record.type in _WITHOUT_OPERATION:
            return refused_key
        writers = WRITERS.get(record.type)
        if writers is None:
            return ActRefusal(RefusedActReason.UNREADABLE, _UNKNOWN_TYPE)
        if not _readable(record):
            words = _FALSE_COPY if record.type == ANSWER_COPY else _UNREADABLE_BODY
            return ActRefusal(RefusedActReason.UNREADABLE, words)
        return self._author_refusal(record, act.arrival.key.stamp, writers, founding)

    def _key_refusal(self, act: ArrivedAct) -> ActRefusal | None:
        record = act.arrival.record
        # The key that signed the file decides, since anyone may write any key into an envelope;
        # a revoked member who names a coordinator's key in her records still signs with her own
        # (UC-10 E15, E18).
        if act.signed_by in self._revoked:
            return ActRefusal(RefusedActReason.KEY_REVOKED, _REVOKED)
        if self._holders.of(act.signed_by) not in {None, record.author}:
            return ActRefusal(RefusedActReason.ACT_NOT_ALLOWED, _OTHER_KEY)
        # A record sent again under a new key names an older key of the same author (UC-10 E12),
        # so the named key may be revoked; it must still be hers.
        if self._holders.of(record.key) not in {None, record.author}:
            return ActRefusal(RefusedActReason.ACT_NOT_ALLOWED, _NAMED_KEY)
        return None

    def _author_refusal(
        self,
        record: Record,
        at: dt.datetime,
        writers: tuple[str, ...],
        founding: PersonId | None,
    ) -> ActRefusal | None:
        lacking = self._permission_refusal(record, at, writers, founding)
        # A cause that no coordinator can lift goes first, so an act that no role of its author
        # ever allowed never joins the acts that a coordinator may count (UC-10 E23.1).
        if lacking is not None and not lacking.coordinator_may_count:
            return lacking
        if record.author in self._removed or record.author in self._inactive:
            return ActRefusal(
                RefusedActReason.ACT_NOT_ALLOWED, _MEMBERSHIP_ENDED, coordinator_may_count=True
            )
        return lacking

    def _permission_refusal(
        self,
        record: Record,
        at: dt.datetime,
        writers: tuple[str, ...],
        founding: PersonId | None,
    ) -> ActRefusal | None:
        """Judge the act by its author's membership and roles, whether or not her access ended."""
        author = record.author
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
        about_herself = _about_herself(record, self._holders.of)
        if author not in self._members and not about_herself:
            return ActRefusal(RefusedActReason.ACT_NOT_ALLOWED, _NO_MEMBER)

        def allowed_by(held: frozenset[Role]) -> bool:
            return any(
                _admits(operation, held, about_herself=about_herself) for operation in writers
            )

        if allowed_by(self.roles_of(author, at)):
            return None
        ended = allowed_by(self._grants.ended(author, at))
        return ActRefusal(
            RefusedActReason.ACT_NOT_ALLOWED,
            _ROLE_ENDED if ended else _NO_ROLE,
            coordinator_may_count=ended,
        )

    def roles_of(self, person: PersonId, at: dt.datetime) -> frozenset[Role]:
        """Give the roles that a person holds at an instant.

        Args:
            person: The person.
            at: The instant.

        Returns:
            The roles of her grants in force at that instant.
        """
        return self._grants.in_force(person, at)

    def take(self, act: ArrivedAct) -> None:
        """Fold a counted act into the membership.

        Args:
            act: An act that counts, with the key that signed its file; a type that changes no
                membership changes nothing.
        """
        folds: Mapping[str, Callable[[ArrivedAct], None]] = {
            records.FOUNDING_RECORD: self._found,
            records.PERSON: self._person,
            records.ROLE_GRANT: self._grant,
            records.COMPUTER_KEY_REGISTRATION: self._registration,
            records.COMPUTER_KEY_REVOCATION: self._revocation,
            records.PERSON_REMOVAL: self._removal,
        }
        fold = folds.get(act.arrival.record.type)
        if fold is not None and _readable(act.arrival.record):
            fold(act)

    def _found(self, act: ArrivedAct) -> None:
        body = records.read_body(records.FoundingBody, act.arrival.record)
        self.founder = body.coordinator
        self._members.add(body.coordinator)
        self._holders.found(body.computer_key, body.coordinator)

    def _person(self, act: ArrivedAct) -> None:
        body = records.read_body(records.PersonBody, act.arrival.record)
        self._members.add(body.person)
        if body.status is PersonStatus.INACTIVE:
            self._inactive.add(body.person)
        elif body.status is PersonStatus.ACTIVE:
            self._inactive.discard(body.person)

    def _grant(self, act: ArrivedAct) -> None:
        self._grants.take(act.arrival.record, act.arrival.key.stamp)

    def _registration(self, act: ArrivedAct) -> None:
        body = records.read_body(records.ComputerKeyRegistrationBody, act.arrival.record)
        # Only a file of the registered key proves that its writer holds that key. A member who
        # copies another person's new key into a registration of his own claims nothing, since
        # his own key signed it (UC-10 E15, D-954).
        if act.signed_by == body.computer_key:
            self._holders.register(body.computer_key, body.person)

    def _revocation(self, act: ArrivedAct) -> None:
        body = records.read_body(records.ComputerKeyRevocationBody, act.arrival.record)
        self._revoked.add(body.computer_key)

    def _removal(self, act: ArrivedAct) -> None:
        body = records.read_body(records.PersonRemovalBody, act.arrival.record)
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
# The types whose bodies the check reads before it judges their authors. An answer copy changes no
# membership, but its body must prove the line that it carries: the bus hands the carried answer
# on, and no later check looks at it (UC-10 E13, D-1092).
_CHECKED_BODIES: Final[Mapping[str, type[FrozenModel]]] = MappingProxyType(
    {**_BODIES, ANSWER_COPY: AnswerCopyBody}
)


class MembershipCheck(ActCheck):
    """The arrival check of acts that every computer runs (D-370)."""

    @property
    def types(self) -> frozenset[str]:
        """The membership types that the check folds."""
        return frozenset(_BODIES)

    def judge(
        self,
        earlier: Iterable[ArrivedAct],
        arriving: Iterable[ArrivedAct],
        holders: Mapping[ComputerKeyId, PersonId],
    ) -> Iterator[tuple[ArrivedAct, ActRefusal | None]]:
        """Judge each arriving act in arrival order, folding each one that counts.

        The records of one file share their arrival. When that file founds the organisation, its
        founding record counts first, and the founder's other records in it count as the founding
        writes them, before any role exists (UC-46).

        Args:
            earlier: The counted membership records that arrived before, in arrival order, each
                with the key that signed its file.
            arriving: The acts to judge, in arrival order.
            holders: The holder of each key that the chain of trust names (D-954).

        Yields:
            Each act with why it does not count, or with None when it counts.
        """
        membership = Membership(holders)
        for act in earlier:
            membership.take(act)
        for group in _by_arrival(arriving):
            founded_before = membership.founder is not None
            # The founding record of a file goes first, since the founder's other records in
            # that file count by it; the sort keeps the arrival order of the rest.
            for act in sorted(
                group, key=lambda item: item.arrival.record.type != records.FOUNDING_RECORD
            ):
                founding = None if founded_before else membership.founder
                refusal = membership.refusal_of(act, founding)
                if refusal is None:
                    membership.take(act)
                yield act, refusal


def _admits(operation: str, held: frozenset[Role], *, about_herself: bool) -> bool:
    if operation == _FOUNDING:
        # Only the founding file admits what the founding writes, which ``founding`` says.
        return False
    if operation in _ABOUT_HERSELF:
        return about_herself
    return ROLE_MATRIX.admits(operation, held)


def _by_arrival(arriving: Iterable[ArrivedAct]) -> Iterator[list[ArrivedAct]]:
    group: list[ArrivedAct] = []
    for act in arriving:
        if group and group[0].arrival.key.stamp != act.arrival.key.stamp:
            yield group
            group = []
        group.append(act)
    if group:
        yield group


def _about_herself(record: Record, holder_of: Callable[[ComputerKeyId], PersonId | None]) -> bool:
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
        return isinstance(key, str) and holder_of(ComputerKeyId(key)) == record.author
    return False


def _readable(record: Record) -> bool:
    model = _CHECKED_BODIES.get(record.type)
    # A blanked answer copy holds no line to check and gives no answer, so it is no false copy
    # (D-953). A copy that its author wrote without a body gives no answer either.
    if model is None or (record.type == ANSWER_COPY and not record.body):
        return True
    try:
        records.read_body(model, record)
    except ValueError:  # Pydantic's ValidationError is a ValueError.
        return False
    return True
