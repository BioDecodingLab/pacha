"""The register's private values reach the coordinators' folder alone, through real record files.

create_deployment and a relocation typed by hand record two stations with their exact positions
and their locations' names, and the names of who set up the first deployment. The core's folder
rule files the records that carry these values in the coordinators' folder (D-354, D-874, QA-0).
A member's computer that reads only the shared folder rebuilds its rows without them. A
coordinator's computer rebuilds the whole rows however the records of the two folders interleave,
while each folder's records keep the order of their file (D-1091).
"""

import dataclasses
import datetime as dt
from collections import deque
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Final, cast

import pacha_loops
import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from hypothesis.vendor.pretty import RepresentationPrinter

from pacha.field_register.records import ROW_OF
from pacha.field_register.tables import DeploymentRow, StationRow, SurveyDeploymentsRow
from pacha.local_api.core import folder_rule_of
from pacha.shared_kernel.dtos import NewStation, Position, SharedFolder
from pacha.shared_kernel.enumerations import FolderKind, VisitAction
from pacha.shared_kernel.own_lock import read_locked
from pacha.shared_kernel.records import Record, decode_record
from pacha.shared_kernel.services import OUTBOX_FILE, RecordOutbox
from tests.support.bus import arrival
from tests.support.field_register import (
    COORDINATOR,
    ORGANISATION,
    RegisterWorld,
    new_deployment,
    new_visit,
)
from tests.support.records import signer_for_test

if TYPE_CHECKING:
    import peewee

SHARED: Final = SharedFolder(folder="shared", shared_by="Highland Nature Trust")
COORDINATORS: Final = SharedFolder(folder="coordinators", shared_by="Highland Nature Trust")
FOLDERS: Final = {FolderKind.SHARED_FOLDER: SHARED, FolderKind.COORDINATORS_FOLDER: COORDINATORS}
# Exact positions carry more decimals than the generalised position of about 1 km, which keeps
# two (D-874), so the exact digits appear nowhere in the shared folder's file.
UPPER_LOOKOUT: Final = NewStation(
    code="ST22",
    location_name="Upper lookout",
    coordinates=Position(latitude=-0.612345, longitude=-78.298765),
)
LOWER_RIDGE: Final = NewStation(
    code="ST23",
    location_name="Lower ridge",
    coordinates=Position(latitude=-0.654321, longitude=-78.312468),
)
SET_UP_BY: Final = frozenset({"Rita Invented", "Ivo Rand"})
RELOCATED: Final = dt.datetime(2026, 6, 16, 15, 0, tzinfo=dt.UTC)
# Every value that only coordinators may read, as a record file's bytes carry it.
PRIVATE_TEXTS: Final = (
    "-0.612345",
    "-78.298765",
    "-0.654321",
    "-78.312468",
    "Upper lookout",
    "Lower ridge",
    "Rita Invented",
    "Ivo Rand",
)
# The columns that a member's computer leaves empty, by record type, written out so that dropping
# one that the act fills from the register's list of private columns fails here. The act gives a
# new station no height and no random code, so the task that first records them tests their leak.
PRIVATE_COLUMNS: Final[Mapping[str, tuple[str, ...]]] = {
    "Station": ("location_name", "position", "altitude_metres", "random_code"),
    "Deployment": ("setup_by",),
    "Camera": ("comment",),
    "Survey": ("area",),
}

type Rows = dict[str, list[dict[str, object]]]


@dataclasses.dataclass(frozen=True)
class Sent:
    """What the author's computer sent, and the rows it holds.

    Attributes:
        files: The bytes of each folder's record file.
        shared: The records of the shared folder's file, as another computer reads them.
        coordinators: The records of the coordinators' folder's file, read the same way.
        rows: The author's rows of every record table.
    """

    # A failing test prints its fixtures, and about 36 kB of bytes and rows would hide the picks
    # that reproduce the failure, so no field enters the representation.
    files: dict[FolderKind, bytes] = dataclasses.field(repr=False)
    shared: list[Record] = dataclasses.field(repr=False)
    coordinators: list[Record] = dataclasses.field(repr=False)
    rows: Rows = dataclasses.field(repr=False)

    def _repr_pretty_(
        self,
        printer: RepresentationPrinter,
        cycle: bool,  # noqa: FBT001  # Hypothesis's printer passes this flag by position.
    ) -> None:
        """Print the short representation in Hypothesis's report of a failing example.

        Hypothesis prints a dataclass field by field and ignores ``repr=False``, but it reads this
        method first.
        """
        del cycle  # Sent holds no reference to itself, so the printer never meets it twice.
        printer.text(repr(self))


def _act(world: RegisterWorld) -> None:
    """Place «CAM 207» at the new station ST22, then move it by hand to the new station ST23."""
    surveys = frozenset({world.survey()})
    request = new_deployment(world.camera(), surveys, place=UPPER_LOOKOUT)
    first = world.place(request.model_copy(update={"set_up_by": SET_UP_BY}))
    moved = new_visit(VisitAction.RELOCATION, RELOCATED, new_station=LOWER_RIDGE)
    world.service.add_visit_by_hand(COORDINATOR, first, moved)


def _write_files(records: list[Record], folder: Path) -> tuple[dict[FolderKind, bytes], bytes]:
    """File the records through the real outbox and write one record file per folder.

    A folder that no record reaches gets no file, and its empty bytes let the assertions name the
    values that went elsewhere.
    """
    signer = signer_for_test()
    files: dict[FolderKind, bytes] = {}
    with RecordOutbox(folder / OUTBOX_FILE, folder_rule_of(FOLDERS)) as outbox:
        outbox.append(*records)
        for kind, shared_folder in FOLDERS.items():
            path = folder / f"{shared_folder.folder}-1.jsonl"
            waiting = outbox.records_for(shared_folder)
            written = outbox.write_file(shared_folder, waiting, ORGANISATION, signer, path)
            files[kind] = b"" if written is None else read_locked(path)
    return files, signer.public_key()


def _read(content: bytes, public_key: bytes) -> list[Record]:
    """Read a record file's records once the Rust check accepts the file and each record.

    A folder without a file gives no record.
    """
    if not content:
        return []
    entries = pacha_loops.check_record_file(content, public_key, b"")
    assert [entry[0] for entry in entries] == [0] * len(entries)
    return [decode_record(line) for line in content.split(b"\n")[1 : len(entries)]]


def _rows(world: RegisterWorld) -> Rows:
    """Give every row of the record tables, without the subscriber's checkpoint."""
    tables: dict[str, type[peewee.Model]] = {**ROW_OF, "SurveyDeployments": SurveyDeploymentsRow}
    with world.own.bound():
        # Peewee's stubs type a query of dictionaries as a query of rows, so the cast says what
        # .dicts() gives.
        found = {
            name: cast("Iterable[dict[str, object]]", model.select().dicts())
            for name, model in tables.items()
        }
        return {
            name: sorted(rows, key=lambda row: repr(sorted(row.items())))
            for name, rows in found.items()
        }


def _without_private_columns(rows: Rows) -> Rows:
    """Give the rows as a computer without the coordinators' folder rebuilds them."""
    return {
        name: [{**row, **dict.fromkeys(PRIVATE_COLUMNS.get(name, ()))} for row in table]
        for name, table in rows.items()
    }


def _land(world: RegisterWorld, records: Iterable[Record]) -> None:
    """Land the records a minute apart, in the order given, and let the subscriber catch up."""
    world.outbox.waiting.history.land(*[arrival(r, m) for m, r in enumerate(records)])
    world.outbox.bus.catch_up()


@pytest.fixture
def sent(tmp_path: Path) -> Sent:
    """Make the author's act, file its records and read both record files back."""
    with RegisterWorld.open(tmp_path / "author") as author:
        _act(author)
        made, rows = list(author.outbox.waiting.made), _rows(author)
    outbox = tmp_path / "outbox"
    outbox.mkdir()
    files, public_key = _write_files(made, outbox)
    shared = _read(files[FolderKind.SHARED_FOLDER], public_key)
    coordinators = _read(files[FolderKind.COORDINATORS_FOLDER], public_key)
    return Sent(files=files, shared=shared, coordinators=coordinators, rows=rows)


def test_only_the_coordinators_folder_holds_the_private_values(sent: Sent) -> None:
    shared = sent.files[FolderKind.SHARED_FOLDER]
    coordinators = sent.files[FolderKind.COORDINATORS_FOLDER]

    leaked = [text for text in PRIVATE_TEXTS if text.encode() in shared]
    missing = [text for text in PRIVATE_TEXTS if text.encode() not in coordinators]

    assert (leaked, missing) == ([], [])
    assert {r.type for r in sent.coordinators} == {
        f"{kind}ForCoordinators" for kind in PRIVATE_COLUMNS
    }
    assert not any(r.type.endswith("ForCoordinators") for r in sent.shared)
    # A member still reads each station's code and its position at about 1 km (D-874).
    assert all(
        text in shared for text in (b"ST22", b"ST23", b"-0.61", b"-78.3", b"-0.65", b"-78.31")
    )


def test_a_members_computer_rebuilds_its_rows_without_the_private_values(
    sent: Sent, tmp_path: Path
) -> None:
    with RegisterWorld.open(tmp_path / "member") as member:
        _land(member, sent.shared)

        stations = member.rows(StationRow)
        deployments = member.rows(DeploymentRow)

    places = sorted((s.code, s.location_name, s.position, s.generalised_position) for s in stations)
    assert places == [
        ("ST22", None, None, '{"latitude":-0.61,"longitude":-78.3}'),
        ("ST23", None, None, '{"latitude":-0.65,"longitude":-78.31}'),
    ]
    assert [d.setup_by for d in deployments] == [None, None]
    authors = {str(d["setup_by"]) for d in sent.rows["Deployment"] if d["setup_by"] is not None}
    assert authors == {"Ivo Rand; Rita Invented"}


def _interleaved(
    shared: list[Record], coordinators: list[Record], picks: list[bool]
) -> list[Record]:
    """Merge the two folders' records, each in its file's order: True takes the next shared one."""
    queues = {True: deque(shared), False: deque(coordinators)}
    merged = [queues[pick].popleft() for pick in picks if queues[pick]]
    return [*merged, *queues[True], *queues[False]]


@settings(
    max_examples=25,
    # The fixture's records and rows are only read, so every example may share them, and each
    # example opens its computer in a folder of its own.
    suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow],
)
@given(picks=st.lists(st.booleans(), max_size=40), reads_coordinators=st.booleans())
def test_each_computer_rebuilds_the_rows_its_folders_allow_however_the_two_folders_interleave(
    sent: Sent,
    tmp_path_factory: pytest.TempPathFactory,
    picks: list[bool],
    *,
    reads_coordinators: bool,
) -> None:
    # Arrange: a coordinator's computer reads both folders, whose files may arrive in any
    # interleaving; a member's computer reads the shared folder alone.
    received = _interleaved(sent.shared, sent.coordinators if reads_coordinators else [], picks)
    expected = sent.rows if reads_coordinators else _without_private_columns(sent.rows)
    with RegisterWorld.open(tmp_path_factory.mktemp("computer")) as computer:
        # Act
        _land(computer, received)

        # Assert
        assert _rows(computer) == expected
