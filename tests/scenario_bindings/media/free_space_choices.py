"""The steps of UC-41's choices of deployments: what the preview shows and what the freeing does.

The world is Media with the deployments that each flow names, their copies in the fake cloud store
and verified on a fake disk (C12 of D-1066). Annotation's open batches and the dataset versions of
Models and datasets reach Media through its query port, so a fake of that port holds them. The
fake answers only with what needs one of the files that Media asks about, and with the batches of
the coordinator who asks (D-976). The screen leaves a deployment out, so these steps confirm the
deployments that the step keeps and read what the preview gave the screen to decide with.

The flows V1, E1, E2, E3, E4 and E8 run here. E5 waits in uc_41.py, since no part fetches a freed
file again for a run that reads it.
"""

# pylint: disable=duplicate-code  # Every binding reads its steps in the same shape.

import dataclasses
import hashlib
import re
import uuid
from collections.abc import Callable
from typing import Final

from pacha.media.service import MediaService
from pacha.media.tables import CardMediumRow, CardRow, MediaRow, VerifiedCopyRow
from pacha.shared_kernel.dtos import FreeSpacePreview, FreeSpaceResult, KeptFile
from pacha.shared_kernel.enumerations import DeploymentState, FolderKind, KeptReason
from pacha.shared_kernel.identifiers import (
    BatchCode,
    ComputerKeyId,
    DeploymentId,
    MediaId,
    PersonId,
)
from tests.acceptance.steps.scenario import Step
from tests.support.freeing_season import FreedSeason, arrange_season_to_free
from tests.support.media import FakeQueryViews
from tests.support.media_world import KEY, deployment_view
from tests.support.restores import RestoreScene

FLOWS: Final = frozenset({"V1", "E1", "E2", "E3", "E4", "E8"})
"""The flows that these steps run."""

_FILES: Final = 16_412
_SIZE: Final = 2_900_317
"""The size of each file, so that 16,412 files weigh 47.6 GB, the use case's figure."""

_PHOTOS_OF_RIO07: Final = 21_904
_PHOTOS_OF_RIO09: Final = 9_870
_PHOTOS_OF_RIO04: Final = 14_236
_SPOILED_PHOTO: Final = "RIO09_R2_0415.JPG"
_KEPT_PHOTO: Final = "RIO03_R2_0412.JPG"
_KEPT_SIZE: Final = 3_100_000
_GB: Final = 10**9

# E2 states no number of files, so its two deployments stay small. Celia's batch holds 40 sequences
# of RIO07 and Iker's holds 25 others, one file in each.
_FILES_OF_E2: Final = 100
_HER_SEQUENCES: Final = 40
_HIS_SEQUENCES: Final = 25
_HER_BATCH: Final = BatchCode("RIO26-0625-a71f")
_HIS_BATCH: Final = BatchCode("RIO26-0625-b83c")
_IKER: Final = PersonId(uuid.UUID(int=41))
_VERSION: Final = "sierra-2026-v1"
_SPOILED: Final = b"bytes that no import recorded"


@dataclasses.dataclass
class HeldElsewhere(FakeQueryViews):
    """The batches and dataset versions that need some media, as the other modules' views give them.

    Attributes:
        batch_media: Each open batch with the person it is assigned to and the media it needs.
        version_holdings: Each dataset version with the media it references.
        referenced: The files of the last asked media that some version references.
    """

    batch_media: dict[BatchCode, tuple[PersonId, frozenset[MediaId]]] = dataclasses.field(
        default_factory=dict
    )
    version_holdings: dict[str, frozenset[MediaId]] = dataclasses.field(default_factory=dict)
    referenced: int = 0

    def batches_needing_here(
        self, media: frozenset[MediaId], coordinator: PersonId
    ) -> tuple[BatchCode, ...]:
        """Give the coordinator's own batches that need one of the files."""
        return tuple(
            sorted(
                code
                for code, (owner, needed) in self.batch_media.items()
                if owner == coordinator and needed & media
            )
        )

    def versions_referencing(self, media: frozenset[MediaId]) -> tuple[str, ...]:
        """Give the versions that reference one of the files."""
        found = {name: held & media for name, held in self.version_holdings.items()}
        self.referenced = len(frozenset().union(*found.values()))
        return tuple(sorted(name for name, held in found.items() if held))


class FreeSpaceChoices:  # pylint: disable=too-many-instance-attributes  # One scene of the use case.
    """Media with the deployments that a flow names, and what its screens showed."""

    def __init__(self, scene: RestoreScene) -> None:
        """Keep the scene, and give Media the query port that holds batches and versions."""
        self.scene = scene
        self.world = scene.world
        self.held_elsewhere = HeldElsewhere()
        self.world.ports = dataclasses.replace(self.world.ports, queries=self.held_elsewhere)
        self.world.service = MediaService(self.world.own, self.world.ports)
        self.seasons: dict[str, FreedSeason] = {}
        self.previews: dict[str, FreeSpacePreview] = {}
        self.records_before = b""
        self.cloud_before: dict[tuple[MediaId, FolderKind], bytes] = {}
        self.written_before = 0
        self._backed_up = False

    # The arrangement ------------------------------------------------------------------------

    def given(self, step: Step) -> None:
        """Arrange what the step states, or check that an earlier Given arranged it."""
        for pattern, arrange in self._givens():
            if re.search(pattern, step.text) is not None:
                arrange()
                return
        message = f"the binding of UC-41 has no Given for «{step.text}»"
        raise AssertionError(message)

    def _givens(self) -> list[tuple[str, Callable[[], object]]]:
        return [
            (r"holds on her computer the files of the 2025 deployment of RIO03$", self._rio03),
            (
                r"holds on her computer the 16,412 files of the 2025 deployment of RIO03$",
                self._rio03,
            ),
            (
                r"frees the 16,412 files of the 2025 deployment of RIO03, 47\.6 GB$",
                self._kept_scene,
            ),
            # A meeting of tomorrow is why she withdraws, and no state holds it.
            (r"^tomorrow Celia reviews the sequences of RIO03", lambda: None),
            # The next four steps arrange the three deployments that this one names.
            (
                r"holds on her computer the 2025 deployments of RIO03, RIO07 and RIO09$",
                lambda: None,
            ),
            (r"^each of the 16,412 files of RIO03 has a verified backup", self._rio03),
            (r"^RIO07 is Ingested, and none of its 21,904 photos", self._unbacked_rio07),
            (r"^each of the 9,870 photos of RIO09 has a verified backup$", self._rio09),
            (
                rf"^the copy of {re.escape(_SPOILED_PHOTO)} in the cloud store no longer matches",
                self._spoil_rio09,
            ),
            (r"holds on her computer the 2025 deployments of RIO03 and RIO07$", self._two),
            (r"^both deployments are backed up and whole in the cloud store$", self._both_whole),
            (rf"^Celia's own batch {_HER_BATCH}, ", self._her_batch),
            (r"^the open batch of Iker, an annotator, has 25 other sequences", self._his_batch),
            (rf'^"{_VERSION}" references those 16,412 files$', self._version),
            (
                r'^the 14,236 photos of the 2025 deployment of RIO04 have been "sin copia local"',
                self._rio04_gone,
            ),
        ]

    def _season(self, code: str, label: str, files: int, *, backed_up: bool = True) -> FreedSeason:
        """Add a deployment whose files lie here and in the cloud store, verified on the disk."""
        if not self._backed_up:
            self.scene.back_up()
            self._backed_up = True
        season = arrange_season_to_free(
            self.scene,
            label=label,
            files=files,
            size=_SIZE,
            with_gps=0,
            backed_up=backed_up,
        )
        self.seasons[code] = season
        self.world.reads.deployments[season.deployment] = deployment_view().model_copy(
            update={"code": code, "state": DeploymentState.INGESTED}
        )
        return season

    def _rio03(self) -> None:
        if "RIO03" not in self.seasons:
            self._season("RIO03", "RIO03_R1", _FILES)

    def _unbacked_rio07(self) -> None:
        self._season("RIO07", "RIO07_R1", _PHOTOS_OF_RIO07, backed_up=False)

    def _rio09(self) -> None:
        self._season("RIO09", "RIO09_R2", _PHOTOS_OF_RIO09)

    def _spoil_rio09(self) -> None:
        medium = self._rename(self.seasons["RIO09"], _SPOILED_PHOTO)
        self._spoil(self.seasons["RIO09"], medium)

    def _two(self) -> None:
        self._season("RIO03", "RIO03_R1", _FILES_OF_E2)
        self._season("RIO07", "RIO07_R1", _FILES_OF_E2)

    def _both_whole(self) -> None:
        assert set(self.seasons) == {"RIO03", "RIO07"}, "the first Given arranges both"

    def _her_batch(self) -> None:
        media = sorted(self.seasons["RIO07"].media, key=str)
        needed = frozenset(media[:_HER_SEQUENCES])
        self.held_elsewhere.batch_media[_HER_BATCH] = (self.world.coordinator, needed)

    def _his_batch(self) -> None:
        media = sorted(self.seasons["RIO07"].media, key=str)
        needed = frozenset(media[_HER_SEQUENCES : _HER_SEQUENCES + _HIS_SEQUENCES])
        self.held_elsewhere.batch_media[_HIS_BATCH] = (_IKER, needed)

    def _version(self) -> None:
        self.held_elsewhere.version_holdings[_VERSION] = frozenset(self.seasons["RIO03"].media)

    def _rio04_gone(self) -> None:
        season = self._season("RIO04", "RIO04_R1", _PHOTOS_OF_RIO04)
        # Nothing keeps the date a file left this computer, so only its absence is arranged.
        for medium in season.media:
            self.world.store.remove_file(medium)

    def _kept_scene(self) -> None:
        """Arrange RIO03 with one photo of 3.1 MB under the name that the use case gives."""
        season = self._season("RIO03", "RIO03_R2", _FILES)
        medium = self._rename(season, _KEPT_PHOTO)
        with self.world.own.transaction():
            MediaRow.update(size_bytes=_KEPT_SIZE).where(MediaRow.id == str(medium)).execute()

    def _rename(self, season: FreedSeason, file_name: str) -> MediaId:
        """Give one medium of a season a file name, and return it."""
        medium = min(season.media, key=str)
        with self.world.own.transaction():
            CardMediumRow.update(file_name=file_name).where(
                CardMediumRow.id == str(medium)
            ).execute()
        return medium

    def _spoil(self, season: FreedSeason, medium: MediaId) -> None:
        self.world.cloud.restored[medium, season.media[medium]] = _SPOILED

    # The acts -------------------------------------------------------------------------------

    def when(self, step: Step) -> None:
        """Act as the step says, through the service."""
        for pattern, act in self._whens():
            if re.search(pattern, step.text) is not None:
                act()
                return
        message = f"the binding of UC-41 has no When for «{step.text}»"
        raise AssertionError(message)

    def _whens(self) -> list[tuple[str, Callable[[], object]]]:
        three = ("RIO03", "RIO07", "RIO09")
        return [
            (r"^Celia chooses the 2025 deployment of RIO03$", lambda: self._choose("RIO03")),
            # Withdrawing calls no operation, since the screen has removed nothing.
            (r"^Celia withdraws$", lambda: None),
            (
                r"^Celia chooses the 2025 deployments of RIO03, RIO07 and RIO09$",
                lambda: self._choose(*three),
            ),
            (r'^Celia confirms RIO03 alone with "Liberar espacio"$', lambda: self._free("RIO03")),
            (
                r"^Celia asks to free the media of the 2025 deployments of RIO03 and RIO07$",
                lambda: self._choose("RIO03", "RIO07"),
            ),
            (r'^Celia confirms with "Liberar espacio" without RIO07$', lambda: self._free("RIO03")),
            (
                r"^Celia asks to free the media of the 2025 deployment of RIO03$",
                lambda: self._choose("RIO03"),
            ),
            (
                r'^Celia confirms with "Liberar espacio", RIO03 included$',
                lambda: self._free("RIO03"),
            ),
            (
                r"^Celia chooses the 2025 deployments of RIO03 and RIO04$",
                lambda: self._choose("RIO03", "RIO04"),
            ),
            (r'^Celia confirms with "Liberar espacio"$', self._confirm_what_is_here),
            (
                rf"^PACHA reaches photo {re.escape(_KEPT_PHOTO)}, of 3\.1 MB, ",
                self._free_with_a_spoiled_copy,
            ),
        ]

    def _deployments(self, codes: tuple[str, ...]) -> set[DeploymentId]:
        return {self.seasons[code].deployment for code in codes}

    def _choose(self, *codes: str) -> None:
        found = self.world.service.list_free_space_previews(
            self.world.coordinator, ComputerKeyId(KEY), self._deployments(codes)
        )
        by_deployment = {preview.deployment: preview for preview in found}
        self.previews = {code: by_deployment[self.seasons[code].deployment] for code in codes}

    def _free(self, *codes: str) -> None:
        self._remember()
        self.world.service.free_space(
            self.world.coordinator, ComputerKeyId(KEY), self._deployments(codes)
        )

    def _confirm_what_is_here(self) -> None:
        """Confirm the deployments that the preview showed with files here (UC-41 E4.1)."""
        self._free(*(code for code, shown in self.previews.items() if shown.files_here))

    def _free_with_a_spoiled_copy(self) -> None:
        season = self.seasons["RIO03"]
        self._spoil(season, self._named(_KEPT_PHOTO))
        self._free("RIO03")

    def _remember(self) -> None:
        """Keep the rows, the cloud store and the records written, before the removal."""
        self.records_before = self._records()
        self.cloud_before = dict(self.world.cloud.restored)
        self.written_before = len(self.world.outbox.waiting.made)

    def _records(self) -> bytes:
        """Digest the rows of cards, media and verified copies, which freeing never changes."""
        with self.world.own.bound():
            rows = [
                repr(sorted(model.select().dicts(), key=str))
                for model in (CardRow, CardMediumRow, MediaRow, VerifiedCopyRow)
            ]
        return hashlib.sha256("".join(rows).encode()).digest()

    # The claims -----------------------------------------------------------------------------

    def then(self, step: Step) -> bool:
        """Tell whether the step's claim holds, reading through the queries."""
        for pattern, claim in self._thens():
            if re.search(pattern, step.text) is not None:
                return claim()
        message = f"the binding of UC-41 has no Then for «{step.text}»"
        raise AssertionError(message)

    def _thens(self) -> list[tuple[str, Callable[[], bool]]]:
        return [
            (r"^PACHA shows that 47\.6 GB would go$", self._would_go),
            (r"^the files stay on her computer$", lambda: self._all_here("RIO03")),
            (r"^PACHA says that the photos of RIO07 have no verified backup", self._rio07_left_out),
            (
                rf"^PACHA names {re.escape(_SPOILED_PHOTO)} as having no whole copy",
                self._rio09_left_out,
            ),
            (
                r"^PACHA shows the 16,412 files of RIO03 removed from her computer",
                self._rio03_removed_and_kept_records,
            ),
            (
                r"^the 21,904 photos of RIO07 and the 9,870 photos of RIO09 stay",
                lambda: self._all_here("RIO07") and self._all_here("RIO09"),
            ),
            (r"^PACHA warns that her open batch needs the files of RIO07$", self._her_batch_named),
            (r"^PACHA says nothing of the 25 sequences in Iker's batch$", self._his_batch_silent),
            (
                r'^PACHA frees the files of RIO03, which become "sin copia local"$',
                self._rio03_removed,
            ),
            (r"^PACHA keeps the files of RIO07$", lambda: self._all_here("RIO07")),
            (
                r"^Celia's batch, Iker's batch and the files on Iker's computer do not change$",
                self._nothing_changed,
            ),
            (
                rf'^PACHA names "{_VERSION}" as referencing 16,412 of its files$',
                self._version_named,
            ),
            (
                r"^PACHA warns that fetching them again from the cloud store takes time",
                self._warned_of_the_fetch,
            ),
            (
                r"^PACHA does not say that the training could not be repeated$",
                self._every_copy_whole,
            ),
            (
                r'^PACHA frees the 16,412 files, which become "sin copia local"$',
                self._rio03_removed,
            ),
            (
                rf'^"{_VERSION}" and the 16,412 copies in the cloud store do not change$',
                self._version_and_copies_unchanged,
            ),
            (r'^nothing goes to the "Papelera"$', self._nothing_changed),
            (
                r'^PACHA shows that the media of RIO04 are already "sin copia local"',
                self._rio04_left_out,
            ),
            (r'^the 16,412 files of RIO03 become "sin copia local"$', self._rio03_removed),
            (
                r"^the records of RIO04 and its copies in the cloud store do not change$",
                self._nothing_changed,
            ),
            (
                rf"^PACHA keeps {re.escape(_KEPT_PHOTO)} on her computer with that reason$",
                self._kept_with_its_reason,
            ),
            (
                r'^PACHA removes the other 16,411 files, which become "sin copia local"$',
                self._only_the_photo_here,
            ),
            (
                r"^PACHA shows the 16,411 files removed, 47\.6 GB freed less the photo's 3\.1 MB",
                self._result_less_the_photo,
            ),
            (
                r"^the photo's record, its backup and the other 16,411 copies",
                self._nothing_changed,
            ),
        ]

    def _result(self) -> FreeSpaceResult:
        return self.world.service.get_free_space_result(self.world.coordinator, ComputerKeyId(KEY))

    def _held(self, code: str) -> list[MediaId]:
        here = self.world.store.held_among(self.seasons[code].media)
        return [medium for medium in self.seasons[code].media if medium in here]

    def _all_here(self, code: str) -> bool:
        return len(self._held(code)) == len(self.seasons[code].media)

    def _named(self, file_name: str) -> MediaId:
        with self.world.own.bound():
            row = CardMediumRow.get(CardMediumRow.file_name == file_name)
        return MediaId(uuid.UUID(row.id))

    def _would_go(self) -> bool:
        shown = self.previews["RIO03"]
        return shown.files_here == _FILES and round(shown.size_here / _GB, 1) == 47.6

    def _rio07_left_out(self) -> bool:
        shown = self.previews["RIO07"]
        clean = self.previews["RIO03"]
        return (
            len(shown.files_without_verified_backup) == shown.files_here == _PHOTOS_OF_RIO07
            and not shown.files_without_whole_cloud_copy
            and not clean.files_without_verified_backup
            and not clean.files_without_whole_cloud_copy
        )

    def _rio09_left_out(self) -> bool:
        shown = self.previews["RIO09"]
        return (
            shown.files_without_whole_cloud_copy == (_SPOILED_PHOTO,)
            and not shown.files_without_verified_backup
        )

    def _rio03_removed(self) -> bool:
        files = len(self.seasons["RIO03"].media)
        return self._result().removed_files == files and not self._held("RIO03")

    def _rio03_removed_and_kept_records(self) -> bool:
        return (
            self._rio03_removed()
            and self._records() == self.records_before
            and self._result().space_freed == _FILES * _SIZE
        )

    def _her_batch_named(self) -> bool:
        return (
            self.previews["RIO07"].open_batches_here == (_HER_BATCH,)
            and not self.previews["RIO03"].open_batches_here
        )

    def _his_batch_silent(self) -> bool:
        return all(_HIS_BATCH not in shown.open_batches_here for shown in self.previews.values())

    def _nothing_changed(self) -> bool:
        """No row, no record and no copy in the cloud store changed since before the removal."""
        return (
            self._records() == self.records_before
            and len(self.world.outbox.waiting.made) == self.written_before
            and self.world.cloud.restored == self.cloud_before
        )

    def _version_named(self) -> bool:
        shown = self.previews["RIO03"]
        return (
            shown.dataset_versions == (_VERSION,)
            and shown.files_here == self.held_elsewhere.referenced == _FILES
        )

    def _warned_of_the_fetch(self) -> bool:
        """The preview names the version whose files a later read would fetch again."""
        return self.previews["RIO03"].dataset_versions == (_VERSION,)

    def _every_copy_whole(self) -> bool:
        return not self.previews["RIO03"].files_without_whole_cloud_copy

    def _version_and_copies_unchanged(self) -> bool:
        held = self.held_elsewhere.version_holdings[_VERSION]
        return held == frozenset(self.seasons["RIO03"].media) and (
            self.world.cloud.restored == self.cloud_before
        )

    def _rio04_left_out(self) -> bool:
        gone = self.previews["RIO04"]
        kept = self.previews["RIO03"]
        return (gone.files_here, gone.size_here, kept.files_here) == (0, 0, _FILES)

    def _kept_with_its_reason(self) -> bool:
        kept = KeptFile(file_name=_KEPT_PHOTO, reason=KeptReason.CLOUD_COPY_FAILS_FINGERPRINT)
        return self._result().kept_files == (kept,) and self.world.store.holds(
            self._named(_KEPT_PHOTO)
        )

    def _only_the_photo_here(self) -> bool:
        return self._held("RIO03") == [self._named(_KEPT_PHOTO)]

    def _result_less_the_photo(self) -> bool:
        result = self._result()
        total = (_FILES - 1) * _SIZE + _KEPT_SIZE
        return (
            result.removed_files == _FILES - 1
            and round(total / _GB, 1) == 47.6
            and result.space_freed == total - _KEPT_SIZE
            and [kept.file_name for kept in result.kept_files] == [_KEPT_PHOTO]
        )
