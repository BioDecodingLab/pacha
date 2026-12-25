"""The steps of UC-18 flow E7: a photo of the sequence fails its fingerprint check.

Media runs for real beside Annotation's world, with the shell of the coordinator's computer. The
window asks Media for the photo, and sends the sequence to repair when the file fetched again
still fails, as it does for an annotator (UC-02 E1).
"""

from collections.abc import Callable
from typing import Final

from pacha.shared_kernel.enumerations import FieldState, NoticeKind, Role
from pacha.shared_kernel.identifiers import MediaId
from tests.scenario_bindings.annotation.uc_18_flows import CorrectionScene
from tests.support.media_beside import MediaBeside

_SECOND: Final = "IMG_0002.JPG"
"""The photo that the cloud store holds with other content."""


class DamagedPhotoSteps:
    """One scenario of flow E7, over the correction scene and Media beside it.

    Attributes:
        scene: The correction scene, whose field holds the Final species.
        open_beside: Opens Media's world beside the scene's, with the named coordinator's shell.
        beside: Media's world, once the Given step damaged the photo.
        opens: Whether the photo opened at each time the window asked Media for it.
    """

    def __init__(
        self, scene: CorrectionScene, open_beside: Callable[[CorrectionScene], MediaBeside]
    ) -> None:
        """Keep the correction scene and the way to open Media beside it.

        Args:
            scene: The correction scene.
            open_beside: Opens Media's world beside the scene's.
        """
        self.scene = scene
        self.open_beside = open_beside
        self.beside: MediaBeside | None = None
        self.opens: list[bool] = []

    def given_step(self, text: str) -> Callable[[], None] | None:
        """Give the act that arranges the state of a Given step, or None when none does."""
        steps: dict[str, Callable[[], None]] = {
            '"Nadia" is a coordinator': self._coordinator,
            'photo 2 of a sequence from the station "ST07", whose species is Final, fails its'
            " fingerprint check": self._damage,
        }
        return steps.get(text)

    def when_step(self, text: str) -> Callable[[], None] | None:
        """Give the act of a When step, or None when none does."""
        steps: dict[str, Callable[[], None]] = {
            'the expert "Greta" opens the Final species to correct it': self._open
        }
        return steps.get(text)

    def then_step(self, text: str) -> Callable[[], bool] | None:
        """Give the check of a Then step, or None when none does."""
        steps: dict[str, Callable[[], bool]] = {
            "PACHA fetches photo 2 again, and it still fails": self._still_fails,
            "PACHA saves nothing": self._nothing_saved,
            'PACHA tells "Nadia" to restore the file from the verified backup': self._told,
            "the species stays Final as it was until the file is repaired": self._still_final,
        }
        return steps.get(text)

    def _media(self) -> MediaBeside:
        assert self.beside is not None, "a Given step damaged the photo"
        return self.beside

    def _photo(self) -> MediaId:
        return self._media().medium_of(_SECOND)

    def _coordinator(self) -> None:
        self.scene.person("Nadia", Role.COORDINATOR)

    def _damage(self) -> None:
        self.scene.person("Greta", Role.EXPERT)
        self.scene.final_species()
        self.beside = self.open_beside(self.scene)
        self.beside.media.people.give(self.scene.people["Greta"], Role.EXPERT)
        self.beside.break_photo(_SECOND)

    def _open(self) -> None:
        beside, greta = self._media(), self.scene.people["Greta"]
        file = beside.media.service.get_medium(greta, self._photo())
        self.opens.append(file.opens)
        if file.kind is not None and not file.opens:
            sequence = beside.sequence_of(_SECOND)
            beside.media.service.send_sequence_to_repair(greta, sequence, None)
            beside.carry()

    def _still_fails(self) -> bool:
        media = self._media().media
        again = media.service.get_medium(self.scene.people["Greta"], self._photo())
        return self._photo() in media.cloud.fetched and self.opens == [False] and not again.opens

    def _nothing_saved(self) -> bool:
        return (
            self.scene.outcome_of_author().state is FieldState.FINAL
            and self.scene.answers() == self.scene.before
        )

    def _told(self) -> bool:
        told = [
            notice
            for notice in self._media().notices()
            if notice.kind is NoticeKind.MEDIUM_MISSING_OR_ALTERED
        ]
        return len(told) == 1

    def _still_final(self) -> bool:
        return self.scene.outcome_of_author().state is FieldState.FINAL


__all__ = ["DamagedPhotoSteps"]
