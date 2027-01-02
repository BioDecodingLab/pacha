"""The steps of UC-10 V2: the first exchange of Olga's new laptop, from its plan to its report.

Four annotators and a coordinator, who signs a second rule version and a calibration, write a
season of invented acts, each sent from its author's computer in a file of its own.
Greta's computer packs the season's weeks into bundles each Monday, and the files sent since the
last Monday stay loose (D-596). Nadia's computer receives every file as it comes, so the fields
that her Annotation derives act by act are what Olga's laptop must reach by its replay (D-694).

Olga is an expert, so the storage refuses the coordinators' folder to her account (D-354). Her
laptop reads its plan through the real storage adapter over the fake cloud store. A control stands
for rclone's «core/stats», at the speed at which the laptop's files take three minutes.
"""

import dataclasses
import datetime as dt
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from pacha.annotation import domain
from pacha.annotation.rule_records import RuleReads
from pacha.annotation.subscriber import AnnotationSubscriber
from pacha.annotation.tables import open_own_file as open_annotation_file
from pacha.shared_kernel.dtos import FirstSynchronisationPlan, SharedFolder
from pacha.shared_kernel.enumerations import Role, SynchronisationTrigger
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import ComputerId, PersonId, RecordId, RuleVersionNumber
from pacha.shared_kernel.records import Record, Verdict, make_record
from pacha.synchronisation.adapters.first_download import FirstDownload, RclonePace
from pacha.synchronisation.adapters.rclone import RcloneStorageProvider
from pacha.synchronisation.bundles import first_bundle_records
from pacha.synchronisation.domain import BundleHash, Week
from pacha.synchronisation.exchange_sources import FolderList
from pacha.synchronisation.exchange_store import FileState
from pacha.synchronisation.folder_paths import LoneFolders
from pacha.synchronisation.records import ComputerKeyRegistrationBody
from pacha.synchronisation.store import MembershipRows
from tests.acceptance.steps.scenario import Step
from tests.support.annotation import PartitionWorld
from tests.support.annotation_founding import founding_record
from tests.support.annotation_records import copy_seeded_rows
from tests.support.bundles import ReadingStore, WriteOnly
from tests.support.consensus import FoundedBatch
from tests.support.exchange_world import PERSON, SHARED, Computer, World
from tests.support.folder_access import SharedStore, account
from tests.support.media_upload import StoreHashes
from tests.support.membership import person_of
from tests.support.misplaced_copy import COORDINATORS, THIRD
from tests.support.rule_contract import bare_parameters
from tests.support.storage_console import ConsoleScript
from tests.support.store_room import grant_role
from tests.support.synchronisation import FakeStopwatch
from tests.support.take import Scene

if TYPE_CHECKING:
    from tests.scenario_bindings.synchronisation.uc_10 import Uc10World

FIRST_FLOWS: Final = frozenset({"V2"})
"""The flows of UC-10 whose steps this module performs."""

_REQUEST: Final = SynchronisationTrigger.REQUEST
_SEASON: Final = dt.datetime(2030, 3, 11, 8, 0, tzinfo=dt.UTC)
"""The Monday on which the season starts; its two weeks end before Monday 25 March."""
_THREE_MINUTES: Final = dt.timedelta(minutes=3)
_OLGAS_ACCOUNT: Final = "olga@example.org"
_DERIVED: Final = (
    "SELECT id, state, lead, final_stamp FROM field_of_a_sequence ORDER BY id",
    "SELECT id, counted, not_counted_reason FROM answer ORDER BY id",
    "SELECT id, number, arrived_at FROM consensus_rule ORDER BY id",
    "SELECT id, arrived_at FROM calibration ORDER BY id",
)
"""What a replay derives from the answers, the rule versions and the calibrations."""

type Handler = Callable[["Uc10World", Step], bool]


@dataclass
class FirstEpisode:
    """The season, the computers that wrote it and Olga's new laptop.

    Attributes:
        store: The cloud store, which notes every read.
        greta: Greta's computer, which packs the bundles.
        nadia: Nadia's computer, which received every file as it came.
        nadias_fields: Her file of Annotation.
        olga: Olga's laptop.
        olgas_fields: The laptop's file of Annotation, which starts without a record.
    """

    store: ReadingStore
    greta: Computer
    nadia: Computer
    nadias_fields: OwnFile
    olga: Computer
    olgas_fields: OwnFile

    def waiting(self) -> dict[str, int]:
        """Give the size of each file that Olga's laptop should receive, by path.

        They are the bundles of the two folders that an expert opens, and the record files of
        the week of 25 March, counted from the store's paths apart from the code.
        """
        return {
            path: len(content)
            for path, content in self.store.files.items()
            if path.startswith(("shared/", "third/"))
            and ("/bundles/" in path or "/records/2030-03-25/" in path)
        }


class _MeasuredDownloads:
    """Answers «core/stats» as rclone does on a laptop whose waiting files take three minutes."""

    def __init__(self, waiting: Callable[[], int]) -> None:
        """Take the size of the waiting files, which the season fixes after the laptop exists."""
        self._waiting = waiting

    def call(self, command: str, params: Mapping[str, object]) -> dict[str, object]:
        """Give a thousandth of the waiting bytes, moved in a thousandth of three minutes."""
        assert (command, params) == ("core/stats", {})  # nosec B101 # No other call is made.
        moved = max(self._waiting() // 1_000, 1)
        return {"bytes": moved, "transferTime": _THREE_MINUTES.total_seconds() / 1_000}


def _olga_gets_a_new_laptop(world: "Uc10World", _step: Step) -> bool:
    world.open_episode(_SEASON)
    inner, store = world.world, world.world.store
    assert isinstance(store, ReadingStore)  # nosec B101 # Every episode opens over one.
    greta = inner.computer(
        "greta",
        plan=FolderList((SHARED, THIRD, COORDINATORS)),
        bundles=True,
        hashes=StoreHashes(store),
    )
    grant_role(greta.own, PERSON, Role.COORDINATOR)
    nadia = inner.computer("nadia", author=person_of("nadia"))
    scene = world.keep_open(PartitionWorld.open(inner.root / "scene"))
    founding = founding_record(scene.clock, organisation=scene.people.organisation)
    batch = FoundedBatch.found(scene, founding)
    nadias_fields = _annotation_of(world, nadia, scene.own)
    olga = _laptop(world, inner)
    olgas_fields = _annotation_of(world, olga, scene.own)
    world.first = FirstEpisode(store, greta, nadia, nadias_fields, olga, olgas_fields)
    _write_the_season(inner, batch, world.first)
    store.reads.clear()
    return True


def _annotation_of(world: "Uc10World", computer: Computer, seeded: OwnFile) -> OwnFile:
    """Open a computer's file of Annotation with the seeded rows, and subscribe the module."""
    folder = computer.folder / "annotation"
    folder.mkdir()
    own = world.keep_open(open_annotation_file(folder))
    copy_seeded_rows(seeded, own)
    computer.bus.subscribe(AnnotationSubscriber(own).subscriber)
    return own


def _laptop(world: "Uc10World", inner: World) -> Computer:
    """Give Olga's laptop, whose account opens the shared folder and the third one alone."""
    script = ConsoleScript(
        accesses={folder: [account(_OLGAS_ACCOUNT)] for folder in ("shared", "third")}
    )
    reached = SharedStore(inner.cloud, script, _OLGAS_ACCOUNT)
    inner.reached["olga"] = reached

    pace = RclonePace(_MeasuredDownloads(lambda: sum(_episode(world).waiting().values())))
    olga = inner.computer(
        "olga",
        author=person_of("olga"),
        plan=FolderList((SHARED, THIRD)),
        bundles=True,
        storage=RcloneStorageProvider(
            reached,
            (),
            organisation=LoneFolders("shared", "coordinators", "third"),
            first_download=FirstDownload(reached, pace, FakeStopwatch()),
        ),
    )
    olga.secrets.private_keys[olga.key] = olga.signer.private
    with olga.own.transaction() as connection:
        MembershipRows(connection).put_computer_key_registration(
            RecordId(uuid.uuid4()),
            ComputerKeyRegistrationBody(
                person=olga.author,
                computer=ComputerId(uuid.uuid4()),
                computer_key=olga.key,
                public_key=olga.signer.public_key().hex(),
            ),
        )
    return olga


def _write_the_season(world: World, batch: FoundedBatch, episode: FirstEpisode) -> None:
    """Send each act in its order, over two bundled weeks and the week that is still open.

    Three annotators agree in the first week, so their fields become Final and the sequence leaves
    its batch. In the second week a stricter rule version asks a fourth answer, which reopens them,
    and a calibration weighs the three. The sequence stays free, so a coordinator offers it in a
    second batch. The fourth answer comes there in the open week, so the laptop reaches the same
    fields only from the bundles and the loose files together.
    """
    scene = batch.world
    senders: dict[PersonId, Computer] = {}
    sent = 0

    def send_written() -> None:
        nonlocal sent
        written = [record for act in scene.outbox.appended for record in act]
        for record in written[sent:]:
            _send(world, senders, record, SHARED)
        sent = len(written)
        batch.arrive_waiting()
        episode.nadia.synchronise(_REQUEST)

    for record in [arrival.record for arrival in scene.history.arrivals.values()]:
        _send(world, senders, record, SHARED)
    voters = []
    for _ in range(3):
        voters.append(batch.take())
        send_written()
        batch.answer(voters[-1], "Animal", "Camina")
        send_written()
    for folder in (THIRD, COORDINATORS):
        _send_other(world, folder)
    _pack_on_monday(world, episode)
    coordinator = PersonId(uuid.uuid4())
    scene.people.give(coordinator, Role.COORDINATOR)
    scene.service.update_consensus_rule(
        coordinator, RuleVersionNumber(1), bare_parameters(minimum_agreeing_people=4)
    )
    send_written()
    calibration = _calibration(batch, coordinator, [voter.person for voter in voters])
    scene.outbox.append(calibration)
    send_written()
    _pack_on_monday(world, episode)
    offer = Scene(scene).annotation_batch(
        sequences=1, founded=batch.offer.fields, held=batch.offer.sequences
    )
    send_written()
    again = dataclasses.replace(batch, offer=offer)
    voters.append(again.take())
    send_written()
    again.answer(voters[-1], "Animal", "Camina")
    send_written()
    for folder in (THIRD, COORDINATORS):
        _send_other(world, folder)
    world.advance()
    episode.nadia.synchronise(_REQUEST)


def _calibration(batch: FoundedBatch, signer: PersonId, people: list[PersonId]) -> Record:
    """Sign a calibration that gives each annotator one reliability on the observation type."""
    scene = batch.world
    rule = RuleReads(scene.own.connection).in_force(scene.people.organisation)
    assert rule is not None  # nosec B101 # The founding gives version 1.
    weighed = tuple(
        domain.FieldReliability(
            person=person,
            value=0.8,
            easy_score=0.8,
            hard_score=0.8,
            at_bound=False,
            field=batch.kinds[0],
        )
        for person in people
    )
    values = domain.CalibrationValues(field_reliabilities=weighed)
    made = domain.Calibration.create(rule, signer, scene.clock.now(), None, None, values)
    return make_record(
        scene.clock,
        record_type="Calibration",
        version=1,
        author=signer,
        key=scene.key,
        body=made.body(),
    )


def _send(
    world: World, senders: dict[PersonId, Computer], record: Record, folder: SharedFolder
) -> None:
    """Send one act from its author's computer, in a file of its own, a minute after the last."""
    if record.author not in senders:
        senders[record.author] = world.computer(
            f"sender-{len(world.computers)}", author=record.author, plan=WriteOnly(folder)
        )
    sender = senders[record.author]
    world.advance()
    sender.outbox.append(record.model_copy(update={"key": sender.key}))
    sender.synchronise(_REQUEST)


def _send_other(world: World, folder: SharedFolder) -> None:
    """Send three records into another folder, which hold nothing that a field is derived from."""
    sender = world.computer(f"sender-{len(world.computers)}", plan=WriteOnly(folder))
    world.advance()
    sender.append(3)
    sender.synchronise(_REQUEST)


def _pack_on_monday(world: World, episode: FirstEpisode) -> None:
    """Let Greta's computer pack the week on the next Monday at 7:50 and send its records."""
    now = world.clock.now()
    monday = Week.of(now.date()).monday + dt.timedelta(days=7)
    start = dt.datetime.combine(monday, dt.time(7, 50), tzinfo=dt.UTC)
    world.advance((start - now).total_seconds() / 60)
    episode.greta.synchronise(_REQUEST)
    world.advance()
    episode.greta.synchronise(_REQUEST)


def _episode(world: "Uc10World") -> FirstEpisode:
    assert world.first is not None  # nosec B101 # The scenario's Given makes it.
    return world.first


def _olga_opens_the_new_laptop(world: "Uc10World", _step: Step) -> bool:
    # Nothing moves until she confirms, so the laptop still holds no record (UC-10 V2.1).
    world.world.advance()
    return not _episode(world).olga.arrived()


def _plan(episode: FirstEpisode) -> FirstSynchronisationPlan:
    """Ask for the plan as the screen does before the first exchange."""
    return episode.olga.service.get_first_synchronisation_plan(episode.olga.author)


def _pacha_shows_the_laptops_key(world: "Uc10World", _step: Step) -> bool:
    episode = _episode(world)
    return _plan(episode).computer_key == episode.olga.key


def _pacha_says_what_it_will_receive_and_how_long(world: "Uc10World", _step: Step) -> bool:
    episode = _episode(world)
    plan = _plan(episode)
    waiting = episode.waiting()
    bundles = [path for path in waiting if "/bundles/" in path]
    return (
        # The first week's bundles of both folders and the second week's of the shared folder.
        len(bundles) == 3
        and len(waiting) > len(bundles)
        and round(plan.volume_to_receive.amount * 1_000_000) == sum(waiting.values())
        and abs(plan.time_to_receive - _THREE_MINUTES) <= dt.timedelta(seconds=10)
        # The plan reads no file of the store.
        and not episode.store.reads
    )


def _olga_confirms(world: "Uc10World", _step: Step) -> bool:
    episode = _episode(world)
    world.world.advance()
    episode.olga.synchronise(_REQUEST)
    return True


def _every_bundle_and_file_inside_is_checked(world: "Uc10World", _step: Step) -> bool:
    episode = _episode(world)
    # The shared folder's records also name the bundle of the coordinators' folder, which stays
    # closed to her.
    bundles = [
        body
        for body in first_bundle_records(episode.olga.own, unjudged=False).values()
        if body.folder != COORDINATORS.folder
    ]
    accepted = {file.path for file in episode.olga.store.files_in(FileState.ACCEPTED)}
    inside = {f"{body.folder}/{file.path}" for body in bundles for file in body.files}
    return (
        {body.path for body in bundles}
        == {path for path in episode.waiting() if "/bundles/" in path}
        and all(
            BundleHash.of(episode.store.files[body.path]).digest == body.hash
            and body.path in episode.store.reads
            for body in bundles
        )
        and inside <= accepted
        # Each file came out of its bundle and never by itself.
        and inside.isdisjoint(episode.store.reads)
    )


def _this_weeks_files_arrive(world: "Uc10World", _step: Step) -> bool:
    episode = _episode(world)
    loose = {path for path in episode.waiting() if "/records/" in path}
    accepted = {file.path for file in episode.olga.store.files_in(FileState.ACCEPTED)}
    return bool(loose) and loose <= accepted and loose <= set(episode.store.reads)


def _derived(own: OwnFile) -> list[list[tuple[object, ...]]]:
    return [own.connection.execute(query).fetchall() for query in _DERIVED]


def _the_replay_ends_at_the_same_fields(world: "Uc10World", _step: Step) -> bool:
    episode = _episode(world)
    replayed = _derived(episode.olgas_fields)
    fields, answers, rules, calibrations = replayed
    return (
        replayed == _derived(episode.nadias_fields)
        and {row[1] for row in fields} == {"Final"}
        and (len(answers), len(rules), len(calibrations)) == (8, 2, 1)
    )


def _pacha_shows_what_was_exchanged(world: "Uc10World", _step: Step) -> bool:
    episode = _episode(world)
    report = episode.olga.service.get_exchange_report(episode.olga.author)
    arrived = episode.olga.arrived()
    return (
        report.records_received == len(arrived) > 0
        and report.records_not_counted == 0
        and not report.files_missing
    )


def _nothing_is_left_before_she_starts(world: "Uc10World", _step: Step) -> bool:
    # Olga works on complete fields only: every record of her two folders arrived and counts.
    episode = _episode(world)
    received = {a.record.identifier: a.record.verdict for a in episode.olga.arrived()}
    known = {a.record.identifier for a in episode.nadia.arrived()}
    return known <= received.keys() and set(received.values()) == {Verdict.COUNTS}


GIVEN: Final[Mapping[str, Handler]] = {
    "Olga, an expert, gets a new laptop at the end of March": _olga_gets_a_new_laptop,
}
WHEN: Final[Mapping[str, Handler]] = {
    "the new laptop synchronises for the first time": _olga_opens_the_new_laptop,
    "Olga confirms": _olga_confirms,
}
THEN: Final[Mapping[str, Handler]] = {
    "PACHA shows the new laptop's key": _pacha_shows_the_laptops_key,
    (
        "PACHA says that the laptop will receive the bundles of the season's weeks and the files "
        "sent since Monday, in about three minutes"
    ): _pacha_says_what_it_will_receive_and_how_long,
    "PACHA checks each bundle against its signed record and each file inside": (
        _every_bundle_and_file_inside_is_checked
    ),
    "PACHA receives this week's files": _this_weeks_files_arrive,
    (
        "PACHA derives every field by replaying the answers, rule versions and calibrations in "
        "the order the cloud stamped them"
    ): _the_replay_ends_at_the_same_fields,
    "PACHA shows what was exchanged": _pacha_shows_what_was_exchanged,
    "only then can Olga start working": _nothing_is_left_before_she_starts,
}
