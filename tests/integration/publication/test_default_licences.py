"""The default licences against the real SQLite files and a real record file (UC-11 V4).

The founder's computer founds an invented organisation and sets its licences twice through
Publication's service. Its outbox then writes the record file, and a member's computer lands the
file's records on Synchronisation's real subscriber. The member must read the second pair through
the read-only view, and a fresh file that replays every record must hold the same organisation
row (D-1056, D-1057, C52 of D-1079, D-694).
"""

from pathlib import Path

from pacha.shared_kernel.bus import RecordBus
from pacha.shared_kernel.dtos import DefaultLicences
from pacha.shared_kernel.files import Module, OwnFile
from pacha.shared_kernel.records import Record, decode_record
from pacha.shared_kernel.views import OrganisationView, OwnerFile
from pacha.synchronisation import records
from pacha.synchronisation.subscriber import SynchronisationSubscriber
from pacha.synchronisation.tables import open_own_file
from tests.support.bus import History, Waiting, arrival
from tests.support.founding import SHARED
from tests.support.publication import PublicationWorld

FIRST = DefaultLicences(data_licence="CC BY 4.0", media_licence="CC BY-NC 4.0")
SECOND = DefaultLicences(data_licence="CC0 1.0", media_licence="CC BY 4.0")


def _record_file_of(world: PublicationWorld, path: Path) -> list[Record]:
    """Write the founder's record file and read its records back, as another computer does."""
    founding = world.founding
    waiting = founding.outbox.records_for(SHARED)
    founding_record = next(r for r in waiting if r.type == records.FOUNDING_RECORD)
    body = records.read_body(records.FoundingBody, founding_record)
    signer = founding.secrets.signer_of(body.computer_key)
    founding.outbox.write_file(SHARED, waiting, body.organisation, signer, path)
    # The first line and the last are the file's own; the records lie between them (D-581).
    return [decode_record(line) for line in path.read_bytes().splitlines()[1:-1]]


class _Member:
    """Another computer: Synchronisation's own file, a bus and the history of what arrived."""

    def __init__(self, folder: Path, own: OwnFile) -> None:
        self.organisations = OrganisationView(OwnerFile.of(folder, Module.SYNCHRONISATION))
        self.own = own
        self.history = History()
        self.bus = RecordBus(self.history, Waiting(self.history))
        self.bus.subscribe(SynchronisationSubscriber(own).subscriber)

    def land(self, landed: list[Record]) -> None:
        for minute, record in enumerate(landed, start=1):
            self.history.land(arrival(record, minute))
        self.bus.catch_up()

    def organisation_row(self) -> list[tuple[object, ...]]:
        return [tuple(row) for row in self.own.connection.execute('SELECT * FROM "organisation"')]


def test_a_member_reads_the_licences_of_the_last_record_and_a_replay_gives_the_same_row(
    tmp_path: Path,
) -> None:
    for name in ("founder", "member", "fresh"):
        (tmp_path / name).mkdir()
    with PublicationWorld.open(tmp_path / "founder") as world:
        for licences in (FIRST, SECOND):
            world.service.set_default_licences(
                world.coordinator, licences.data_licence, licences.media_licence
            )
        landed = _record_file_of(world, tmp_path / "file.jsonl")
        with (
            open_own_file(tmp_path / "member") as member_own,
            open_own_file(tmp_path / "fresh") as fresh_own,
        ):
            member = _Member(tmp_path / "member", member_own)
            fresh = _Member(tmp_path / "fresh", fresh_own)
            member.bus.hand_on_waiting(tuple(landed))
            member.land(landed)
            member.land(landed)

            fresh.land(landed)

            assert member.organisations.default_licences() == SECOND
            assert fresh.organisation_row() == member.organisation_row()
