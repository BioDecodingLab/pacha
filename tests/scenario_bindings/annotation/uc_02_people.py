"""The steps of UC-02 V8: photos that show people stay out of every package for publication.

The flow follows photos from Nora's answer to the packages of the coordinators, so its world is the
one of UC-11, where Media, Annotation and Publication share one data folder (uc_11_world.py). The
scenario names three pairs of photos: the two technicians of Nora's organisation, the two of Upland
Trust and the tree stump. Each pair gets a folder of its own, since each export reads a whole
season. A Then step only reads, so the When step before it writes the package that it reads.
"""

import uuid
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final

from pacha.media.reactions import CameraSetupHandler
from pacha.shared_kernel.dtos import PeopleInSequence
from pacha.shared_kernel.enumerations import ExportPurpose, TrackKind
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import MediaId, TrackId
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.views import AnswerView, OwnerFile
from tests.acceptance.steps.scenario import Step
from tests.scenario_bindings.annotation.uc_02_changes import perform
from tests.scenario_bindings.publication.season_photos import (
    SeasonPhotos,
    detect_person,
    files_in,
    import_photos,
    land,
    take_photos,
    write_package,
)
from tests.scenario_bindings.publication.uc_11_world import ExportWorld
from tests.support.answers import AnswerScene, given_value

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.scenario_bindings.annotation.uc_02 import AnswerWorld

FLOW: Final = "V8"
"""The flow that these steps belong to."""
_PASSWORD: Final = "an invented password"  # noqa: S105  # A test value, never a secret.


@dataclass
class _Desk:
    """One organisation's computer, with one pair of photos and the annotator who answers it."""

    export: ExportWorld
    photos: SeasonPhotos
    scene: AnswerScene

    def people(self) -> PeopleInSequence:
        """Ask how many people the sequence shows and which of its photos are not public."""
        return self.scene.world.service.get_people_in_sequence(
            self.scene.holder, self.scene.sequence
        )

    def add_person(self, *media: MediaId) -> TrackId:
        """Draw one more person on the sequence, with a box on each of the given photos."""
        track = self.scene.add_track(kind=TrackKind.PERSON.value)
        with self.scene.world.own.transaction() as connection:
            connection.executemany(
                "INSERT INTO bounding_box (id, box, kind, score, instant, medium, observation,"
                " track) VALUES (?, '[0.5,0.1,0.2,0.2]', 'drawn', NULL, NULL, ?, ?, ?)",
                [
                    (str(uuid.uuid4()), str(medium), str(uuid.uuid4()), str(track))
                    for medium in media
                ],
            )
        return track

    def answer_people(self, *tracks: TrackId, setup: bool = False) -> None:
        """Save and land the annotator's answer that each track shows a person."""
        scene = self.scene
        given = (scene.chose(scene.person), given_value(scene.number, str(len(tracks))))
        answer = scene.answer_tracks(dict.fromkeys(tracks, given)).model_copy(
            update={"marked_camera_setup": setup}
        )
        broken = scene.world.service.list_rule_violations(scene.holder, scene.sequence, answer)
        assert not broken, broken
        scene.record(answer)
        land(scene)

    def tell_media(self) -> None:
        """Let Media hear every arrival, and read through Annotation's view what it changed."""
        world = self.export
        answers = AnswerView(OwnerFile.of(world.files.folder, Module.ANNOTATION))
        handler = CameraSetupHandler(world.media.own, answers)
        with world.media.own.transaction(), world.media.own.bound():
            for item in self.scene.world.history.arrivals.values():
                handler.handle(item.record, item.key)

    def carries(self, package: Path | None, password: str | None = None) -> set[bool]:
        """Tell for each photo whether a package holds its file, as the set of the answers."""
        assert package is not None, "the When step wrote the package"
        carried = files_in(package, password)
        return {carried[medium] for medium in self.photos.media}


class PeopleSteps:  # pylint: disable=too-many-instance-attributes  # One per pair and package.
    """Performs the steps of V8, each pair of photos in a world of its own."""

    def __init__(self, world: "AnswerWorld") -> None:
        """Keep the world of the scenario, whose folder and stack hold the worlds of this flow.

        Args:
            world: The world of the scenario.
        """
        self._world = world
        self._desks: dict[str, _Desk] = {}
        self._public: Path | None = None
        self._with_people: Path | None = None
        self._without_people: Path | None = None
        self._upland: Path | None = None

    def given(self, step: Step) -> bool:
        """Arrange a pair of photos or the organisation's choice.

        Args:
            step: The step.

        Returns:
            True when this module arranged it; False leaves it to the world.
        """
        if step.flow != FLOW:
            return False
        arrange: dict[str, Callable[[], None]] = {
            "a sequence shows two technicians opening the camera": lambda: self._open("alma"),
            'the detector proposes two tracks as "person"': self._detect_two,
            "the organisation chose once to include media showing people": self._allow_people,
            'a second organisation, "Upland Trust", never chose to include media showing people': (
                lambda: self._open("upland")
            ),
            "a sequence of Upland Trust shows two technicians, marked not public": lambda: (
                detect_person(self._desks["upland"].scene)
            ),
            'the detector proposed a person on 2 photos of a tree stump at station "KUY06", in the'
            ' survey "Census 2025"': self._detect_the_stump,
        }
        return perform(arrange, step.text)

    def when(self, step: Step) -> bool:
        """Carry out what Nora, an annotator or a coordinator does.

        Args:
            step: The step.

        Returns:
            True when this module performed it; False leaves it to the world.
        """
        if step.flow != FLOW:
            return False
        acts: dict[str, Callable[[], None]] = {
            "Nora accepts the two tracks and marks camera setup": self._accept_and_mark,
            'coordinator "Alma" makes an internal package and includes the media showing people': (
                self._include_people
            ),
            "Alma makes another internal package without including them": self._leave_people_out,
            "a coordinator of Upland Trust makes an internal package": self._export_upland,
            'coordinator "Alma" lifts the not-public mark of those 2 photos with a signature': (
                self._lift
            ),
            'an annotator later answers "person" on one of those 2 photos': self._answer_one,
        }
        return perform(acts, step.text)

    def then(self, step: Step) -> bool | None:
        """Tell whether a Then step of V8 holds, reading the state only.

        Args:
            step: The step.

        Returns:
            Whether it holds, or None when this module does not read the step.
        """
        if step.flow != FLOW:
            return None
        checks: dict[str, Callable[[], bool]] = {
            "PACHA counts 2 people from their tracks": lambda: (
                self._desks["alma"].people().people_count == 2  # The step's own.
            ),
            "PACHA saves the answer and marks the media not public": self._saved_and_marked,
            "PACHA later offers the media to the coordinator as control photos for the clock": (
                self._offered_as_control_photos
            ),
            "no package meant for publication carries these photos": lambda: (
                self._desks["alma"].carries(self._public) == {False}
            ),
            "the internal package carries the photos of the two technicians": lambda: (
                self._desks["alma"].carries(self._with_people, _PASSWORD) == {True}
            ),
            'PACHA locks that package with a password and marks it "interno: personas"': (
                self._locked_and_marked
            ),
            "that package does not carry the photos of the two technicians": lambda: (
                self._desks["alma"].carries(self._without_people) == {False}
            ),
            "the package does not carry those photos, and PACHA offers no choice to include"
            " them": self._no_choice_at_upland,
            "the lift holds against that proposal": self._lift_holds,
            "only a later answer or proposal that holds a person or a vehicle sets the mark on"
            " those photos again": self._lift_holds,
            "PACHA sets the not-public mark on that photo again": lambda: (
                set(self._desks["stump"].people().media_not_public)
                == {self._desks["stump"].photos.media[0]}
            ),
        }
        check = checks.get(step.text)
        return None if check is None else check()

    def snapshot(self) -> bytes:
        """Digest the worlds that this flow opened; empty in any other flow."""
        return b"".join(desk.export.snapshot() for desk in self._desks.values())

    def _open(self, name: str) -> None:
        folder, stack = self._world.folder, self._world.stack
        assert folder is not None, "the world opens in a folder of the scenario's own"
        assert stack is not None, "the world opens in a folder of the scenario's own"
        export = stack.enter_context(ExportWorld.open(folder / name))
        photos = import_photos(export)
        self._desks[name] = _Desk(export, photos, take_photos(export, photos))

    def _detect_two(self) -> None:
        desk = self._desks["alma"]
        desk.add_person(*desk.photos.media)
        detect_person(desk.scene)

    def _accept_and_mark(self) -> None:
        desk = self._desks["alma"]
        listed = desk.scene.world.service.list_tracks(desk.scene.holder, desk.scene.sequence)
        assert {each.observation_type for each in listed} == {TrackKind.PERSON}
        desk.answer_people(*(each.track for each in listed), setup=True)
        desk.tell_media()
        self._public = write_package(desk.export, "publication", purpose=ExportPurpose.PUBLICATION)

    def _saved_and_marked(self) -> bool:
        desk = self._desks["alma"]
        scene = desk.scene
        saved = scene.world.service.get_current_answer(scene.holder, scene.sequence)
        # The detector's proposal marked the photos before, so the marks of her answer count here.
        by_her = scene.world.rows(
            "SELECT DISTINCT m.medium FROM not_public_mark m JOIN answer a ON a.id = m.set_by"
            " WHERE m.lifted = 0 AND a.classified_by = ?",
            str(scene.holder),
        )
        return (
            saved is not None
            and saved.marked_camera_setup
            and len(saved.track_answers) == desk.people().people_count
            and {medium for (medium,) in by_her} == {str(each) for each in desk.photos.media}
        )

    def _offered_as_control_photos(self) -> bool:
        desk = self._desks["alma"]
        media = desk.export.media
        check = media.service.get_clock_check(media.coordinator, desk.photos.card)
        offered = {str(each.control_photo) for each in check.control_photo_offers}
        return offered == {str(medium) for medium in desk.photos.media}

    def _allow_people(self) -> None:
        path = self._desks["alma"].export.files.path(Module.SYNCHRONISATION)
        with closing(open_file(path)) as connection:
            connection.execute("UPDATE organisation SET includes_people_media = 1")
            connection.commit()

    def _include_people(self) -> None:
        self._with_people = write_package(
            self._desks["alma"].export, "with-people", people_files=True, password=_PASSWORD
        )

    def _locked_and_marked(self) -> bool:
        assert self._with_people is not None, "the When step wrote the package"
        world = self._desks["alma"].export
        (package,) = world.publication.service.list_exported_packages(
            world.coordinator, str(self._with_people.parent)
        )
        return package.locked and package.name.endswith("interno-personas")

    def _leave_people_out(self) -> None:
        self._without_people = write_package(self._desks["alma"].export, "without-people")

    def _export_upland(self) -> None:
        self._upland = write_package(self._desks["upland"].export, "internal")

    def _no_choice_at_upland(self) -> bool:
        desk = self._desks["upland"]
        request = desk.export.request
        assert request is not None, "the When step made the request"
        asked = request.model_copy(update={"people_files": True, "password": _PASSWORD})
        problems = desk.export.publication.service.list_export_problems(
            desk.export.coordinator, asked
        )
        return desk.carries(self._upland) == {False} and [each.field for each in problems] == [
            "people files"
        ]

    def _detect_the_stump(self) -> None:
        self._open("stump")
        detect_person(self._desks["stump"].scene)

    def _lift(self) -> None:
        desk = self._desks["stump"]
        for medium in desk.photos.media:
            desk.scene.world.service.lift_not_public_mark(desk.export.coordinator, medium)
        land(desk.scene)

    def _lift_holds(self) -> bool:
        desk = self._desks["stump"]
        world = desk.scene.world
        marks = world.rows("SELECT medium, lifted, lifted_by FROM not_public_mark ORDER BY medium")
        signed = [row for row in marks if str(row[0]) in {str(each) for each in desk.photos.media}]
        proposed = world.rows("SELECT COUNT(*) FROM proposal")
        return (
            [row[1:] for row in signed] == [(1, str(desk.export.coordinator))] * 2
            and not desk.people().media_not_public
            and proposed == [(1,)]
        )

    def _answer_one(self) -> None:
        desk = self._desks["stump"]
        desk.answer_people(desk.add_person(desk.photos.media[0]))


__all__ = ["FLOW", "PeopleSteps"]
