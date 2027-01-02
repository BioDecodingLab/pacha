"""The subscriber of Synchronisation and membership, which reacts to records (D-1056).

The records come from the other modules and from the other computers alike. The bus of the
shared kernel hands each record of a type in ``HANDLERS`` to its handler, first when the record
joins the outbox and again when it arrives (pacha.shared_kernel.bus). The handler of the
founding record also takes the fingerprint of the record's line, which the join code carries.
"""

from collections.abc import Callable, Mapping
from types import MappingProxyType
from typing import Final

from pacha.shared_kernel.bus import (
    EVERY_ROW,
    AnyHandlerFactory,
    DerivedRows,
    HandlerFactory,
    Subscriber,
)
from pacha.shared_kernel.files import Module, OwnFile
from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey, Fingerprint
from pacha.synchronisation import (
    answer_moves,
    card_changes,
    commitments,
    given_answers,
    licences,
    records,
    transfer_restarts,
    weights,
)
from pacha.synchronisation.display_names import PersonHandler
from pacha.synchronisation.person_columns import ALWAYS_GIVEN, PERSON_DEFAULTS
from pacha.synchronisation.store import MembershipRows


class _RecordHandler[B: FrozenModel]:
    """Reacts to one record type that founding writes, with the function of the rows it fills.

    One handler class serves every type, each with its body model and the function that
    writes its rows. A new type is a new line in ``HANDLERS`` (C13 of D-1066).
    """

    def __init__(
        self,
        own: OwnFile,
        body: type[B],
        write: Callable[[MembershipRows, Record, B], None],
    ) -> None:
        """Make the handler of one type over the module's file.

        Args:
            own: The module's own file, open for writing.
            body: The model of the type's body.
            write: Writes the rows of one record of the type; it receives the whole record, since
                a type such as RoleGrant reads the record that it supersedes.
        """
        self._own = own
        self._body = body
        self._write = write

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Write the rows of a record that counts, and leave the same rows on every repeat.

        A record that failed the arrival check, or whose body does not read, gives no row.

        Args:
            record: The record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        del arrival  # The rows follow the record, never its position in the arrival order.
        body = _counted_body(self._body, record)
        if body is not None:
            self._write(MembershipRows(self._own.connection), record, body)


def _counted_body[B: FrozenModel](model: type[B], record: Record) -> B | None:
    # A record that failed the arrival check gives no row (D-370). A body that does not read
    # gives none either: the check refuses such a record, and a handler that raised on it would
    # hold every later record of the subscriber back for good.
    if record.verdict is Verdict.NOT_COUNTED:
        return None
    try:
        return records.read_body(model, record)
    except ValueError:
        return None


def _handler[B: FrozenModel](
    body: type[B], write: Callable[[MembershipRows, Record, B], None]
) -> HandlerFactory[OwnFile]:
    """Make the factory of a handler, which the bus calls with the module's file."""
    return lambda own: _RecordHandler(own, body, write)


class FoundingHandler:
    """Writes the founding record's rows with the fingerprint of the record's line (D-1092).

    The join code carries that fingerprint, and a member's computer checks the founding record
    against it (D-772, UC-46 main.4). The bus hands the fingerprint of the line that the outbox
    stored, then of the line in the file that carried the record. The handler encodes no record,
    since a line that another writer made, such as one that escapes «é» or one of an older
    record-file format (D-1093), would come out with other bytes. Every computer, and every
    replay of the module's rows, therefore keeps the fingerprint that the founding record's file
    carries.
    """

    def __init__(self, own: OwnFile) -> None:
        """Make the handler over the module's file.

        Args:
            own: The module's own file, open for writing.
        """
        self._own = own

    def handle_line(
        self, record: Record, arrival: ArrivalKey | None, fingerprint: Fingerprint
    ) -> None:
        """Write the rows of a founding record that counts, with the fingerprint of its line.

        A record that failed the arrival check, or whose body does not read, gives no row. A
        repeat writes the same rows, since every row takes an identifier derived from the
        record's (C52 of D-1079).

        Args:
            record: The founding record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
            fingerprint: The SHA-256 of the record's line as written.
        """
        del arrival  # The rows follow the record, never its position in the arrival order.
        body = _counted_body(records.FoundingBody, record)
        if body is not None:
            MembershipRows(self._own.connection).put_founding(record.identifier, body, fingerprint)


class KeyRevocationHandler:
    """Keeps each revocation of a computer's key, and marks the key revoked once it arrived.

    A revocation counts from its arrival at the cloud store (D-603), so the key stays unrevoked
    here while its revocation waits. This computer signs with a key that its secure store holds:
    the founder's first key whatever its mark, or else the newest unrevoked key
    (pacha.synchronisation.exchange_sources.this_computer). A coordinator who revokes the key of
    the computer she uses therefore still signs the file that carries the revocation.
    """

    def __init__(self, own: OwnFile) -> None:
        """Make the handler over the module's file.

        Args:
            own: The module's own file, open for writing.
        """
        self._own = own

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep a revocation that counts, and mark its key once the revocation arrived.

        A record that failed the arrival check, or whose body does not read, gives no row. A
        record handed while it waits and again when it arrives leaves the rows of one arrival.

        Args:
            record: The ComputerKeyRevocation record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        body = _counted_body(records.ComputerKeyRevocationBody, record)
        if body is None:
            return
        rows = MembershipRows(self._own.connection)
        rows.put_computer_key_revocation(record.identifier)
        if arrival is not None:
            rows.mark_key_revoked(body.computer_key)


class BlankingActHandler:
    """Keeps each blanking act, and blanks the person's display name once the act arrived.

    An act counts from its arrival (D-370). The table of the record series is no derived table,
    so no replay gives back a text that a waiting act took, and the text stays until the act
    arrives and counts. Her row shows no display name from the moment of the act, since her
    removal or her anonymised Person record travels beside it (UC-36).
    """

    def __init__(self, own: OwnFile) -> None:
        """Make the handler over the module's file.

        Args:
            own: The module's own file, open for writing.
        """
        self._own = own

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep an act that counts, and blank the kept records once the act arrived.

        A record that failed the arrival check, or whose body does not read, gives no row.

        Args:
            record: The BlankingAct record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        body = _counted_body(records.BlankingActBody, record)
        if body is None:
            return
        rows = MembershipRows(self._own.connection)
        rows.put_blanking_act(record.identifier, body)
        if arrival is not None:
            rows.blank_display_name(body.person)


# The map from record type to the maker of its handler. A new reaction is one handler class,
# one line here and its rows in REBUILT (C13 of D-1066). A version that changes what a handler
# derives writes a new handler class and names it on its line here, because the module's file
# keeps the class of each type's handler and an edit inside the earlier class would go unseen.
# At the next start, the subscriber finds the changed declaration, clears the rows of REBUILT and
# replays every record (pacha.shared_kernel.bus).
# Every line made with _handler names the class _RecordHandler, so a version that changes what
# one type derives gives that type a handler class of its own; an edit of its write function
# alone would go unseen.
HANDLERS: Final[Mapping[str, AnyHandlerFactory[OwnFile]]] = MappingProxyType(
    {
        records.ORGANISATION: _handler(
            records.OrganisationBody, lambda rows, _record, body: rows.put_organisation(body)
        ),
        records.PERSON: PersonHandler,
        records.ROLE_GRANT: _handler(
            records.RoleGrantBody,
            lambda rows, record, body: rows.put_role_grant(
                record.identifier, body, record.superseded_record
            ),
        ),
        records.FOUNDING_RECORD: FoundingHandler,
        records.CLIENT_RECORD: _handler(
            records.ClientRecordBody,
            lambda rows, record, body: rows.put_client_record(record.identifier, body),
        ),
        records.COMPUTER_KEY_REGISTRATION: _handler(
            records.ComputerKeyRegistrationBody,
            lambda rows, record, body: rows.put_computer_key_registration(record.identifier, body),
        ),
        records.PERSON_REMOVAL: _handler(
            records.PersonRemovalBody, lambda rows, _record, body: rows.put_person_removal(body)
        ),
        # The answers to the new computer keys keep their rows through a replay, so their
        # handler also drops the row of an answer that does not count.
        **given_answers.HANDLERS,
        records.COMPUTER_KEY_REVOCATION: KeyRevocationHandler,
        records.BLANKING_ACT: BlankingActHandler,
        # The records of Models and datasets that tell which weights each computer holds (S6 of
        # D-1061); pacha.synchronisation.weights judges each deletion on arrival (D-370).
        **weights.HANDLERS,
        # Media's record of each card file notes its card, so the upload reads only the cards
        # whose media changed since it last read them (pacha.synchronisation.card_changes).
        **card_changes.HANDLERS,
        # Media's record of a restarted photo transfer starts the card's cancelled upload again
        # (pacha.synchronisation.transfer_restarts).
        **transfer_restarts.HANDLERS,
        # Publication's licence record sets the organisation's default licences, since only
        # this module writes the organisation (pacha.synchronisation.licences, D-1057).
        **licences.HANDLERS,
        # The commitment that each member accepts at sign-up keeps one row per record, and the
        # latest that arrived gives its text (pacha.synchronisation.commitments, D-959).
        **commitments.HANDLERS,
        # Annotation's record of a field's version may change who reads the field. The computer
        # that signed it copies the field's earlier answers, and makes the third folder when the
        # version admits experts and specialists (pacha.synchronisation.answer_moves).
        **answer_moves.HANDLERS,
    }
)

# The rows that the handlers derive from records, by table. A table that only the handlers
# write maps to EVERY_ROW; a table that also holds rows that no record gives maps to
# DerivedRows.where, with the column and the values that mark the derived rows. When a record
# lands before the checkpoint, or arrives not counted after this computer applied it while it
# waited, the subscriber clears these rows and replays every arrived record, and every other row
# stays (pacha.shared_kernel.bus).
# The person table keeps its rows and resets the columns that records give: her full name and
# contact come from her person files, never from a record (D-770), so a deletion would erase them.
# Once every record was handed, the subscriber deletes the row of a person whom none of them gives.
# A replay hands a deleted person's Person records before her removal, which arrived after them,
# so her row comes back and goes again.
# The table changed_card stays out too: the upload clears a card once it read the card, which no
# replay could rebuild. A replay notes every card again, which costs one read of each card.
# The table upload_task stays out as well: the upload writes its rows, and each row keeps the
# arrival key of its last restart, so a replay restarts no upload twice.
# The table third_folder_act stays out too: its rows name the computer that makes the third
# folder and whether this computer made it, so a replay makes no folder twice.
# The table field_to_move stays out: the exchange clears a field once it copied the field's
# answers, and a replay notes the field again. The table copied_answer stays out as well, since
# its rows are the copies that this computer wrote, so a replay writes no copy twice.
# The tables countersignature and registration_rejection stay out too: between the upload of an
# answer's file and the exchange that reads it back, no replay could give the answer's row again.
# The table access_to_withdraw stays out too: it keeps a contact that no record carries, and the
# access check erases it once no access of that person is left.
_DERIVED_TABLES: Final = (
    "organisation",
    "role_grant",
    "founding_record",
    "computer_key",
    "computer_key_revocation",
    "spare_key",
    "join_code",
    "storage_client",
    "client_record",
    "person_removal",
    "blanking_act",
    "model_weights",
    "confidentiality_commitment",
    "display_name_record",
    "field_readers",
)
REBUILT: Final[Mapping[str, DerivedRows]] = MappingProxyType(
    {
        **dict.fromkeys(_DERIVED_TABLES, EVERY_ROW),
        "person": DerivedRows.resetting(PERSON_DEFAULTS, always_given=ALWAYS_GIVEN),
    }
)


class SynchronisationSubscriber:
    """Reacts to the records that Synchronisation and membership subscribes to (D-1056).

    The subscriber keeps its checkpoint, the arrival position of the last record it handled, in
    the module's own file. It catches up from the record files at every start and handles a
    record twice without effect (C52 of D-1079, D-1091). It keeps one adapter per old version of
    each record type that the module owns (D-1093).

    Attributes:
        subscriber: The shared kernel's subscriber, which the bus calls.
    """

    def __init__(self, own: OwnFile) -> None:
        """Read the checkpoint and make the handlers of ``HANDLERS`` over the module's file.

        Args:
            own: The module's own file, open for writing.
        """
        self.subscriber: Final = Subscriber.over(Module.SYNCHRONISATION, own, HANDLERS, REBUILT)

    @property
    def checkpoint(self) -> ArrivalKey | None:
        """The arrival key of the last record handled, or None before the first record."""
        return self.subscriber.checkpoint
