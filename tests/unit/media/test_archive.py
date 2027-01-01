"""Unit tests of the rules that an archive import applies to each card folder (UC-14 V9)."""

import datetime as dt
import uuid
from collections.abc import Mapping
from pathlib import PurePosixPath

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.media.archive import (
    card_confirmation,
    mapping_name,
    marks_card_folder,
    photos_in_order,
    select_cards,
    station_of,
)
from pacha.media.domain import FolderNamePattern, ProposedCard
from pacha.media.rules import (
    StationVisits,
    first_visit_of_archive_card,
    name_pattern,
    station_code_of,
    without_copy_prefix,
)
from pacha.shared_kernel.dtos import ArchiveConfirmation, ArchiveSource, CardVisit
from pacha.shared_kernel.enumerations import (
    DeploymentState,
    FilesWithoutTimeChoice,
    VisitAction,
)
from pacha.shared_kernel.identifiers import (
    CameraId,
    DeploymentId,
    OrganisationId,
    StationId,
    VisitId,
)

PATTERN = "{station}_R{revision}"
NO_STATIONS: dict[str, StationId] = {}
"""The stations of an organisation that has no station with the codes a test uses."""
STATION = StationId(uuid.UUID(int=1))
OTHER_STATION = StationId(uuid.UUID(int=2))
DEPLOYMENT = DeploymentId(uuid.UUID(int=3))
CAMERA_B = DeploymentId(uuid.UUID(int=4))
"""A second deployment at the station, in UTC, as a second camera there would have."""
OFFSETS = {DEPLOYMENT: dt.timedelta(hours=-5), CAMERA_B: dt.timedelta(0)}
SERIALS: dict[DeploymentId, str | None] = {DEPLOYMENT: "SN-A", CAMERA_B: "SN-B"}
FIRST_PHOTO = dt.datetime(2025, 3, 1, 10, 0)  # noqa: DTZ001  # A camera writes no zone.
"""10:00 at the camera, 15:00 in UTC at the deployment's offset."""


def _visit(
    number: int,
    moment: dt.datetime,
    action: VisitAction = VisitAction.REVISION,
    deployment: DeploymentId = DEPLOYMENT,
) -> CardVisit:
    return CardVisit(
        visit=VisitId(uuid.UUID(int=100 + number)),
        action=action,
        moment=moment,
        camera=CameraId(uuid.UUID(int=9)),
        deployment=deployment,
        deployment_state=DeploymentState.ACTIVE,
        station="ST03",
    )


def _utc(hour: int, minute: int = 0) -> dt.datetime:
    return dt.datetime(2025, 3, 1, hour, minute, tzinfo=dt.UTC)


def _pick(
    *visits: CardVisit,
    serial: str | None = "SN-A",
    held: frozenset[VisitId] | set[VisitId] = frozenset(),
    serials: Mapping[DeploymentId, str | None] | None = None,
) -> CardVisit | None:
    station = StationVisits(visits, OFFSETS, SERIALS if serials is None else serials)
    return first_visit_of_archive_card(FIRST_PHOTO, serial, station, held)


def _placed_b() -> tuple[CardVisit]:
    """Place camera B at 09:00 in UTC, before the photo's 10:00 at its offset."""
    return (_visit(2, _utc(9), VisitAction.PLACEMENT, deployment=CAMERA_B),)


def _proposed(label: str, key: str = str(DEPLOYMENT)) -> ProposedCard:
    return ProposedCard(
        folder=f"/archive/{label}",
        card_label=label,
        station=STATION,
        visit=_visit(1, _utc(20)),
        key=key,
    )


def _confirmation(**changes: object) -> ArchiveConfirmation:
    fields: dict[str, object] = {
        "source": ArchiveSource(location="this computer", top_folder="/archive"),
        "confirmed_deployments": frozenset({str(DEPLOYMENT)}),
        "survey_choices": (),
        "folder_mappings": (),
        "skipped_folders": frozenset(),
    }
    fields.update(changes)
    return ArchiveConfirmation.model_validate(fields)


class TestNamePattern:
    """The pattern marks the station once and the revision at most once (UC-14 V9.1)."""

    @pytest.mark.parametrize(
        ("pattern", "name", "code"),
        [
            ("{station}_R{revision}", "ST03_R1", "ST03"),
            ("{station}_R{revision}", "ST_03_R12", "ST_03"),
            ("{station}", "ST03", "ST03"),
            ("card-{station}.{revision}", "card-ST03.4", "ST03"),
        ],
    )
    def test_reads_the_station_code(self, pattern: str, name: str, code: str) -> None:
        """A name that follows the pattern gives the code where the pattern marks it."""
        assert station_code_of(name, pattern) == code

    @pytest.mark.parametrize("name", ["ST03_R", "ST03_Rx", "ST03-R1", "XST03_R1 ", "_R1"])
    def test_a_name_off_the_pattern_gives_no_code(self, name: str) -> None:
        """A revision without digits, another separator or an extra character match nothing."""
        assert station_code_of(name, PATTERN) is None

    @pytest.mark.parametrize(
        "pattern",
        [
            "",
            "ST03_R1",
            "{revision}",
            "{station}{station}",
            "{station}_{revision}{revision}",
            "{station}_{x}",
            "{station}}",
        ],
    )
    def test_refuses_a_pattern_that_cannot_give_a_station(self, pattern: str) -> None:
        """No station mark, two marks of one kind or another brace raise ValueError."""
        with pytest.raises(ValueError, match="must mark"):
            name_pattern(pattern)

    def test_a_dot_in_the_pattern_stands_for_itself(self) -> None:
        """Every character outside the marks is literal, so a dot matches only a dot."""
        assert station_code_of("ST03xR1", "{station}.R{revision}") is None
        assert station_code_of("ST03.R1", "{station}.R{revision}") == "ST03"

    def test_every_name_made_by_the_pattern_gives_its_code(self) -> None:
        """For any code without the separator, the name that the pattern writes reads back."""

        # A nested property keeps no instance of the class between mutmut's two pytest runs in
        # one process (tests/unit/architecture/test_property_tests_outside_classes.py, D-1119).
        @given(
            code=st.from_regex(r"[A-Z][A-Z0-9]{0,6}", fullmatch=True),
            revision=st.integers(min_value=0, max_value=999),
        )
        def check(code: str, revision: int) -> None:
            assert station_code_of(f"{code}_R{revision}", PATTERN) == code

        check()  # pylint: disable=no-value-for-parameter  # Hypothesis supplies the cases.


class TestCopyPrefix:
    """A copy inside a storage provider never hides the station (UC-14 V9.2)."""

    @pytest.mark.parametrize(
        ("name", "kept"),
        [
            ("Copia de ST03_R1", "ST03_R1"),
            ("copia ST03_R1", "ST03_R1"),
            ("COPIA_ST03_R1", "ST03_R1"),
            ("ST03_R1", "ST03_R1"),
            ("ST03_R1 copia", "ST03_R1 copia"),
            ("Copiar ST03_R1", "Copiar ST03_R1"),
        ],
    )
    def test_drops_only_a_leading_copy_prefix(self, name: str, kept: str) -> None:
        """Only «copia» or «copia de» at the start, before a separator, goes."""
        assert without_copy_prefix(name) == kept

    def test_a_copied_folder_matches_its_station(self) -> None:
        """«Copia de ST03_R1» reads station ST03."""
        assert station_code_of("Copia de ST03_R1", PATTERN) == "ST03"


class TestStationOf:
    """A mapping wins over the pattern, and names a folder or a station code (MI23)."""

    def test_the_pattern_finds_the_station_by_its_code(self) -> None:
        """ST03_R1 gives the station whose code is ST03."""
        assert station_of("ST03_R1", PATTERN, {}, {"ST03": STATION}.get) == STATION

    def test_a_mapping_of_the_whole_name_wins(self) -> None:
        """She mapped ST03_R1 to another station, and the mapping decides."""
        stations = {"ST03": STATION}.get
        assert station_of("ST03_R1", PATTERN, {"ST03_R1": OTHER_STATION}, stations) == OTHER_STATION

    def test_a_mapping_of_the_whole_name_wins_over_one_of_its_code(self) -> None:
        """She mapped one card apart from the camera's others, so its own mapping decides."""
        mappings = {"CAM22": STATION, "CAM22_R1": OTHER_STATION}
        assert station_of("CAM22_R1", PATTERN, mappings, NO_STATIONS.get) == OTHER_STATION

    def test_a_mapping_of_the_code_covers_every_revision(self) -> None:
        """Mapping CAM22 once matches CAM22_R1 and CAM22_R2 (UC-14 V11)."""
        mappings = {"CAM22": OTHER_STATION}
        for name in ("CAM22_R1", "CAM22_R2", "Copia de CAM22_R2"):
            assert station_of(name, PATTERN, mappings, NO_STATIONS.get) == OTHER_STATION

    def test_a_mapping_of_the_code_wins_over_the_station_with_that_code(self) -> None:
        """She mapped CAM22 to another station than the one the register calls CAM22."""
        stations = {"CAM22": STATION}.get
        assert station_of("CAM22_R1", PATTERN, {"CAM22": OTHER_STATION}, stations) == OTHER_STATION

    def test_a_folder_that_matches_nothing_has_no_station(self) -> None:
        """No mapping, and a code that no station has, give None."""
        assert station_of("ST99_R1", PATTERN, {}, {"ST03": STATION}.get) is None

    @pytest.mark.parametrize(
        "pattern",
        [
            pytest.param(PATTERN, id="a name off the pattern"),
            pytest.param(None, id="no pattern saved yet"),
        ],
    )
    def test_a_name_that_gives_no_code_never_stands_for_a_station(
        self, pattern: str | None
    ) -> None:
        """The folder ST03 gets no station, although the register holds a station ST03.

        Only a code that the pattern reads names a station, so the import page asks the
        coordinator for this folder's station (UC-14 main.1).
        """
        assert station_of("ST03", pattern, {}, {"ST03": STATION}.get) is None

    def test_without_a_pattern_only_mappings_match(self) -> None:
        """Before she saves a pattern, a mapped name still finds its station."""
        assert station_of("ODD_7", None, {"ODD_7": STATION}, NO_STATIONS.get) == STATION


class TestMappingName:
    """A mapping takes the code where the name gives one, and else the whole name (MI23)."""

    @pytest.mark.parametrize(
        ("folder_name", "pattern", "name"),
        [
            pytest.param("CAM22_R1", PATTERN, "CAM22", id="the code that the pattern reads"),
            pytest.param("Copia de CAM22_R1", PATTERN, "CAM22", id="the code in a copy's name"),
            pytest.param("ODD_7", PATTERN, "ODD_7", id="a name off the pattern"),
            pytest.param("CAM22_R1", None, "CAM22_R1", id="no pattern saved yet"),
            pytest.param("Copia de ODD_7", None, "ODD_7", id="a copy's prefix left out"),
        ],
    )
    def test_gives_the_code_or_else_the_whole_name(
        self, folder_name: str, pattern: str | None, name: str
    ) -> None:
        """The camera's later cards share the code, so the code comes first (UC-14 V11)."""
        assert mapping_name(folder_name, pattern) == name


class TestFirstVisitOfArchiveCard:
    """The first visit after the first photo that took a card out, one camera at a time (D-683)."""

    def test_reads_the_photo_at_the_deployment_offset(self) -> None:
        """At UTC-5 the photo of 10:00 is 15:00 in UTC: a visit at 14:59 is too early."""
        early, late = _visit(1, _utc(14, 59)), _visit(2, _utc(15))
        assert _pick(early, late) == late

    def test_a_visit_at_the_photo_time_counts(self) -> None:
        """The boundary: a visit at the moment of the first photo takes the card."""
        visit = _visit(1, _utc(15))
        assert _pick(visit) == visit

    def test_takes_the_earliest_of_the_later_visits(self) -> None:
        """Of two later revisions, the earlier takes the card, whatever their order."""
        first, second = _visit(1, _utc(16)), _visit(2, _utc(18))
        assert _pick(second, first) == first

    def test_a_placement_takes_no_card_out(self) -> None:
        """A placement puts a card in, so the next revision takes the card."""
        placement = _visit(1, _utc(16), VisitAction.PLACEMENT)
        revision = _visit(2, _utc(18))
        assert _pick(placement, revision) == revision

    def test_a_first_visit_that_holds_a_card_gives_no_visit(self) -> None:
        """One visit takes one card, so the card never moves on to the next visit (D-651)."""
        held, free = _visit(1, _utc(16)), _visit(2, _utc(18))
        assert _pick(held, free, held={held.visit}) is None

    def test_no_later_visit_gives_none(self) -> None:
        """A card whose photos follow every visit has no visit yet."""
        assert _pick(_visit(1, _utc(9))) is None

    def test_the_chosen_visit_never_comes_before_the_photo(self) -> None:
        """For any visits, the pick is at or after the photo and no later visit is earlier."""

        # Nested for the reason of the property in TestNamePattern above (D-1119).
        @given(minutes=st.lists(st.integers(min_value=-600, max_value=600), min_size=1, max_size=8))
        def check(minutes: list[int]) -> None:
            visits = [_visit(i, _utc(15) + dt.timedelta(minutes=m)) for i, m in enumerate(minutes)]
            chosen = _pick(*visits)
            later = [v.moment for v in visits if v.moment >= _utc(15)]
            assert (chosen is None) == (not later)
            if chosen is not None:
                assert chosen.moment == min(later)

        check()  # pylint: disable=no-value-for-parameter  # Hypothesis supplies the cases.


class TestTwoCamerasAtOneStation:
    """When two cameras at the station offer a visit, the photo's serial decides (D-683).

    Camera A is in UTC-5, so its visits read the photo of 10:00 as 15:00 in UTC; camera B is in
    UTC, so its visits read the same photo as 10:00.
    """

    @pytest.mark.parametrize(("serial", "camera"), [("SN-A", 0), ("SN-B", 1)])
    def test_the_serial_picks_the_camera(self, serial: str, camera: int) -> None:
        """Revisions at 16:00 and 16:20 in UTC: the serial decides, whatever the times."""
        offers = (_visit(3, _utc(16)), _visit(4, _utc(16, 20), deployment=CAMERA_B))
        chosen = _pick(
            _visit(1, _utc(8), VisitAction.PLACEMENT), *_placed_b(), *offers, serial=serial
        )
        assert chosen == offers[camera]

    @pytest.mark.parametrize("serial", [None, "SN-C"])
    def test_a_serial_that_tells_nothing_gives_no_visit(self, serial: str | None) -> None:
        """No serial, or one of neither camera, leaves the choice to the coordinator."""
        offers = (_visit(3, _utc(16)), _visit(4, _utc(16, 20), deployment=CAMERA_B))
        assert _pick(*offers, serial=serial) is None

    def test_two_cameras_with_one_serial_give_no_visit(self) -> None:
        """Both cameras carry the photo's serial, so the serial tells them apart no more."""
        offers = (_visit(3, _utc(16)), _visit(4, _utc(16, 20), deployment=CAMERA_B))
        twins = {DEPLOYMENT: "SN-A", CAMERA_B: "SN-A"}
        assert _pick(*offers, serial="SN-A", serials=twins) is None

    def test_a_photo_without_a_serial_matches_no_camera_without_one(self) -> None:
        """The register keeps no serial for camera A, and the photo carries none: no match."""
        offers = (_visit(3, _utc(16)), _visit(4, _utc(16, 20), deployment=CAMERA_B))
        assert _pick(*offers, serial=None, serials={DEPLOYMENT: None, CAMERA_B: "SN-B"}) is None

    @pytest.mark.parametrize("serial", [None, "SN-C"])
    def test_a_camera_placed_after_the_photo_offers_nothing(self, serial: str | None) -> None:
        """B came after the photo, so A's revision takes a card whose serial names neither."""
        placement_a, revision_a = _visit(1, _utc(8), VisitAction.PLACEMENT), _visit(3, _utc(16))
        later_b = (
            _visit(2, _utc(17), VisitAction.PLACEMENT, deployment=CAMERA_B),
            _visit(4, _utc(20), deployment=CAMERA_B),
        )
        assert _pick(placement_a, revision_a, *later_b, serial=serial) == revision_a

    @pytest.mark.parametrize(
        "held",
        [frozenset(), frozenset({_visit(3, _utc(16)).visit})],
        ids=["revision A free", "revision A holds a card"],
    )
    def test_the_serial_finds_a_camera_whose_photo_precedes_its_placement(
        self, held: frozenset[VisitId]
    ) -> None:
        """B's photo of 10:00 precedes B's placement at 10:05, yet B's serial gives B's revision.

        The photo proves that B stood at the station (UC-14 E2), so A's revision never takes the
        card, whether A's revision is free or holds A's own card.
        """
        placement_a, revision_a = _visit(1, _utc(8), VisitAction.PLACEMENT), _visit(3, _utc(16))
        placement_b = _visit(2, _utc(10, 5), VisitAction.PLACEMENT, deployment=CAMERA_B)
        revision_b = _visit(4, _utc(16, 30), deployment=CAMERA_B)
        chosen = _pick(placement_a, revision_a, placement_b, revision_b, serial="SN-B", held=held)
        assert chosen == revision_b

    def test_a_camera_back_at_its_station_keeps_the_card_of_its_present_deployment(self) -> None:
        """One camera serves A and, from 17:00, B: A takes the card.

        A and B share the camera's serial, so the serial cannot decide. A had a visit before the
        photo and B had none, so only A counts as present at the station (MI26).
        """
        placement_a, revision_a = _visit(1, _utc(8), VisitAction.PLACEMENT), _visit(3, _utc(16))
        later_b = (
            _visit(2, _utc(17), VisitAction.PLACEMENT, deployment=CAMERA_B),
            _visit(4, _utc(20), deployment=CAMERA_B),
        )
        twins = {DEPLOYMENT: "SN-A", CAMERA_B: "SN-A"}
        assert _pick(placement_a, revision_a, *later_b, serial="SN-A", serials=twins) == revision_a

    def test_the_held_visit_of_the_chosen_camera_gives_no_visit(self) -> None:
        """The serial picks A, whose revision holds a card: B's free revision is not taken."""
        offers = (_visit(3, _utc(16)), _visit(4, _utc(16, 20), deployment=CAMERA_B))
        assert _pick(*offers, serial="SN-A", held={offers[0].visit}) is None


class TestSelectCards:
    """She confirms deployments, skips folders, and imported cards stay hidden (UC-14 V9.3)."""

    def test_keeps_the_cards_of_a_confirmed_deployment(self) -> None:
        """A card of a deployment she did not confirm stays out."""
        kept, other = _proposed("ST03_R1"), _proposed("ST04_R1", key="another")
        assert select_cards([kept, other], _confirmation(), set()) == [kept]

    def test_leaves_out_a_skipped_folder(self) -> None:
        """A folder she skipped stays out, and the next one stays in."""
        skipped, kept = _proposed("ST03_R1"), _proposed("ST03_R2")
        confirmation = _confirmation(skipped_folders=frozenset({skipped.folder}))
        assert select_cards([skipped, kept], confirmation, set()) == [kept]

    def test_leaves_out_a_card_already_imported(self) -> None:
        """An archive imported again hides the cards finished before (UC-14 V10.2)."""
        done, kept = _proposed("ST03_R1"), _proposed("ST03_R2")
        assert select_cards([done, kept], _confirmation(), {"ST03_R1"}) == [kept]


class TestCardConfirmation:
    """An archive card imports as a card alone with the default interval and no answers."""

    def test_carries_the_visit_and_the_default_interval(self) -> None:
        """The card's own visit, 30 seconds, activity detection and nothing left out."""
        card = _proposed("ST03_R1")
        confirmation = card_confirmation(card, dt.timedelta(seconds=30))
        assert confirmation.card_folder == card.folder
        assert confirmation.visit == card.visit.visit
        assert confirmation.grouping_interval == dt.timedelta(seconds=30)
        assert not confirmation.time_lapse
        assert not confirmation.excluded_files
        assert not confirmation.file_placements
        assert not confirmation.arrival_photo_answers
        assert not confirmation.control_photo_times

    def test_keeps_a_file_without_time_with_its_file_system_date(self) -> None:
        """The card copies whole; she decides about such a file after the import (UC-14 E5.2)."""
        confirmation = card_confirmation(_proposed("ST03_R1"), dt.timedelta(seconds=30))
        assert (
            confirmation.files_without_time is FilesWithoutTimeChoice.IMPORT_WITH_FILE_SYSTEM_DATE
        )


class TestCardFolderMark:
    """Only what a camera writes marks a card folder (MI24)."""

    @pytest.mark.parametrize("name", ["DCIM", "dcim", "Dcim"])
    def test_a_dcim_folder_marks_a_card_in_any_case(self, name: str) -> None:
        """A copy may change the case of the camera's DCIM folder, and the folder still counts."""
        assert marks_card_folder(name, is_folder=True)

    @pytest.mark.parametrize("name", ["100MEDIA", "notas", "IMG_0001.JPG"])
    def test_another_folder_marks_nothing(self, name: str) -> None:
        """A folder with any other name, even one named like a photo, is no card's mark."""
        assert not marks_card_folder(name, is_folder=True)


class TestPhotosInOrder:
    """The tree reads one photo per card folder, the first in the camera's numbering."""

    def test_lists_the_photos_by_their_number(self) -> None:
        """IMG_9 comes before IMG_10, and a clip or a text file is no photo."""
        paths = [PurePosixPath(p) for p in ("MOV_0001.MP4", "IMG_10.JPG", "IMG_9.jpg", "a.txt")]
        assert photos_in_order(paths) == [PurePosixPath("IMG_9.jpg"), PurePosixPath("IMG_10.JPG")]

    def test_a_folder_without_photos_has_none(self) -> None:
        """A folder of clips alone holds no photo."""
        assert photos_in_order([PurePosixPath("MOV_0001.MP4")]) == []


class TestFolderNamePattern:
    """A pattern follows from its organisation, so a later one replaces it everywhere."""

    def test_two_patterns_of_one_organisation_share_one_identifier(self) -> None:
        """The second save writes the same row on every computer."""
        organisation = OrganisationId(uuid.UUID(int=7))
        first = FolderNamePattern.create(organisation, PATTERN)
        second = FolderNamePattern.create(organisation, "{station}-{revision}")
        assert first.id == second.id
        assert second.pattern == "{station}-{revision}"

    def test_refuses_a_pattern_without_a_station(self) -> None:
        """A pattern that cannot give a station is never recorded."""
        with pytest.raises(ValueError, match="must mark"):
            FolderNamePattern.create(OrganisationId(uuid.UUID(int=7)), "ST03_R1")
