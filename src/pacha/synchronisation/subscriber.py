"""The subscriber of Synchronisation and membership, which reacts to records (D-1056).

The records come from the other modules and from the other computers alike. The bus of the
shared kernel hands each record of a type in ``HANDLERS`` to its handler, first when the record
joins the outbox and again when it arrives (pacha.shared_kernel.bus).
"""

from collections.abc import Callable, Mapping
from types import MappingProxyType
from typing import Final

from pacha.shared_kernel.bus import EVERY_ROW, DerivedRows, HandlerFactory, Subscriber
from pacha.shared_kernel.files import Module, OwnFile
from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.records import Record, Verdict, encode_record, fingerprint_of
from pacha.shared_kernel.values import ArrivalKey
from pacha.synchronisation import records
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

        A record that failed the arrival check gives no row (D-370). A body that does not read
        gives none either: the check refuses such a record, and a handler that raised on it
        would hold every later record of the subscriber back for good.

        Args:
            record: The record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        del arrival  # The rows follow the record, never its position in the arrival order.
        if record.verdict is Verdict.NOT_COUNTED:
            return
        try:
            body = records.read_body(self._body, record)
        except ValueError:
            return
        self._write(MembershipRows(self._own.connection), record, body)


def _handler[B: FrozenModel](
    body: type[B], write: Callable[[MembershipRows, Record, B], None]
) -> HandlerFactory[OwnFile]:
    """Make the factory of a handler, which the bus calls with the module's file."""
    return lambda own: _RecordHandler(own, body, write)


def _write_founding(rows: MembershipRows, record: Record, body: records.FoundingBody) -> None:
    """Write the founding record's rows with a fingerprint made from the record, not its line.

    D-1092 defines the fingerprint as the SHA-256 of the line as written in the record file, and
    forbids writing the record again to get it. The bus hands a handler the record and never its
    line, so this handler departs from D-1092 and hashes ``encode_record(record)``. On the
    founding computer, ``encode_record(record)`` equals the line that the outbox wrote with the
    same function, so the two fingerprints are equal.

    The two fingerprints differ when the record was read from a line that another writer made. A
    line that JSON-escapes «é», or one of an older record-file format (D-1093), decodes to a
    record that ``encode_record`` writes with other bytes. A coordinator's computer that rebuilds
    its file from the record files (S2 of D-1061) would then give a join code whose fingerprint
    matches no founding record, and no member could join (UC-46 main.4). Task S2 should hand each
    handler the fingerprint of the line it read, and this function should take it from there.
    """
    rows.put_founding(record.identifier, body, fingerprint_of(encode_record(record)))


# The map from record type to the maker of its handler. A new reaction is one handler class,
# one line here and its rows in REBUILT (C13 of D-1066). A version that changes what a handler
# derives writes a new handler class and names it on its line here, because the module's file
# keeps the class of each type's handler and an edit inside the earlier class would go unseen.
# At the next start, the subscriber finds the changed declaration, clears the rows of REBUILT and
# replays every record (pacha.shared_kernel.bus).
# Every line made with _handler names the class _RecordHandler, so a version that changes what
# one type derives gives that type a handler class of its own; an edit of its write function
# alone would go unseen.
HANDLERS: Final[Mapping[str, HandlerFactory[OwnFile]]] = MappingProxyType(
    {
        records.ORGANISATION: _handler(
            records.OrganisationBody, lambda rows, _record, body: rows.put_organisation(body)
        ),
        records.PERSON: _handler(
            records.PersonBody, lambda rows, _record, body: rows.put_person(body)
        ),
        records.ROLE_GRANT: _handler(
            records.RoleGrantBody,
            lambda rows, record, body: rows.put_role_grant(
                record.identifier, body, record.superseded_record
            ),
        ),
        records.FOUNDING_RECORD: _handler(records.FoundingBody, _write_founding),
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
        records.BLANKING_ACT: _handler(
            records.BlankingActBody,
            lambda rows, record, body: rows.put_blanking_act(record.identifier, body),
        ),
    }
)

# The rows that the handlers derive from records, by table. A table that only the handlers
# write maps to EVERY_ROW; a table that also holds rows that no record gives maps to
# DerivedRows.where, with the column and the values that mark the derived rows. When a record
# lands before the checkpoint, the subscriber clears these rows and replays every arrived
# record, and every other row stays (pacha.shared_kernel.bus).
# The person table stays out: her full name and contact come from her person files, never from a
# record (D-770), so a clear would erase them. Its handler only upserts the columns that records
# give. A replay hands a deleted person's Person records before her removal, which arrived after
# them, so her row comes back and goes again.
_DERIVED_TABLES: Final = (
    "organisation",
    "role_grant",
    "founding_record",
    "computer_key",
    "spare_key",
    "join_code",
    "storage_client",
    "client_record",
    "person_removal",
    "blanking_act",
)
REBUILT: Final[Mapping[str, DerivedRows]] = MappingProxyType(
    dict.fromkeys(_DERIVED_TABLES, EVERY_ROW)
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
