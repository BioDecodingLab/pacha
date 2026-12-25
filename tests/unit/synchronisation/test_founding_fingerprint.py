"""The founding record keeps the fingerprint of its line as written, whoever wrote the line.

The join code carries the founding record's fingerprint, the SHA-256 of the record's line in its
record file (D-772, D-1092). A line that another writer made, such as one with another order of
keys or one that escapes «é», decodes to the same record, while ``encode_record`` writes that
record with other bytes. Each test passes such a line through the arrival path or the waiting
path of a real SQLite file, then reads the fingerprint that the module's row keeps.
"""

import datetime as dt
import hashlib
import json
import uuid
from collections.abc import Callable
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.shared_kernel.bus import RecordBus, WaitingRecords
from pacha.shared_kernel.enumerations import ClientAudience
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import (
    ClientId,
    ComputerId,
    ComputerKeyId,
    OrganisationId,
    PersonId,
)
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.record_files import (
    FORMAT_VERSION,
    Ed25519Signer,
    FirstLine,
    write_record_file,
)
from pacha.shared_kernel.records import Record, decode_record, encode_record, make_record
from pacha.shared_kernel.services import OUTBOX_FILE, OneFolder, RecordOutbox
from pacha.shared_kernel.values import Fingerprint
from pacha.synchronisation import records
from pacha.synchronisation.exchange_store import (
    ArrivalHistory,
    ExchangeStore,
    OwnWaitingRecords,
    ReadRecord,
    ReceivedFile,
)
from pacha.synchronisation.store import MembershipRows
from pacha.synchronisation.subscriber import SynchronisationSubscriber
from pacha.synchronisation.tables import open_own_file
from tests.support.bus import History, Waiting
from tests.support.clock import START, FakeClock
from tests.support.exchange_world import EveryActCounts, waiting_file
from tests.support.founding import SHARED
from tests.support.records import signer_for_test

ORGANISATION: Final = OrganisationId(uuid.UUID(int=10))
FOUNDER: Final = PersonId(uuid.UUID(int=11))
KEY: Final = ComputerKeyId("ab" * 32)
# A JSON writer may keep «é» as is or escape it as \u00e9 (RFC 8259, section 7).
CLIENT: Final = ClientId("équipe-invented.apps.example.org")

type LineWriter = Callable[[Record], bytes]
"""Writes a record's line as another writer would, so the bytes differ from encode_record's."""


def _founding_body(
    organisation: OrganisationId = ORGANISATION,
    client: records.ClientFacts | None = None,
    key: ComputerKeyId = KEY,
) -> records.FoundingBody:
    facts = records.ClientFacts(client_id=CLIENT, secret_expiry=None, audience=None)
    return records.FoundingBody(
        organisation=organisation,
        coordinator=FOUNDER,
        computer=ComputerId(uuid.UUID(int=12)),
        computer_key=key,
        computer_public_key="01" * 32,
        spare_key=ComputerKeyId("cd" * 32),
        spare_public_key="02" * 32,
        join_code=True,
        client=facts if client is None else client,
    )


def _record(
    kind: str, body: dict[str, object], clock: FakeClock, key: ComputerKeyId = KEY
) -> Record:
    return make_record(
        clock,
        record_type=kind,
        version=records.VERSION,
        author=FOUNDER,
        key=key,
        body=json.loads(json.dumps(body)),
    )


def _founding(
    clock: FakeClock, body: records.FoundingBody | None = None, key: ComputerKeyId = KEY
) -> Record:
    chosen = _founding_body(key=key) if body is None else body
    return _record(records.FOUNDING_RECORD, chosen.model_dump(mode="json"), clock, key)


def _keys_reversed(record: Record) -> bytes:
    fields = json.loads(encode_record(record))
    fields["body"] = dict(reversed(fields["body"].items()))
    reordered = dict(reversed(fields.items()))
    return json.dumps(reordered, ensure_ascii=False, separators=(",", ":")).encode()


def _non_ascii_escaped(record: Record) -> bytes:
    fields = json.loads(encode_record(record))
    return json.dumps(fields, ensure_ascii=True, separators=(",", ":")).encode()


def _arrive(own: OwnFile, name: str, line: bytes, minutes: int) -> None:
    """Accept a file that carries one line, as the exchange does once its stamps check out."""
    # The store takes the file's own fingerprint from the check; an invented one stands in.
    file = waiting_file(name, hashlib.sha256(name.encode()).hexdigest())
    arrived_at = START + dt.timedelta(minutes=minutes)
    store = ExchangeStore(own)
    store.settle(replace(file, key=decode_record(line).key), [ReadRecord.read(line)], arrived_at)
    store.judge_acts(EveryActCounts(), {})


def _bus(own: OwnFile, waiting: WaitingRecords | None = None) -> RecordBus:
    bus = RecordBus(ArrivalHistory(own), Waiting(History()) if waiting is None else waiting)
    bus.subscribe(SynchronisationSubscriber(own).subscriber)
    return bus


def _kept(own: OwnFile) -> Fingerprint | None:
    with own.transaction() as connection:
        return MembershipRows(connection).founding_fingerprint()


def _sha256(line: bytes) -> Fingerprint:
    return Fingerprint(hashlib.sha256(line).hexdigest())


def _store_as_earlier_version(outbox: Path, record: Record, line: bytes) -> None:
    """Store a record's line in the outbox's file as a line that this version did not write."""
    with closing(open_file(outbox)) as connection:
        connection.execute(
            "INSERT INTO outbox_records (identifier, folder, line, fingerprint)"
            " VALUES (?, ?, ?, ?)",
            (str(record.identifier), SHARED.folder, line, _sha256(line)),
        )
        connection.commit()


@pytest.mark.parametrize(
    "write", [_keys_reversed, _non_ascii_escaped], ids=["keys-in-another-order", "e-escaped"]
)
def test_an_arrived_founding_keeps_the_fingerprint_of_the_line_another_writer_made(
    tmp_path: Path, write: LineWriter
) -> None:
    record = _founding(FakeClock())
    line = write(record)

    with open_own_file(tmp_path) as own:
        _arrive(own, "founding", line, minutes=10)
        _bus(own).catch_up()
        kept = _kept(own)

    assert line != encode_record(record)
    assert kept == _sha256(line)


def test_a_replay_after_a_late_record_keeps_the_fingerprint_of_the_founding_line(
    tmp_path: Path,
) -> None:
    clock = FakeClock()
    line = _non_ascii_escaped(_founding(clock))
    named = records.OrganisationBody(organisation=ORGANISATION, name="Invented Camera Group")
    late = _record(records.ORGANISATION, named.model_dump(mode="json"), clock)

    with open_own_file(tmp_path) as own:
        bus = _bus(own)
        _arrive(own, "founding", line, minutes=10)
        bus.catch_up()
        # The late file counts from 9:05, before the checkpoint at 9:10, so the subscriber clears
        # its rows and replays every arrived record (D-694, D-1091).
        _arrive(own, "late", encode_record(late), minutes=5)
        bus.catch_up()
        kept = _kept(own)
        organisations = own.connection.execute('SELECT "id" FROM "organisation"').fetchall()

    assert organisations == [(str(ORGANISATION),)]
    assert kept == _sha256(line)


def test_a_founding_that_arrives_after_the_checkpoint_keeps_the_fingerprint_of_its_line(
    tmp_path: Path,
) -> None:
    clock = FakeClock()
    named = records.OrganisationBody(organisation=ORGANISATION, name="Invented Camera Group")
    first = _record(records.ORGANISATION, named.model_dump(mode="json"), clock)
    line = _keys_reversed(_founding(clock))

    with open_own_file(tmp_path) as own:
        bus = _bus(own)
        _arrive(own, "name", encode_record(first), minutes=5)
        bus.catch_up()
        # The checkpoint now sits at 9:05, so the subscriber reads the founding file of 9:10 as
        # a record after its checkpoint, without a replay (D-1091).
        _arrive(own, "founding", line, minutes=10)
        bus.catch_up()
        kept = _kept(own)

    assert kept == _sha256(line)


def test_a_waiting_founding_takes_the_fingerprint_of_the_line_that_the_outbox_stored(
    tmp_path: Path,
) -> None:
    # An earlier version of PACHA stored the line with another order of keys before an update,
    # and the record still waits for its file (D-1093).
    record = _founding(FakeClock())
    line = _keys_reversed(record)

    with (
        open_own_file(tmp_path) as own,
        RecordOutbox(tmp_path / OUTBOX_FILE, OneFolder(SHARED)) as outbox,
    ):
        _store_as_earlier_version(tmp_path / OUTBOX_FILE, record, line)
        waiting = OwnWaitingRecords(ExchangeStore(own), outbox, [SHARED])
        _bus(own, waiting).catch_up()
        kept = _kept(own)

    assert kept == _sha256(line)


def _waiting_founding(signer: Ed25519Signer, line: bytes) -> ReceivedFile:
    """Give a file of a founding's line that went up and still waits for its stamps."""
    first = FirstLine(
        format=FORMAT_VERSION,
        organisation=ORGANISATION,
        folder=SHARED.folder,
        key=signer.key,
        number=1,
        previous=None,
    )
    written = write_record_file(first, [line], signer)
    return replace(
        waiting_file("founding", written.fingerprint),
        key=signer.key,
        folder=SHARED.folder,
        number=1,
        content=written.content,
    )


def test_a_founding_held_only_in_a_file_that_waits_for_its_stamps_keeps_the_sha256_of_its_line(
    tmp_path: Path,
) -> None:
    # An earlier version wrote the file with another order of keys and sent it while no notary
    # answered. The outbox let the record go after the upload, so only the file that waits for
    # its stamps holds the line through the update (D-597, D-1093).
    signer = signer_for_test()
    record = _founding(FakeClock(), key=signer.key)
    line = _keys_reversed(record)

    with (
        open_own_file(tmp_path) as own,
        RecordOutbox(tmp_path / OUTBOX_FILE, OneFolder(SHARED)) as outbox,
    ):
        outbox.append(record)
        outbox.remove([record])
        store = ExchangeStore(own)
        store.note_file(_waiting_founding(signer, line))
        waiting = OwnWaitingRecords(store, outbox, [SHARED])
        _bus(own, waiting).catch_up()
        kept = _kept(own)

    assert kept == _sha256(line)


def test_a_founding_in_another_computers_file_sets_nothing_before_its_stamps(
    tmp_path: Path,
) -> None:
    signer = signer_for_test()
    line = encode_record(_founding(FakeClock(), key=signer.key))

    with (
        open_own_file(tmp_path) as own,
        RecordOutbox(tmp_path / OUTBOX_FILE, OneFolder(SHARED)) as outbox,
    ):
        store = ExchangeStore(own)
        store.note_file(_waiting_founding(signer, line))
        _bus(own, OwnWaitingRecords(store, outbox, [SHARED])).catch_up()
        kept = _kept(own)

    # The outbox remembers no record under that key, so no author here sees her own act (D-577).
    assert kept is None


@st.composite
def _founding_lines(draw: st.DrawFn) -> bytes:
    """Draw a founding record's line in any order of keys, spacing and escaping of JSON."""
    client = draw(st.text(st.characters(codec="utf-8", exclude_categories=["Cs"]), min_size=1))
    facts = records.ClientFacts(
        client_id=ClientId(client),
        secret_expiry=draw(st.none() | st.dates()),
        audience=draw(st.none() | st.sampled_from(ClientAudience)),
    )
    body = _founding_body(OrganisationId(draw(st.uuids())), facts)
    fields = json.loads(encode_record(_founding(FakeClock(), body)))
    fields["body"] = dict(draw(st.permutations(list(fields["body"].items()))))
    ordered = dict(draw(st.permutations(list(fields.items()))))
    separators = draw(st.sampled_from([(",", ":"), (", ", ": ")]))
    escape = draw(st.booleans())
    return json.dumps(ordered, ensure_ascii=escape, separators=separators).encode()


@given(line=_founding_lines())
def test_any_line_of_a_founding_record_keeps_the_sha256_of_its_bytes(
    tmp_path_factory: pytest.TempPathFactory, line: bytes
) -> None:
    folder = tmp_path_factory.mktemp("founding")

    with open_own_file(folder) as own:
        _arrive(own, "founding", line, minutes=10)
        _bus(own).catch_up()
        kept = _kept(own)

    assert kept == _sha256(line)
