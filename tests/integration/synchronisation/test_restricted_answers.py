"""A restricted field's answers and messages wait for their folder, through the real files.

Annotation's world keeps its field rows in its own SQLite file, and the coordinator's mark lands
through the bus as a file of another computer does (D-1056, D-1091). Synchronisation's subscriber
listens on the same bus, and the outbox files each answer and message by the running core's rule,
which reads the field's readers through Annotation's ``FieldView`` (UC-43 V5.2, V7.4; UC-45 V9;
D-955). The fields and the organisation are invented.
"""

import dataclasses
import datetime as dt
import uuid
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import pytest

from pacha.annotation.tables import open_own_file as open_annotation_file
from pacha.local_api.running import running_parts
from pacha.shared_kernel.enumerations import FieldReaders, FolderKind, LateActsChoice, StorageKind
from pacha.shared_kernel.files import Module, OwnFile
from pacha.shared_kernel.identifiers import (
    ComputerKeyId,
    ObservationFieldId,
    PersonId,
    RecordId,
)
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.records import (
    Record,
    Verdict,
    new_record_id,
)
from pacha.shared_kernel.services import OUTBOX_FILE, RecordOutbox
from pacha.shared_kernel.views import FieldView, OwnerFile
from pacha.synchronisation.adapters.organisation_folder import KeptOrganisationFolder
from pacha.synchronisation.exchange_sources import ORGANISATION_FOLDERS
from pacha.synchronisation.folder_paths import WholeFolder
from pacha.synchronisation.ports import CloudStoreError
from pacha.synchronisation.records import LATE_ACTS_DECISION, MESSAGE, LateActsDecisionBody
from pacha.synchronisation.restricted_fields import ANSWER, ThirdFolder, ThirdFolderMaker
from pacha.synchronisation.subscriber import SynchronisationSubscriber
from pacha.synchronisation.tables import open_own_file
from tests.support.annotation_founding import founding_record
from tests.support.bus import History, arrival
from tests.support.clock import START, FakeClock
from tests.support.fields import COORDINATOR, EXPERT, FieldScene, draft, value_row
from tests.support.outside import NO_OUTSIDE
from tests.support.records import OneKey, sample_record
from tests.support.synchronisation import FakeCloudStore, InMemoryKeyring

_ROOT: Final = "Shared drive/PACHA · Invented Páramo Group"
_FOLDERS: Final = ORGANISATION_FOLDERS
_THIRD: Final = _FOLDERS[FolderKind.THIRD_FOLDER].folder
_OTHER_KEY: Final = ComputerKeyId("b" * 64)


@dataclass(frozen=True)
class _Computer:
    """Annotation's world, Synchronisation's file on the same bus, and an outbox for answers."""

    scene: FieldScene
    own: OwnFile
    outbox: RecordOutbox

    def restrict(
        self, field: ObservationFieldId, readers: FieldReaders, author: PersonId = COORDINATOR
    ) -> Record:
        """Make the record that gives the field new readers, as a coordinator's act does."""
        return self.scene.later_version(
            field,
            at=START,
            becoming=lambda each: dataclasses.replace(each, readers=readers),
            author=author,
        )

    def save(self, field: ObservationFieldId) -> Record:
        """Save an answer to a field in the outbox, as Annotation's act does."""
        answer = sample_record(record_type=ANSWER).model_copy(
            update={"body": {"field": str(field), "values": []}}
        )
        self.outbox.append(answer)
        return answer

    def say(self, field: ObservationFieldId) -> Record:
        """Save the doubt of a first answer to a field, whose conversation it starts (UC-45).

        The act that writes the doubt also starts the conversation, so Annotation's file holds no
        row of the conversation yet when the outbox files the doubt.
        """
        conversation = str(uuid.uuid4())
        message = sample_record(record_type=MESSAGE).model_copy(
            update={
                "body": {
                    "field_of_a_sequence": conversation,
                    "field": str(field),
                    "text": "It drinks at night.",
                }
            }
        )
        self.outbox.append(message)
        return message

    def folder_of(self, saved: Record) -> str:
        """Read the folder for which a record waits in the outbox's own file."""
        with closing(open_file(self.outbox_file)) as connection:
            (row,) = connection.execute(
                "SELECT folder FROM outbox_records WHERE identifier = ?", (str(saved.identifier),)
            ).fetchall()
        return str(row[0])

    @property
    def outbox_file(self) -> Path:
        """The outbox's own file."""
        return self.scene.world.folder / "answers" / OUTBOX_FILE

    @property
    def fields(self) -> FieldView:
        """Annotation's view of its fields, over its own file opened read-only."""
        return FieldView(OwnerFile.of(self.scene.world.folder, Module.ANNOTATION))

    def third(self) -> ThirdFolder:
        """The acts that admit experts and specialists, as Annotation judges them now."""
        return ThirdFolder(self.own.connection, self.fields)


@contextmanager
def _computer(folder: Path) -> Iterator[_Computer]:
    with (
        FieldScene.open(folder, founding=founding_record(FakeClock())) as scene,
        open_own_file(folder) as own,
    ):
        scene.world.bus.subscribe(SynchronisationSubscriber(own).subscriber)
        # The running core's own parts give the rule, so this test checks the files they read.
        # The parts open the secure store, which an in-memory keyring replaces.
        KeptOrganisationFolder(own).keep(WholeFolder(_ROOT), StorageKind.NETWORK_DRIVE)
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr("keyring.get_keyring", InMemoryKeyring)
            rule = running_parts(NO_OUTSIDE, None, folder)(own).ports.folders
        (folder / "answers").mkdir()
        with RecordOutbox(folder / "answers" / OUTBOX_FILE, rule) as outbox:
            yield _Computer(scene, own, outbox)


def _field(computer: _Computer) -> ObservationFieldId:
    field = computer.scene.create(draft("Uso del bebedero", values=(value_row("Bebe"),)))
    computer.scene.world.arrive(*computer.scene.acts_from())
    return field


def test_an_answer_saved_after_the_mark_arrived_waits_for_the_coordinators_folder(
    tmp_path: Path,
) -> None:
    with _computer(tmp_path) as computer:
        field = _field(computer)
        before = computer.save(field)
        mark = computer.restrict(field, FieldReaders.COORDINATORS_ONLY)

        computer.scene.world.arrive(mark)
        after = computer.save(field)

        # The answer saved before the mark reached this computer stays where it went, and the
        # computer that signed the mark copies it into the field's folder (UC-43 V7.4).
        assert computer.folder_of(before) == _FOLDERS[FolderKind.SHARED_FOLDER].folder
        assert computer.folder_of(after) == _FOLDERS[FolderKind.COORDINATORS_FOLDER].folder
        assert not computer.third().admitted()


def test_a_mark_that_admits_experts_and_specialists_sends_answers_to_the_third_folder(
    tmp_path: Path,
) -> None:
    with _computer(tmp_path) as computer:
        field = _field(computer)
        mark = computer.restrict(field, FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS)

        computer.scene.world.arrive(mark)
        answer = computer.save(field)

        assert computer.folder_of(answer) == _THIRD
        assert computer.third().admitted()


@pytest.mark.parametrize(
    ("readers", "folder"),
    [
        (FieldReaders.COORDINATORS_ONLY, FolderKind.COORDINATORS_FOLDER),
        (FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS, FolderKind.THIRD_FOLDER),
        (FieldReaders.EVERY_MEMBER, FolderKind.SHARED_FOLDER),
    ],
)
def test_a_message_waits_for_the_folder_of_the_readers_of_its_field(
    tmp_path: Path, readers: FieldReaders, folder: FolderKind
) -> None:
    # A message about a restricted field can give an answer away, so it never waits for the shared
    # folder (UC-45 V9).
    with _computer(tmp_path) as computer:
        field = _field(computer)
        computer.scene.world.arrive(computer.restrict(field, readers))

        message = computer.say(field)

        assert computer.folder_of(message) == _FOLDERS[folder].folder


def test_a_message_on_a_field_that_the_computer_does_not_know_waits_for_the_coordinators(
    tmp_path: Path,
) -> None:
    # The shared folder never takes a text back, so the folder of the fewest readers holds one
    # whose readers nobody knows here (D-955, QA-0).
    with _computer(tmp_path) as computer:
        message = computer.say(ObservationFieldId(uuid.uuid4()))

        assert computer.folder_of(message) == _FOLDERS[FolderKind.COORDINATORS_FOLDER].folder


@pytest.mark.parametrize("folder", FolderKind)
def test_a_decision_on_late_acts_waits_for_the_folder_that_it_names(
    tmp_path: Path, folder: FolderKind
) -> None:
    with _computer(tmp_path) as computer:
        body = LateActsDecisionBody(
            records=(RecordId(uuid.uuid4()),), choice=LateActsChoice.COUNT, folder=folder
        )
        decision = sample_record(record_type=LATE_ACTS_DECISION).model_copy(
            update={"body": body.model_dump(mode="json")}
        )

        computer.outbox.append(decision)

        assert computer.folder_of(decision) == _FOLDERS[folder].folder


def test_a_lifted_mark_sends_the_next_answer_to_the_shared_folder(tmp_path: Path) -> None:
    with _computer(tmp_path) as computer:
        field = _field(computer)
        computer.scene.world.arrive(computer.restrict(field, FieldReaders.COORDINATORS_ONLY))
        lift = computer.restrict(field, FieldReaders.EVERY_MEMBER)

        computer.scene.world.arrive(lift)
        answer = computer.save(field)

        assert computer.folder_of(answer) == _FOLDERS[FolderKind.SHARED_FOLDER].folder


def test_the_view_gives_no_readers_for_a_field_this_computer_does_not_hold(
    tmp_path: Path,
) -> None:
    with _computer(tmp_path):
        unknown = ObservationFieldId(sample_record().identifier)

        readers = FieldView(OwnerFile.of(tmp_path, Module.ANNOTATION)).readers_of(unknown)

    assert readers is None


def test_a_mark_that_waits_or_does_not_count_admits_no_third_folder(tmp_path: Path) -> None:
    with _computer(tmp_path) as computer:
        field = _field(computer)
        waiting = computer.restrict(field, FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS)
        refused = computer.restrict(field, FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS)

        computer.scene.world.bus.hand_on_waiting([waiting])
        computer.scene.world.arrive(refused, verdict=Verdict.NOT_COUNTED)

        assert not computer.third().admitted()


def _maker(computer: _Computer, cloud: FakeCloudStore, key: ComputerKeyId) -> ThirdFolderMaker:
    return ThirdFolderMaker(computer.own, computer.fields, cloud, OneKey(key))


def test_the_computer_that_signed_the_first_admitting_act_makes_the_third_folder_once(
    tmp_path: Path,
) -> None:
    cloud = FakeCloudStore()
    with _computer(tmp_path) as computer:
        world = computer.scene.world
        field = _field(computer)
        first = computer.restrict(field, FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS)
        later = computer.restrict(field, FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS)
        # Both acts are this computer's, stamped a minute apart, and the later one lands first.
        world.minutes += 2
        early, late = arrival(first, world.minutes - 1), arrival(later, world.minutes)
        world.history.land(late)
        world.bus.catch_up()
        _maker(computer, cloud, first.key).make()
        made = set(cloud.folders)
        cloud.folders.clear()
        # The earlier act's file comes late, so the subscriber replays every arrived record
        # after the folder was made, and the earlier act takes the row (C52 of D-1079, D-1091).
        world.history.land(early)
        world.bus.catch_up()

        _maker(computer, cloud, first.key).make()

        assert _THIRD in made
        assert cloud.folders == set()


def test_an_earlier_act_that_lands_late_gives_the_third_folder_to_its_signer(
    tmp_path: Path,
) -> None:
    cloud = FakeCloudStore()
    with _computer(tmp_path) as computer:
        field = _field(computer)
        first = computer.restrict(field, FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS)
        second = computer.restrict(
            field, FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS
        ).model_copy(update={"key": _OTHER_KEY})
        # The second act lands first, and the first act's file comes late. Every computer orders
        # the two acts by arrival, so the first act's signer makes the folder (D-1091, D-694).
        computer.scene.world.receive([first, second], [1, 0])

        _maker(computer, cloud, _OTHER_KEY).make()
        made_by_the_second = set(cloud.folders)
        _maker(computer, cloud, first.key).make()

        assert made_by_the_second == set()
        assert _THIRD in cloud.folders


def test_an_expert_s_change_of_readers_names_no_maker_and_a_later_coordinator_s_act_does(
    tmp_path: Path,
) -> None:
    cloud = FakeCloudStore()
    with _computer(tmp_path) as computer:
        field = _field(computer)
        # Experts change a field, yet only a coordinator may change its readers, so Annotation
        # refuses the expert's act although it passes the arrival check (QA-5).
        refused = computer.restrict(
            field, FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS, author=EXPERT
        ).model_copy(update={"key": _OTHER_KEY})
        computer.scene.world.arrive(refused)
        opened = computer.fields.readers_of(field)
        admitted_by_the_expert = computer.third().admitted()
        _maker(computer, cloud, _OTHER_KEY).make()
        made_for_the_expert = set(cloud.folders)
        restriction = computer.restrict(field, FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS)

        computer.scene.world.arrive(restriction)
        _maker(computer, cloud, restriction.key).make()

        assert opened is FieldReaders.EVERY_MEMBER
        assert not admitted_by_the_expert
        assert made_for_the_expert == set()
        assert _THIRD in cloud.folders


def test_an_overtaken_restriction_names_no_maker_and_the_next_counted_act_does(
    tmp_path: Path,
) -> None:
    cloud = FakeCloudStore()
    with _computer(tmp_path) as computer:
        field = _field(computer)
        # Both acts change the version in force, and the rival's arrived first, so Annotation
        # counts the rival and not the restriction (UC-43 E10, D-370).
        rival = computer.restrict(field, FieldReaders.EVERY_MEMBER)
        overtaken = computer.restrict(
            field, FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS
        ).model_copy(update={"key": _OTHER_KEY})
        computer.scene.world.arrive(rival, overtaken)
        opened = computer.fields.readers_of(field)
        admitted_by_the_overtaken = computer.third().admitted()
        _maker(computer, cloud, _OTHER_KEY).make()
        made_for_the_overtaken = set(cloud.folders)
        restriction = computer.restrict(field, FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS)

        computer.scene.world.arrive(restriction)
        _maker(computer, cloud, restriction.key).make()

        assert opened is FieldReaders.EVERY_MEMBER
        assert not admitted_by_the_overtaken
        assert made_for_the_overtaken == set()
        assert _THIRD in cloud.folders


def test_the_view_counts_a_version_only_once_it_arrived(tmp_path: Path) -> None:
    with _computer(tmp_path) as computer:
        field = _field(computer)
        mark = computer.restrict(field, FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS)
        # The author sees her waiting mark at once, yet only its arrival orders it beside the
        # acts of other computers (D-577, D-1091).
        computer.scene.world.bus.hand_on_waiting([mark])
        while_waiting = computer.fields.version_counts(mark.identifier)

        computer.scene.world.arrive(mark)

        assert not while_waiting
        assert computer.fields.version_counts(mark.identifier)


def test_a_version_counts_only_once_the_version_that_it_replaces_arrived(tmp_path: Path) -> None:
    with _computer(tmp_path) as computer:
        first = computer.restrict(
            _field(computer), FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS
        )
        second = first.model_copy(
            update={
                "identifier": new_record_id(START + dt.timedelta(seconds=1)),
                "superseded_record": first.identifier,
                "body": {**first.body, "version": 3},
            }
        )
        # The file of the first version still waits for its stamps, so the second arrives alone.
        computer.scene.world.arrive(second)
        without_the_first = computer.fields.version_counts(second.identifier)
        computer.scene.world.bus.hand_on_waiting([first])
        while_the_first_waits = computer.fields.version_counts(second.identifier)

        computer.scene.world.arrive(first)

        assert (without_the_first, while_the_first_waits) == (False, False)
        assert computer.fields.version_counts(second.identifier)


def test_a_forged_version_that_replaces_itself_counts_for_nothing(tmp_path: Path) -> None:
    with _computer(tmp_path) as computer:
        version = computer.restrict(
            _field(computer), FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS
        )
        forged = version.model_copy(update={"superseded_record": version.identifier})

        computer.scene.world.arrive(forged)

        # No computer of PACHA writes such a record, and a walk without an end would stop every
        # later exchange.
        assert not computer.fields.version_counts(forged.identifier)


def test_annotation_reached_the_arrivals_up_to_its_checkpoint_and_no_later_one(
    tmp_path: Path,
) -> None:
    with _computer(tmp_path) as computer:
        world = computer.scene.world
        world.minutes += 2
        earlier, last, unhandled = (
            arrival(sample_record(), minute)
            for minute in (world.minutes - 1, world.minutes, world.minutes + 1)
        )
        world.history.land(earlier, last)
        world.bus.catch_up()
        world.history.land(unhandled)

        reached = [
            computer.fields.has_reached(each.key, world.history)
            for each in (earlier, last, unhandled)
        ]

        assert reached == [True, True, False]


def test_annotation_reached_no_place_while_a_record_that_landed_late_waits_for_its_replay(
    tmp_path: Path,
) -> None:
    with _computer(tmp_path) as computer:
        world = computer.scene.world
        world.minutes += 2
        late, last = (
            arrival(sample_record(), minute) for minute in (world.minutes - 1, world.minutes)
        )
        world.history.land(last)
        world.bus.catch_up()

        # A full disk may stop Annotation before it clears its rows for the replay, and its
        # checkpoint then stays past a record that it never judged (C52 of D-1079).
        world.history.land(late)
        before_the_replay = computer.fields.has_reached(late.key, world.history)
        world.bus.catch_up()

        assert not before_the_replay
        assert computer.fields.has_reached(late.key, world.history)


def test_annotation_that_handled_no_record_reached_no_arrival(tmp_path: Path) -> None:
    with open_annotation_file(tmp_path):
        first = arrival(sample_record(), 1)

        view = FieldView(OwnerFile.of(tmp_path, Module.ANNOTATION))

        assert not view.has_reached(first.key, History())


def test_the_third_folder_comes_with_editors_can_share_off(tmp_path: Path) -> None:
    # Founding makes the other two folders so, and the third folder keeps restricted answers
    # from every member who may not read them (UC-46 main.4; D-357, D-955).
    cloud = FakeCloudStore(allows_sharing_lock=True)
    with _computer(tmp_path) as computer:
        field = _field(computer)
        mark = computer.restrict(field, FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS)
        computer.scene.world.arrive(mark)

        _maker(computer, cloud, mark.key).make()

        assert cloud.sharing_locked == {_THIRD}


def test_another_computer_makes_no_third_folder(tmp_path: Path) -> None:
    cloud = FakeCloudStore()
    with _computer(tmp_path) as computer:
        field = _field(computer)
        computer.scene.world.arrive(
            computer.restrict(field, FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS)
        )

        _maker(computer, cloud, _OTHER_KEY).make()

        assert _THIRD not in cloud.folders


def test_a_store_that_fails_leaves_the_third_folder_for_the_next_exchange(tmp_path: Path) -> None:
    cloud = FakeCloudStore(unreachable=True)
    with _computer(tmp_path) as computer:
        field = _field(computer)
        mark = computer.restrict(field, FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS)
        computer.scene.world.arrive(mark)

        with pytest.raises(CloudStoreError):
            _maker(computer, cloud, mark.key).make()
        cloud.unreachable = False
        _maker(computer, cloud, mark.key).make()

        assert _THIRD in cloud.folders


def test_a_restarted_subscriber_resumes_from_its_checkpoint_and_makes_no_second_folder(
    tmp_path: Path,
) -> None:
    cloud = FakeCloudStore()
    with _computer(tmp_path) as computer:
        field = _field(computer)
        mark = computer.restrict(field, FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS)
        computer.scene.world.arrive(mark)
        _maker(computer, cloud, mark.key).make()
        checkpoint = SynchronisationSubscriber(computer.own).checkpoint
        cloud.folders.clear()

    with open_own_file(tmp_path) as own:
        restarted = SynchronisationSubscriber(own)
        fields = FieldView(OwnerFile.of(tmp_path, Module.ANNOTATION))
        ThirdFolderMaker(own, fields, cloud, OneKey(mark.key)).make()

        assert restarted.checkpoint == checkpoint
        assert checkpoint is not None
        assert cloud.folders == set()
