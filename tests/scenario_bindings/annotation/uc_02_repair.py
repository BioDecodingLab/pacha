"""The steps of UC-02 E1 and E14, where a medium that does not open or is gone leaves a sequence.

The two flows cross Annotation, Media and the Desktop shell. Media's real world runs beside the
Annotation world under the same identifiers (tests/support/media_beside.py): the window's calls
``get_medium``, ``send_sequence_to_repair`` and ``remove_sequence_from_batch`` reach Media's
service, each record that Media writes reaches Annotation's bus and the coordinator's shell, and
the sequence's repair and withdrawal follow from those records as on any computer (D-1056).

Both flows run whole. E14's last step reads a second world of Media, Nora's laptop, which holds the
copies that her take brought and receives Media's records as the cloud store hands them. The
laptop removes an erased file's copy in the same preparation that the core runs after records
arrive (UC-10 V7.2, D-956).
"""

import datetime as dt
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Final

from pacha.shared_kernel.enumerations import (
    AssignmentState,
    FileState,
    MediaKind,
    NoticeKind,
    Role,
)
from pacha.shared_kernel.identifiers import MediaId, SequenceId
from tests.acceptance.steps.scenario import Step
from tests.support.answers import given_value
from tests.support.media_beside import MediaBeside
from tests.support.media_samples import clip
from tests.support.media_world import burst, jpeg, local

if TYPE_CHECKING:
    from collections.abc import Callable

    from pacha.shared_kernel.dtos import MediaFile
    from tests.scenario_bindings.annotation.uc_02 import AnswerWorld

FLOWS: Final = frozenset({"E1", "E14"})
"""The flows of UC-02 that this module's steps run."""
SEQUENCES: Final = {"E1": 40, "E14": 2}
"""The sequences of the batch in each flow: E1 gives 40, and E14 the two of station KUY09."""
_CLIP_NAME: Final = "DCIM/100MEDIA/CLIP_0004.MP4"
_LAST_PHOTO: Final = "DCIM/100MEDIA/IMG_0005.JPG"
_RESTORED_AFTER: Final = dt.timedelta(days=2)


def _card_of_kuy09() -> dict[str, bytes]:
    """Make the card of E14: three photos and a clip seconds apart, then a photo a minute later."""
    files = burst(local(2025, 10, 5, 10, 0), [2, 2])
    files[_CLIP_NAME] = clip("mp4", "mpeg4", tags={"creation_time": "2025-10-05T10:00:06.000000Z"})
    files[_LAST_PHOTO] = jpeg(local(2025, 10, 5, 10, 2))
    return files


class RepairSteps:
    """Performs the steps of UC-02 E1 and E14 over the world of one scenario."""

    def __init__(self, world: "AnswerWorld") -> None:
        """Keep the world whose batch the steps work on.

        Args:
            world: The world of the scenario.
        """
        self._world = world
        self.beside: MediaBeside | None = None
        self.window: dict[MediaId, MediaFile] = {}
        self._media_order: tuple[MediaId, ...] = ()
        self._flow = ""
        self._folder = Path()

    @property
    def _beside(self) -> MediaBeside:
        if self.beside is None:
            message = "the background identifies Nora before any other step"
            raise AssertionError(message)
        return self.beside

    def open_media(
        self, flow: str, folder: Path
    ) -> tuple[tuple[SequenceId, ...], tuple[MediaId, MediaId] | None]:
        """Open Media's world beside Nora's, and name the sequences and media that her batch shares.

        Args:
            flow: The flow of the scenario.
            folder: The scenario's folder.

        Returns:
            The first sequences of the batch and the two media of the first one, or nothing for a
            flow that this module does not run.
        """
        self._flow = flow
        self._folder = folder
        if flow not in FLOWS:
            return (), None
        stack = self._world.stack
        assert stack is not None, "the world opens an exit stack for the flows that cross Media"
        files = _card_of_kuy09() if flow == "E14" else None
        self.beside = MediaBeside.open(self._world.world, folder, stack, files=files)
        beside = self.beside
        if flow == "E1":
            return (beside.sequence_of("IMG_0001.JPG"),), (
                beside.medium_of("IMG_0001.JPG"),
                beside.medium_of("IMG_0002.JPG"),
            )
        names = ("IMG_0001.JPG", "IMG_0002.JPG", "IMG_0003.JPG", "CLIP_0004.MP4", "IMG_0005.JPG")
        self._media_order = tuple(beside.medium_of(name) for name in names)
        return (
            (beside.sequence_of("IMG_0001.JPG"), beside.sequence_of("IMG_0005.JPG")),
            (self._media_order[2], self._media_order[3]),
        )

    def arranged(self) -> None:
        """Make Nora known to Media, and give the fake view the media of E14's sequences."""
        if self.beside is None:
            return
        self.beside.media.people.give(self._world.scene_now.holder, Role.ANNOTATOR)
        if self._flow != "E14":
            return
        scene = self._world.scene_now
        stack = self._world.stack
        assert stack is not None, "the world opens an exit stack for the flows that cross Media"
        laptop = self._beside.open_laptop(
            self._folder,
            stack,
            holder=scene.holder,
            batch=scene.offer.batch,
            sequences=set(scene.offer.sequences),
        )
        # Her take brought the five files, so the erasure has something to remove.
        assert laptop.holds() == set(self._media_order), "the laptop holds the card's files"
        first, second = scene.offer.sequences
        media = self._world.world.media
        media.orders[first] = self._media_order[:4]
        media.orders[second] = self._media_order[4:]
        media.kinds[self._media_order[3]] = MediaKind.CLIP

    # --- Given

    def given(self, step: Step) -> bool:
        """Arrange the Given step of E1 or E14.

        Args:
            step: The step.

        Returns:
            True when this module arranged it; False leaves it to the world.
        """
        if step.flow not in FLOWS:
            return False
        arrange: dict[str, Callable[[Step], None]] = {
            "Nora holds a batch of 40 sequences": lambda _: None,
            'photo 2 of a sequence from station "KUY07" will not open': self._photo_will_not_open,
            'a person photographed at station "KUY09" asks on 1 March to erase the 3 photos of'
            " that person": lambda _: None,
            'coordinator "Alma" sends them to the "Papelera" with the reason "solicitud de la'
            ' persona fotografiada"': self._to_the_papelera,
            'PACHA empties the "Papelera" at once, as for a legal request': self._empty_it,
            "Nora holds the batch that has those photos": lambda _: None,
            'sequence "KUY09_R2-0107" has three photos and a clip, two of them among the erased'
            " photos": lambda _: None,
            'sequence "KUY09_R2-0108" held only the third erased photo': lambda _: None,
        }
        arranged = arrange.get(step.text)
        if arranged is None:
            return False
        arranged(step)
        return True

    def _photo_will_not_open(self, step: Step) -> None:
        del step
        self._beside.break_photo("IMG_0002.JPG")
        facts = self._world.world.reads.facts
        sequence = self._world.scene_now.sequence
        facts[sequence] = replace(facts[sequence], station_code="KUY07")

    def _erased_photos(self) -> tuple[str, ...]:
        return ("IMG_0001.JPG", "IMG_0002.JPG", "IMG_0005.JPG")

    def _to_the_papelera(self, step: Step) -> None:
        del step
        beside = self._beside
        for name in self._erased_photos():
            beside.scene.set_state(
                name, FileState.IN_THE_RECYCLE_BIN, "solicitud de la persona fotografiada"
            )
        beside.carry()

    def _empty_it(self, step: Step) -> None:
        del step
        beside = self._beside
        for name in self._erased_photos():
            beside.scene.set_state(name, FileState.ERASED)
        beside.carry()

    # --- When

    def when(self, step: Step) -> bool:
        """Carry out the When step of E1 or E14.

        Args:
            step: The step.

        Returns:
            True when this module performed it; False leaves it to the world.
        """
        if step.flow not in FLOWS:
            return False
        acts: dict[str, Callable[[], None]] = {
            "Nora opens that sequence": self._open_and_repair,
            "Nora answers the other 39 sequences and ends the batch": self._answer_the_rest,
            "the sequence is repaired two days later": self._repair_later,
            'Nora opens sequence "KUY09_R2-0107"': self._open_and_repair,
            "Nora answers from the photo and the clip": self._answer_from_what_remains,
        }
        act = acts.get(step.text)
        if act is None:
            return False
        act()
        return True

    def _open(self) -> None:
        """Do what the window does: open the next sequence and ask Media for each of its media."""
        scene = self._world.scene_now
        service = self._world.world.service
        shown = service.get_next_sequence(scene.holder, scene.assignment)
        assert shown is not None, "the batch has a sequence for Nora"
        self._world.shown = shown
        self._world.asked = service.list_fields_to_answer(scene.holder, scene.assignment)
        beside = self._beside
        self.window = {
            each.medium: beside.media.service.get_medium(scene.holder, each.medium)
            for each in shown.media
        }

    def _open_and_repair(self) -> None:
        # A medium that has a kind but does not open fails (UC-02 E1.1); a gone medium shows its
        # mark and needs no repair (E14.1).
        self._open()
        scene = self._world.scene_now
        beside = self._beside
        shown = self._world.shown
        assert shown is not None
        if any(file.kind is not None and not file.opens for file in self.window.values()):
            beside.media.service.send_sequence_to_repair(scene.holder, shown.sequence, None)
            beside.carry()
            self._world.shown = self._world.world.service.get_next_sequence(
                scene.holder, scene.assignment
            )

    def _answer_the_rest(self) -> None:
        scene = self._world.scene_now
        service = self._world.world.service
        for sequence in scene.offer.sequences[1:]:
            track = scene.add_track(sequence)
            given = (scene.chose(scene.values[0]), given_value(scene.number, "1"))
            answer = scene.answer_tracks({track: given}, sequence=sequence)
            service.list_rule_violations(scene.holder, sequence, answer)
            scene.record(answer, sequence=sequence)
        self._world.land_what_was_written()
        service.end_batch(scene.holder, scene.assignment)
        self._world.land_what_was_written()

    def _repair_later(self) -> None:
        self._world.world.minutes += int(_RESTORED_AFTER / dt.timedelta(minutes=1))
        self._beside.restore(after=_RESTORED_AFTER)

    def _answer_from_what_remains(self) -> None:
        # She answers from the photo and the clip. The next sequence holds no medium that is left,
        # so the window takes it from her batch (UC-02 E14.2) and asks for the next one again.
        scene = self._world.scene_now
        service = self._world.world.service
        beside = self._beside
        first = scene.sequence
        answer = scene.answer_tracks(
            {scene.track: (scene.chose(scene.values[0]), given_value(scene.number, "1"))}
        )
        service.list_rule_violations(scene.holder, first, answer)
        scene.record(answer)
        self._world.land_what_was_written()
        following = service.get_next_sequence(scene.holder, scene.assignment)
        assert following is not None, "the sequence of KUY09_R2-0108 comes next"
        every_medium_gone = all(
            beside.media.service.get_medium(scene.holder, each.medium).kind is None
            for each in following.media
        )
        assert every_medium_gone, "no medium of the next sequence is left"
        beside.media.service.remove_sequence_from_batch(scene.holder, following.sequence)
        beside.carry()
        self._world.shown = service.get_next_sequence(scene.holder, scene.assignment)

    # --- Then

    def then(self, step: Step) -> bool | None:
        """Read a Then step of E1 or E14.

        Args:
            step: The step.

        Returns:
            Whether it holds, or None when this module does not read the step.
        """
        if step.flow not in FLOWS:
            return None
        reads: dict[str, Callable[[], bool]] = {
            "PACHA fetches the photo again from the cloud store": self._fetched_again,
            "the photo still fails to open": self._still_fails,
            "PACHA sends the sequence to repair and tells Nora and the coordinator": self._sent,
            "PACHA shows the next sequence": self._next_one,
            "the sequence in repair does not count among those left": self._not_counted,
            "the assignment of Nora is Complete": self._complete,
            "the sequence stays in the batch for the next person who takes it": self._stays,
            'PACHA shows its third photo and the clip, and the mark "borrado" in the place of'
            " each erased photo": self._marks_shown,
            "PACHA does not fetch the erased photos again and does not send the sequence to"
            " repair": self._nothing_fetched_or_repaired,
            "Alma receives no repair request": self._no_request,
            "PACHA shows the answer saved": self._answer_saved,
            'sequence "KUY09_R2-0108" leaves the batch of Nora and no longer counts among those'
            " left": self._withdrawn,
            'the records of the 3 photos stay, marked "borrado"': self._records_stay,
            "the laptop of Nora deletes its copies at its next update": self._laptop_deleted,
        }
        read = reads.get(step.text)
        return None if read is None else read()

    def _second(self) -> MediaId:
        return self._beside.medium_of("IMG_0002.JPG")

    def _fetched_again(self) -> bool:
        return self._second() in self._beside.media.cloud.fetched

    def _still_fails(self) -> bool:
        file = self.window[self._second()]
        return file.kind is not None and not file.opens

    def _repair_row(self, sequence: SequenceId) -> list[tuple[object, ...]]:
        return self._world.world.rows(
            "SELECT in_repair FROM sequence_repair WHERE sequence = ?", str(sequence)
        )

    def _sent(self) -> bool:
        beside = self._beside
        told = [n for n in beside.notices() if n.kind is NoticeKind.MEDIUM_MISSING_OR_ALTERED]
        unreadable = beside.scene.row("IMG_0002.JPG").file_state == FileState.UNREADABLE.value
        in_repair = self._repair_row(self._world.scene_now.sequence) == [(1,)]
        return unreadable and in_repair and len(told) == 1

    def _next_one(self) -> bool:
        shown = self._world.shown
        return shown is not None and shown.sequence == self._world.scene_now.offer.sequences[1]

    def _not_counted(self) -> bool:
        scene = self._world.scene_now
        left = self._world.world.service.count_sequences_left(scene.holder, scene.assignment)
        return left == len(scene.offer.sequences) - 1

    def _complete(self) -> bool:
        scene = self._world.scene_now
        summary = self._world.world.service.get_assignment(scene.holder, scene.assignment)
        return summary.state is AssignmentState.COMPLETE

    def _stays(self) -> bool:
        scene = self._world.scene_now
        held = self._world.world.rows(
            "SELECT held FROM batch_membership WHERE batch = ? AND sequence = ?",
            str(scene.offer.batch),
            str(scene.sequence),
        )
        return held == [(1,)] and self._repair_row(scene.sequence) == [(0,)]

    def _marks_shown(self) -> bool:
        beside = self._beside
        gone = [self.window[beside.medium_of(name)] for name in ("IMG_0001.JPG", "IMG_0002.JPG")]
        left = [self.window[medium] for medium in self._media_order[2:4]]
        marked = all(f.kind is None and f.content is None and not f.opens for f in gone)
        shown = all(f.content is not None and f.opens for f in left)
        return marked and shown

    def _nothing_fetched_or_repaired(self) -> bool:
        beside = self._beside
        sequence = self._world.scene_now.sequence
        repairs = [r for r in beside.media.outbox.appended if "act" in r.body]
        return not beside.media.cloud.fetched and not repairs and not self._repair_row(sequence)

    def _no_request(self) -> bool:
        return not self._beside.notices()

    def _answer_saved(self) -> bool:
        scene = self._world.scene_now
        service = self._world.world.service
        saved = service.get_current_answer(scene.holder, scene.sequence)
        left = service.count_sequences_left(scene.holder, scene.assignment)
        return saved is not None and left == 0

    def _withdrawn(self) -> bool:
        scene = self._world.scene_now
        withdrawn = scene.offer.sequences[1]
        held = self._world.world.rows(
            "SELECT held FROM batch_membership WHERE batch = ? AND sequence = ?",
            str(scene.offer.batch),
            str(withdrawn),
        )
        left = self._world.world.service.count_sequences_left(scene.holder, scene.assignment)
        return held == [(0,)] and left == 0

    def _laptop_deleted(self) -> bool:
        # Only the third photo and the clip stay, so the three erased photos are gone.
        laptop = self._beside.laptop
        assert laptop is not None, "the arrangement of E14 opens the laptop"
        return laptop.holds() == set(self._media_order[2:4])

    def _records_stay(self) -> bool:
        beside = self._beside
        states = [beside.scene.row(name).file_state for name in self._erased_photos()]
        return states == [FileState.ERASED.value] * len(states)
