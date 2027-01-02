"""The check of each new computer key, which a coordinator's computer makes at every exchange.

A new key counts only once a coordinator's computer countersigns its registration, and until then
every other computer keeps its files unapplied (UC-10 V6, D-954). The check gives each key one of
the following verdicts (D-1114):

- On Google Drive and OneDrive, the storage names the account that wrote each file. The check
  countersigns the key when that account is the person's contact, and refuses it when another
  account wrote every file that registers the key (UC-44 main.4 and E15).
- A network drive has no accounts. The check countersigns a person's first key once a coordinator
  confirmed her sign-up in «Personas» (UC-44 E2.4, D-1003). A later key waits, because nothing on
  a network drive proves yet that its author knows her PACHA password.
- A key waits for the next exchange when the storage does not answer, or names no account. After
  the first silence the check asks nothing more, because rclone may try each request for minutes
  while the window waits (UC-10 V1.2, D-379).

A countersigned key is never checked again. A computer that uploads a missing file again changes
the writer that the storage names, and the key stays trusted all the same (UC-10 V6 and E14). When
the store loses the file of an answer before this computer reads it back, the key gets the same
answer once more, without a new check.
"""

import logging
from collections.abc import Callable, Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass, field, replace
from enum import StrEnum
from functools import partial
from types import MappingProxyType
from typing import Final, Self

from pacha.shared_kernel.bus import WaitingRecords
from pacha.shared_kernel.enumerations import Role, StorageKind
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId, StorageAccountId
from pacha.shared_kernel.services import TrustedClock
from pacha.synchronisation.client_rows import ClientRows
from pacha.synchronisation.exchange_store import ExchangeOutcome
from pacha.synchronisation.given_answers import GivenAnswer, KeyAnswerRows
from pacha.synchronisation.key_answers import KeyAnswers
from pacha.synchronisation.key_trust import (
    KeyTrust,
    WaitingKey,
    granted_people,
    waiting_keys,
    waiting_sign_ups,
)
from pacha.synchronisation.member_contacts import MemberContacts
from pacha.synchronisation.ports import CloudStoreError, StampChecker
from pacha.synchronisation.store import MembershipRows
from pacha.synchronisation.store_silence import is_silence

_LOG: Final = logging.getLogger(__name__)

WRONG_WRITER: Final = (
    "the account that wrote the registration is not the contact in the person's file"
)
"""Why the check refuses a key. The record reaches every member, so it names no account (D-770)."""


class KeyVerdict(StrEnum):
    """What the check does with one new key."""

    COUNTERSIGN = "Countersign"
    """The key counts on every computer from now on."""
    REFUSE = "Refuse"
    """No computer ever trusts the key, and the person makes a new one (UC-10 E15)."""
    WAIT = "Wait"
    """Nothing proves whose key it is yet, so the next exchange checks it again."""


def writer_verdict(
    contact: StorageAccountId, writers: Sequence[StorageAccountId | None]
) -> KeyVerdict:
    """Judge a key by the accounts that wrote the files that register it.

    For example, one copy by «nuria@example.org» is enough when that is her contact, although
    somebody else put a second copy beside it. A copy whose writer the storage does not name may
    be hers, so it keeps the key waiting.

    Args:
        contact: The person's contact. Storages compare an address without its case.
        writers: The account that wrote each copy, or None where the storage names none.

    Returns:
        The verdict; WAIT when no copy is listed.
    """
    if any(writer is not None and writer.casefold() == contact.casefold() for writer in writers):
        return KeyVerdict.COUNTERSIGN
    return KeyVerdict.REFUSE if writers and None not in writers else KeyVerdict.WAIT


@dataclass(frozen=True, slots=True)
class CheckedKeys:
    """What one check of the new keys did.

    Attributes:
        answered: Whether the check wrote an answer, which the exchange then sends at once.
        refused: The person whom each refused registration named, by the key, for the refusals
            of this computer that have not arrived yet.
        newcomers: The contact of each person who has no row here yet and whose key a
            coordinator's computer countersigned. Her record waits until the countersignature
            arrives.
        knows_every_newcomer: Whether the check found the contact of each of those people. If not,
            an account that no contact here names may be a newcomer's.
        silent: Whether the storage stopped answering. The exchange then asks it about no writer
            until the next one.
    """

    answered: bool = False
    refused: Mapping[ComputerKeyId, PersonId] = field(default_factory=lambda: MappingProxyType({}))
    newcomers: Mapping[PersonId, StorageAccountId] = field(
        default_factory=lambda: MappingProxyType({})
    )
    knows_every_newcomer: bool = True
    silent: bool = False


@dataclass(frozen=True, slots=True)
class _Judgement:
    """What the check concludes about one new key.

    Attributes:
        verdict: What the check does with the key.
        contact: The account that proved a countersigned key; None for any other verdict, and on
            a network drive, which has no accounts.
    """

    verdict: KeyVerdict
    contact: StorageAccountId | None = None


_UNPROVED: Final = _Judgement(KeyVerdict.WAIT)


@dataclass(slots=True)
class _Questions:
    """What one check asks the storage, until the storage falls silent.

    Attributes:
        silent: Whether the storage stopped answering.
    """

    silent: bool = False

    def ask[T](self, subject: str, question: Callable[[], T]) -> T | None:
        """Ask one question; None when the storage gives no answer, or fell silent before.

        A storage that answers without telling about one file keeps no other key waiting.

        Args:
            subject: What the question is about, for the log.
            question: Asks the storage.
        """
        if self.silent:
            return None
        try:
            return question()
        except CloudStoreError as error:
            # The error may quote an address, so the log names its type alone (QA-0).
            _LOG.warning("the check leaves %s: %s", subject, type(error).__name__)
            self.silent = is_silence(error)
            return None


@dataclass(frozen=True, slots=True)
class _OwnAnswers:
    """The keys that this computer answered in records that have not arrived yet.

    Attributes:
        countersigned: The person of each countersigned key.
        refused: The person of each refused key.
    """

    countersigned: Mapping[ComputerKeyId, PersonId]
    refused: Mapping[ComputerKeyId, PersonId]

    @classmethod
    def of(cls, answers: Sequence[GivenAnswer]) -> Self:
        """Sort the answers by their verdict."""
        return cls(
            countersigned={each.key: each.person for each in answers if each.refusal is None},
            refused={each.key: each.person for each in answers if each.refusal is not None},
        )


@dataclass(frozen=True, slots=True)
class KeyCheck:
    """Countersigns or refuses the new keys that wait on a coordinator's computer (UC-10 V6).

    Attributes:
        own: The module's own file, which holds the waiting files, the people and the answers. A
            second check finds each answer there and writes none again.
        waiting: This computer's records that have not arrived. An answer that went up and is not
            among them after a completed exchange is one that the store lost.
        this_key: This computer's key, which signs each answer.
        contacts: Finds the storage account of the person whom a registration names.
        answers: Writes each answer.
        clock: The trusted clock, which dates the roles in force (D-371).
        stamps: The check of a notary's stamp, which finds a person's first key on a network
            drive.
    """

    own: OwnFile
    waiting: WaitingRecords
    this_key: ComputerKeyId
    contacts: MemberContacts
    answers: KeyAnswers
    clock: TrustedClock
    stamps: StampChecker

    def run(self, member: PersonId, outcome: ExchangeOutcome, *, silent: bool) -> CheckedKeys:
        """Answer each new key that a proof allows to answer, and give the answers that still wait.

        The check judges a key only after an exchange that received every file of the store, since
        an exchange that stopped may lack the answer of another coordinator's computer. A refusal
        wins over a countersignature, so a late check could refuse a key that already counts.

        After any other exchange, the check still gives the refusals and the newcomers of its
        earlier answers. The notices would otherwise take a refused key for a new computer, and a
        newcomer for a stranger (UC-44 E2.4, E15).

        Args:
            member: The person of this computer. The answers of anybody but a coordinator in
                force, and those of a key that does not count itself, would count nowhere.
            outcome: How the exchange went so far.
            silent: Whether the store stopped answering in this exchange. rclone may try such a
                store for minutes while the window waits, so the check then asks it nothing (UC-10
                V1.2, D-379).

        Returns:
            What the check did; nothing on any other computer.
        """
        rows = MembershipRows(self.own.connection)
        trust = KeyTrust.read(self.own)
        if (
            Role.COORDINATOR not in rows.roles_in_force(member, self.clock.now())
            or trust.trusted.get(self.this_key) != member
            or self.this_key not in rows.keys_of(member)
        ):
            return CheckedKeys()
        waiting = waiting_keys(self.own)
        repeated = outcome is ExchangeOutcome.COMPLETED and self._repeat_lost_answers(waiting)
        given = _OwnAnswers.of(self._not_arrived())
        questions = _Questions(silent=silent)
        # A silence about one new key ends the questions, so the contacts of the earlier newcomers
        # come first. The access check would otherwise take each of them for a stranger.
        people = _earlier_newcomers(waiting, trust, given, rows)
        newcomers = self._contacts_of(people, questions)
        earlier = CheckedKeys(
            answered=repeated,
            refused=given.refused,
            newcomers=newcomers,
            knows_every_newcomer=newcomers.keys() == people,
            silent=questions.silent,
        )
        if outcome is not ExchangeOutcome.COMPLETED:
            return earlier
        answered = trust.trusted.keys() | trust.refused.keys()
        answered |= given.countersigned.keys() | given.refused.keys()
        unanswered = {key: found for key, found in waiting.items() if key not in answered}
        return self._answer(unanswered, rows, questions, earlier)

    def _not_arrived(self) -> Sequence[GivenAnswer]:
        """List the answers of this computer that have not arrived yet."""
        return KeyAnswerRows(self.own.connection).not_arrived()

    def _repeat_lost_answers(self, keys: Mapping[ComputerKeyId, WaitingKey]) -> bool:
        """Give again each answer whose file the store lost, and say whether there was one.

        A completed exchange received every file that the store lists. An answer that neither
        arrived nor waits therefore lay in a file that somebody deleted or edited since its upload.
        This computer kept no copy of that file. When no other computer read it either, no repair
        brings it back, and the person would wait forever (UC-10 E13, E14).

        The key gets the same answer and no new check, as if the store had lost nothing. A new
        check could countersign a key that the coordinator refused herself. An answer needs the
        registration, so a key whose registration no longer waits here gets no answer. That key
        counts by another coordinator's answer.

        A store may also list the file late, or a computer that read it may upload it again. The
        key then has the same answer twice, which changes nothing (UC-10 V6).

        Args:
            keys: The new keys that wait on this computer.
        """
        given = self._not_arrived()
        # Reading the waiting records opens each file that waits for its stamps, which an exchange
        # without such an answer saves.
        if not given:
            return False
        held = {item.record.identifier for item in self.waiting.waiting()}
        lost = [answer for answer in given if answer.record not in held]
        repeated = [answer for answer in lost if answer.key in keys]
        for answer in repeated:
            if answer.refusal is None:
                self.answers.countersign(self.this_key, answer.key)
            else:
                self.answers.reject(self.this_key, answer.key, answer.refusal)
        # The rows leave last, so a power cut in between gives an answer twice and never loses one.
        with self.own.transaction() as connection:
            for answer in lost:
                KeyAnswerRows(connection).drop(answer.record)
        return bool(repeated)

    def _answer(
        self,
        keys: Mapping[ComputerKeyId, WaitingKey],
        rows: MembershipRows,
        questions: _Questions,
        earlier: CheckedKeys,
    ) -> CheckedKeys:
        """Judge each key that has no answer, write the answers and add them to the earlier ones."""
        refused, newcomers = dict(earlier.refused), dict(earlier.newcomers)
        judgements = self._judgements(rows, keys, questions)
        for key, judgement in judgements.items():
            person = keys[key].registration.body.person
            if judgement.verdict is KeyVerdict.COUNTERSIGN:
                self.answers.countersign(self.this_key, key)
                if judgement.contact is not None and rows.person(person) is None:
                    newcomers[person] = judgement.contact
            elif judgement.verdict is KeyVerdict.REFUSE:
                self.answers.reject(self.this_key, key, WRONG_WRITER)
                refused[key] = person
        return replace(
            earlier,
            answered=earlier.answered
            or any(each.verdict is not KeyVerdict.WAIT for each in judgements.values()),
            refused=refused,
            newcomers=newcomers,
            silent=questions.silent,
        )

    def _judgements(
        self,
        rows: MembershipRows,
        keys: Mapping[ComputerKeyId, WaitingKey],
        questions: _Questions,
    ) -> Mapping[ComputerKeyId, _Judgement]:
        """Judge each key by what the organisation's storage can prove."""
        storage = ClientRows(self.own.connection).folder_storage()
        if not keys or storage is None:
            return {}
        if storage is StorageKind.NETWORK_DRIVE:
            confirmed = self._confirmed_first_keys(rows)
            return {
                key: _Judgement(KeyVerdict.COUNTERSIGN) if key in confirmed else _UNPROVED
                for key in keys
            }
        return {
            key: questions.ask(f"the new key {key} unchecked", partial(self._judged, waiting))
            or _UNPROVED
            for key, waiting in keys.items()
        }

    def _judged(self, waiting: WaitingKey) -> _Judgement:
        """Judge a key by its writers, and record the contact that its countersignature proves."""
        person = waiting.registration.body.person
        contact = self.contacts.contact_of(person)
        if contact is None:
            return _UNPROVED
        account_that_wrote = self.contacts.storage.account_that_wrote
        writers = [account_that_wrote(copy) for copy in waiting.copies]
        verdict = writer_verdict(contact.account, writers)
        if verdict is not KeyVerdict.COUNTERSIGN:
            return _Judgement(verdict)
        # The contact comes before the answer. A store that refuses the file keeps the key waiting,
        # and the next exchange writes both (UC-44 E2.3).
        self.contacts.record(person, contact)
        return _Judgement(verdict, contact.account)

    def _confirmed_first_keys(self, rows: MembershipRows) -> frozenset[ComputerKeyId]:
        """List the first key of each person whom a coordinator confirmed on a network drive.

        The confirmation is a role that a coordinator gave to the sign-up and that counts. A role
        given with ``create_person`` confirms nothing, since somebody else may sign up in that
        person's name. ``waiting_sign_ups`` gives no sign-up of a person whom a coordinator
        recorded, so no such role reaches this check (UC-44 E2.4, D-1003).
        """
        granted, now = granted_people(self.own), self.clock.now()
        return frozenset(
            sign_up.key
            for sign_up in waiting_sign_ups(self.own, self.stamps)
            if sign_up.person in granted and rows.roles_in_force(sign_up.person, now)
        )

    def _contacts_of(
        self, people: AbstractSet[PersonId], questions: _Questions
    ) -> Mapping[PersonId, StorageAccountId]:
        """Give and record the contact of each person whose key has its countersignature."""
        found: dict[PersonId, StorageAccountId] = {}
        for person in sorted(people):
            contact = questions.ask(
                f"the contact of {person} unread", partial(self.contacts.contact_of, person)
            )
            if contact is None:
                continue
            found[person] = contact.account
            # A coordinator may countersign a key herself before this check runs, and nobody has
            # then recorded the newcomer's contact yet (UC-10 V6.1, UC-44 E2.3). A full store
            # refuses the file, and the contact still tells the access check who she is.
            questions.ask(
                f"the contact of {person} unwritten",
                partial(self.contacts.record, person, contact),
            )
        return found


def _earlier_newcomers(
    waiting: Mapping[ComputerKeyId, WaitingKey],
    trust: KeyTrust,
    given: _OwnAnswers,
    rows: MembershipRows,
) -> AbstractSet[PersonId]:
    """Give the people without a row here whose waiting key has its countersignature already.

    The countersignature of this computer may wait for its stamps. One that arrived counts too,
    because an exchange may have stopped before it applied the file of the key.
    """
    vouched = {**trust.trusted, **given.countersigned}
    return {
        person
        for key, person in vouched.items()
        if key in waiting and key not in trust.refused and rows.person(person) is None
    }
