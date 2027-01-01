"""Tests of the days that Media's view gives for the stretches whose times cannot be rebuilt.

Each test arranges the register's and Media's rows with ModuleFiles, then reads them through the
view, which opens each file read-only (D-1057). The nights of a stretch stay out of the effort
(D-981).
"""

import datetime as dt
import uuid
from typing import Final

import pytest

from pacha.shared_kernel.dtos import Period
from pacha.shared_kernel.enumerations import VisitAction
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import CardId, DeploymentId, VisitId
from pacha.shared_kernel.values import Interval
from pacha.shared_kernel.views import MediaView
from tests.support.module_files import ModuleFiles
from tests.support.register_scene import (
    CARD,
    DEPLOYMENT,
    OTHER_DEPLOYMENT,
    PLACED,
    PLACEMENT,
    RETRIEVAL,
    RETRIEVED,
    REVISED,
    REVISION,
    arrange_register,
    deployment_row,
    media_view,
    visit_row,
)

# The camera's clock ran two days fast, so each medium's camera time falls on another day than
# its corrected time, and a view that reads the wrong one gives other days.
CLOCK_DAYS_FAST_BY: Final = dt.timedelta(days=2)


def _clock_medium(
    card: CardId,
    number: int,
    timestamp: dt.datetime,
    *,
    unrecoverable: bool = False,
    deployment: DeploymentId = DEPLOYMENT,
) -> dict[str, object]:
    return {
        "card": str(card),
        "deployment": str(deployment),
        "store_path": f"ST07_R1/IMG_{number}.JPG",
        "file_name": f"IMG_{number}.JPG",
        "camera_timestamp": timestamp + CLOCK_DAYS_FAST_BY,
        "timestamp": timestamp,
        "time_confirmed": not unrecoverable,
        "time_unrecoverable": unrecoverable,
    }


def _march_noon(day: int) -> dt.datetime:
    return dt.datetime(2029, 3, day, 12, 0, tzinfo=dt.UTC)


def _card_row(
    card: CardId, taken_out_at: VisitId | None, period: Interval[dt.datetime]
) -> dict[str, object]:
    return {
        "id": str(card),
        "period": period,
        "taken_out_at": None if taken_out_at is None else str(taken_out_at),
    }


# A clock that fell back to 2019 dates the files after its failure (UC-14 E4).
FALLEN: Final = dt.datetime(2019, 1, 1, tzinfo=dt.UTC)


def _arrange_failed_clock(files: ModuleFiles) -> MediaView:
    """Arrange the card of the retrieval, whose clock failed after 21 March and was never set.

    Its last confirmed photo reads 03:00 UTC, so it is of 20 March at the station's UTC-5.
    """
    arrange_register(files)
    files.arrange(Module.MEDIA, "card", _card_row(CARD, RETRIEVAL, Interval(PLACED, RETRIEVED)))
    files.arrange(
        Module.MEDIA,
        "card_medium",
        _clock_medium(CARD, 1, dt.datetime(2029, 3, 21, 3, 0, tzinfo=dt.UTC)),
        _clock_medium(CARD, 2, FALLEN, unrecoverable=True),
    )
    return media_view(files)


def test_a_stretch_of_media_s_rows_is_given_in_the_days_of_the_deployment_s_place(
    module_files: ModuleFiles,
) -> None:
    view = _arrange_failed_clock(module_files)

    found = view.unrecoverable_spans(DEPLOYMENT, None)

    assert found == [Period(start=dt.date(2029, 3, 20), end=dt.date(2029, 4, 12))]


def test_a_period_cuts_a_stretch_and_a_stretch_left_within_one_day_is_none(
    module_files: ModuleFiles,
) -> None:
    view = _arrange_failed_clock(module_files)
    april = dt.datetime(2029, 4, 1, 12, 0, tzinfo=dt.UTC)

    later = view.unrecoverable_spans(DEPLOYMENT, Interval(april, None))
    inside = view.unrecoverable_spans(DEPLOYMENT, Interval(PLACED, april))
    one_day = view.unrecoverable_spans(DEPLOYMENT, Interval(april, april + dt.timedelta(hours=1)))
    outside = view.unrecoverable_spans(
        DEPLOYMENT, Interval(RETRIEVED, RETRIEVED + dt.timedelta(days=9))
    )

    assert later == [Period(start=dt.date(2029, 4, 1), end=dt.date(2029, 4, 12))]
    assert inside == [Period(start=dt.date(2029, 3, 20), end=dt.date(2029, 4, 1))]
    assert (one_day, outside) == ([], [])


def test_a_deployment_without_a_marked_medium_has_no_stretch(module_files: ModuleFiles) -> None:
    module_files.arrange(Module.MEDIA, "card", _card_row(CARD, None, Interval(PLACED, None)))
    module_files.arrange(Module.MEDIA, "card_medium", _clock_medium(CARD, 1, REVISED))

    found = media_view(module_files).unrecoverable_spans(DEPLOYMENT, None)

    assert not found


# A second card of the deployment, beside the card that the retrieval names.
OTHER_CARD: Final = CardId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f600010"))
# Visits that a test adds to the three of the register, and one that a coordinator deleted.
ADDED_VISIT: Final = VisitId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f600011"))
OTHER_DEPLOYMENT_VISIT: Final = VisitId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f600012"))
DELETED_VISIT: Final = VisitId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f600013"))
LATER_VISIT: Final = VisitId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f600014"))
EARLY_APRIL: Final = dt.datetime(2029, 4, 2, 15, 0, tzinfo=dt.UTC)


def test_the_dates_of_a_card_come_from_the_register_and_not_from_the_period_of_its_row(
    module_files: ModuleFiles,
) -> None:
    # The import wrote the period of a deployment of February into the row. A later move of the
    # card, or a corrected visit, leaves that period in place. The revision names the card too,
    # and the visit that the row names wins over it.
    arrange_register(module_files)
    module_files.arrange(
        Module.FIELD_REGISTER,
        "visit",
        visit_row(ADDED_VISIT, VisitAction.REVISION, REVISED, card_taken_out=OTHER_CARD),
    )
    stale = Interval(PLACED - dt.timedelta(days=30), PLACED - dt.timedelta(days=20))
    module_files.arrange(Module.MEDIA, "card", _card_row(OTHER_CARD, RETRIEVAL, stale))
    module_files.arrange(
        Module.MEDIA, "card_medium", _clock_medium(OTHER_CARD, 1, FALLEN, unrecoverable=True)
    )

    found = media_view(module_files).unrecoverable_spans(DEPLOYMENT, None)

    assert found == [Period(start=dt.date(2029, 3, 1), end=dt.date(2029, 4, 12))]


@pytest.mark.parametrize("row_visit", [None, DELETED_VISIT])
def test_a_card_without_its_row_s_visit_ends_at_the_earliest_visit_that_names_it(
    module_files: ModuleFiles, row_visit: VisitId | None
) -> None:
    # The revision of 20 March names no card, while the retrieval and a visit of April name it.
    arrange_register(module_files)
    module_files.arrange(
        Module.FIELD_REGISTER,
        "visit",
        visit_row(ADDED_VISIT, VisitAction.REVISION, EARLY_APRIL, card_taken_out=CARD),
    )
    module_files.arrange(Module.MEDIA, "card", _card_row(CARD, row_visit, Interval(PLACED, None)))
    module_files.arrange(
        Module.MEDIA, "card_medium", _clock_medium(CARD, 1, FALLEN, unrecoverable=True)
    )

    found = media_view(module_files).unrecoverable_spans(DEPLOYMENT, None)

    assert found == [Period(start=dt.date(2029, 3, 1), end=dt.date(2029, 4, 2))]


@pytest.mark.parametrize("row_visit", [None, OTHER_DEPLOYMENT_VISIT])
def test_a_moved_card_that_no_visit_names_ends_at_the_next_visit_after_its_confirmed_time(
    module_files: ModuleFiles, row_visit: VisitId | None
) -> None:
    # A move leaves the row without a visit when the whole card moves, and with a visit of the
    # other deployment when some of its files move. The last confirmed time is 10 March, although
    # the camera wrote 12 March, so the revision of 11 March is the next visit. The revision
    # typed at the very moment of that photo is no later visit. The confirmed file of 2 March
    # and the unconfirmed file of 25 March move that time neither way.
    arrange_register(module_files)
    module_files.arrange(
        Module.FIELD_REGISTER,
        "visit",
        visit_row(ADDED_VISIT, VisitAction.REVISION, _march_noon(10)),
        visit_row(LATER_VISIT, VisitAction.REVISION, _march_noon(11)),
        visit_row(
            OTHER_DEPLOYMENT_VISIT,
            VisitAction.RETRIEVAL,
            EARLY_APRIL,
            card_taken_out=OTHER_CARD,
            deployment=str(OTHER_DEPLOYMENT),
        ),
    )
    module_files.arrange(
        Module.MEDIA, "card", _card_row(OTHER_CARD, row_visit, Interval(PLACED, None))
    )
    confirmed = _march_noon(10)
    unconfirmed = _clock_medium(OTHER_CARD, 3, confirmed + dt.timedelta(days=15))
    module_files.arrange(
        Module.MEDIA,
        "card_medium",
        _clock_medium(OTHER_CARD, 0, _march_noon(2)),
        _clock_medium(OTHER_CARD, 1, confirmed),
        _clock_medium(OTHER_CARD, 2, FALLEN, unrecoverable=True),
        unconfirmed | {"time_confirmed": False},
    )

    found = media_view(module_files).unrecoverable_spans(DEPLOYMENT, None)

    assert found == [Period(start=dt.date(2029, 3, 10), end=dt.date(2029, 3, 11))]


def test_a_moved_card_without_a_confirmed_time_ends_at_the_first_visit_after_the_placement(
    module_files: ModuleFiles,
) -> None:
    # The placement's moment is the deployment's start, so the next visit is the revision.
    arrange_register(module_files)
    module_files.arrange(Module.MEDIA, "card", _card_row(OTHER_CARD, None, Interval(PLACED, None)))
    module_files.arrange(
        Module.MEDIA, "card_medium", _clock_medium(OTHER_CARD, 1, FALLEN, unrecoverable=True)
    )

    found = media_view(module_files).unrecoverable_spans(DEPLOYMENT, None)

    assert found == [Period(start=dt.date(2029, 3, 1), end=dt.date(2029, 3, 20))]


@pytest.mark.parametrize("revision_card", [None, CARD])
def test_a_moved_card_whose_control_photo_reads_before_the_placement_ends_after_it(
    module_files: ModuleFiles, revision_card: CardId | None
) -> None:
    # A placement's moment is typed, and the card's control photo reads five minutes before it.
    # A placement takes no card out, so the revision is the next visit. It ends the stretch also
    # when it names another card, as the retrieval does, since no other visit is left.
    arrange_register(module_files, revision_card=revision_card)
    module_files.arrange(Module.MEDIA, "card", _card_row(OTHER_CARD, None, Interval(PLACED, None)))
    module_files.arrange(
        Module.MEDIA,
        "card_medium",
        _clock_medium(OTHER_CARD, 1, PLACED - dt.timedelta(minutes=5)),
        _clock_medium(OTHER_CARD, 2, FALLEN, unrecoverable=True),
    )

    found = media_view(module_files).unrecoverable_spans(DEPLOYMENT, None)

    assert found == [Period(start=dt.date(2029, 3, 1), end=dt.date(2029, 3, 20))]


# The visits of a deployment, the starting visit of each arranged deployment, the moved card's
# control photo and the day of March on which its stretch ends. A deployment that a move started
# has no placement (I-07 of docs/domain-model/field-register.md).
_REVISION_ROW: Final = (REVISION, VisitAction.REVISION, REVISED)


@pytest.mark.parametrize(
    ("visits", "starting_visits", "control_photo", "last_day"),
    [
        pytest.param(
            [(ADDED_VISIT, VisitAction.RELOCATION, PLACED), _REVISION_ROW],
            {DEPLOYMENT: ADDED_VISIT},
            PLACED - dt.timedelta(minutes=5),
            20,
            id="started-by-a-move-after-the-control-photo",
        ),
        # Only update_deployment parts a move's time from the start that it gives, since a
        # corrected time of the move moves both (row FR7-15 of docs/design/field-register.md).
        pytest.param(
            [
                (ADDED_VISIT, VisitAction.RELOCATION, PLACED + dt.timedelta(minutes=20)),
                _REVISION_ROW,
            ],
            {DEPLOYMENT: ADDED_VISIT},
            None,
            20,
            id="start-set-before-its-move",
        ),
        pytest.param(
            [
                (PLACEMENT, VisitAction.PLACEMENT, PLACED),
                (ADDED_VISIT, VisitAction.RELOCATION, _march_noon(11)),
            ],
            {DEPLOYMENT: None, OTHER_DEPLOYMENT: ADDED_VISIT},
            None,
            11,
            id="ended-by-a-move-typed-by-hand",
        ),
        pytest.param(
            [(ADDED_VISIT, VisitAction.RETRIEVAL, _march_noon(11))],
            {DEPLOYMENT: ADDED_VISIT},
            None,
            11,
            id="starting-move-retyped-as-a-retrieval",
        ),
    ],
)
def test_a_moved_card_passes_by_the_relocation_that_started_its_deployment_and_no_other_visit(
    module_files: ModuleFiles,
    visits: list[tuple[VisitId, VisitAction, dt.datetime]],
    starting_visits: dict[DeploymentId, VisitId | None],
    control_photo: dt.datetime | None,
    last_day: int,
) -> None:
    module_files.arrange(
        Module.FIELD_REGISTER,
        "deployment",
        *(
            deployment_row(id=str(deployment), starting_visit=None if start is None else str(start))
            for deployment, start in starting_visits.items()
        ),
    )
    module_files.arrange(Module.FIELD_REGISTER, "visit", *(visit_row(*visit) for visit in visits))
    module_files.arrange(Module.MEDIA, "card", _card_row(OTHER_CARD, None, Interval(PLACED, None)))
    confirmed = [] if control_photo is None else [_clock_medium(OTHER_CARD, 1, control_photo)]
    module_files.arrange(
        Module.MEDIA,
        "card_medium",
        *confirmed,
        _clock_medium(OTHER_CARD, 2, FALLEN, unrecoverable=True),
    )

    found = media_view(module_files).unrecoverable_spans(DEPLOYMENT, None)

    assert found == [Period(start=dt.date(2029, 3, 1), end=dt.date(2029, 3, last_day))]


@pytest.mark.parametrize(
    ("control_photo", "first_day"),
    [(None, 18), (REVISED - dt.timedelta(minutes=5), 20)],
)
def test_a_moved_card_passes_by_a_revision_that_names_another_card(
    module_files: ModuleFiles, control_photo: dt.datetime | None, first_day: int
) -> None:
    # The revision of 20 March took out CARD, confirmed up to 18 March. The moved card went in at
    # that visit, and the retrieval that took it out names no card. Its control photo, when it
    # has one, reads five minutes before the typed moment of the revision.
    arrange_register(module_files, revision_card=CARD, retrieval_card=None)
    for card, visit in ((CARD, REVISION), (OTHER_CARD, None)):
        module_files.arrange(Module.MEDIA, "card", _card_row(card, visit, Interval(PLACED, None)))
    confirmed = [] if control_photo is None else [_clock_medium(OTHER_CARD, 2, control_photo)]
    module_files.arrange(
        Module.MEDIA,
        "card_medium",
        _clock_medium(CARD, 1, _march_noon(18)),
        *confirmed,
        _clock_medium(OTHER_CARD, 3, FALLEN, unrecoverable=True),
    )

    found = media_view(module_files).unrecoverable_spans(DEPLOYMENT, None)

    assert found == [Period(start=dt.date(2029, 3, first_day), end=dt.date(2029, 4, 12))]


@pytest.mark.parametrize(("row_visit", "named"), [(REVISION, None), (None, OTHER_CARD)])
def test_a_card_s_own_visit_ends_it_although_its_last_confirmed_photo_reads_later(
    module_files: ModuleFiles, row_visit: VisitId | None, named: CardId | None
) -> None:
    # A visit's moment is typed, and the card's last confirmed photo reads five minutes after
    # it. No night lies between them, and the retrieval must not take the card over.
    arrange_register(module_files)
    module_files.arrange(
        Module.FIELD_REGISTER,
        "visit",
        visit_row(ADDED_VISIT, VisitAction.REVISION, REVISED, card_taken_out=named),
    )
    module_files.arrange(
        Module.MEDIA, "card", _card_row(OTHER_CARD, row_visit, Interval(PLACED, None))
    )
    module_files.arrange(
        Module.MEDIA,
        "card_medium",
        _clock_medium(OTHER_CARD, 1, REVISED + dt.timedelta(minutes=5)),
        _clock_medium(OTHER_CARD, 2, FALLEN, unrecoverable=True),
    )

    found = media_view(module_files).unrecoverable_spans(DEPLOYMENT, None)

    assert not found


def test_a_stretch_of_a_moved_card_stays_beside_the_later_stretch_of_the_retrieved_card(
    module_files: ModuleFiles,
) -> None:
    arrange_register(module_files)
    for card, visit in ((OTHER_CARD, None), (CARD, RETRIEVAL)):
        module_files.arrange(Module.MEDIA, "card", _card_row(card, visit, Interval(PLACED, None)))
    module_files.arrange(
        Module.MEDIA,
        "card_medium",
        *(
            _clock_medium(card, number, _march_noon(day), unrecoverable=number == 2)
            for card, days in ((OTHER_CARD, (5, 6, 8)), (CARD, (25, 26, 30)))
            for number, day in enumerate(days, start=1)
        ),
    )

    found = media_view(module_files).unrecoverable_spans(DEPLOYMENT, None)

    assert found == [
        Period(start=dt.date(2029, 3, 5), end=dt.date(2029, 3, 8)),
        Period(start=dt.date(2029, 3, 25), end=dt.date(2029, 3, 30)),
    ]


def test_a_wrapped_folder_is_ordered_by_the_times_that_the_camera_wrote(
    module_files: ModuleFiles,
) -> None:
    # Two names share the counter 0001, so the counter wrapped and the folder goes by camera
    # time (MI16). The first file's clock ran six days slow, so its corrected time is later than
    # the marked file's.
    arrange_register(module_files)
    module_files.arrange(Module.MEDIA, "card", _card_row(CARD, RETRIEVAL, Interval(PLACED, None)))
    module_files.arrange(
        Module.MEDIA,
        "card_medium",
        *(
            _clock_medium(CARD, 1, _march_noon(day), unrecoverable=name == "03050001")
            | {
                "store_path": f"ST07_R1/{name}.JPG",
                "file_name": f"{name}.JPG",
                "camera_timestamp": _march_noon(camera_day),
            }
            for name, camera_day, day in (
                ("03029999", 2, 8),
                ("03050001", 5, 5),
                ("03120001", 12, 12),
            )
        ),
    )

    found = media_view(module_files).unrecoverable_spans(DEPLOYMENT, None)

    assert found == [Period(start=dt.date(2029, 3, 8), end=dt.date(2029, 3, 12))]


def test_a_second_file_of_one_name_shows_no_wrapped_counter(module_files: ModuleFiles) -> None:
    # The import gave the second file of one name a path of its own (MR9). The counter 0001 did not
    # wrap, so the folder goes by its names, and the clock's fall to 1 March reorders no file.
    arrange_register(module_files)
    module_files.arrange(Module.MEDIA, "card", _card_row(CARD, RETRIEVAL, Interval(PLACED, None)))
    module_files.arrange(
        Module.MEDIA,
        "card_medium",
        *(
            _clock_medium(CARD, 1, _march_noon(day), unrecoverable=name == "03050002")
            | {
                "store_path": f"ST07_R1/{stored}.JPG",
                "file_name": f"{name}.JPG",
                "camera_timestamp": _march_noon(camera_day),
            }
            for stored, name, camera_day, day in (
                ("03050001", "03050001", 5, 5),
                ("03050001-9f3a61c0", "03050001", 6, 6),
                ("03050002", "03050002", 1, 1),
                ("03050003", "03050003", 12, 12),
            )
        ),
    )

    found = media_view(module_files).unrecoverable_spans(DEPLOYMENT, None)

    assert found == [Period(start=dt.date(2029, 3, 6), end=dt.date(2029, 3, 12))]


def test_a_card_without_a_mark_bounds_the_next_one_and_another_deployment_s_files_do_not(
    module_files: ModuleFiles,
) -> None:
    # The revision took out the first card, confirmed up to 8 March, and the second one opens
    # with a marked file. Two files of the first card moved to another deployment (UC-14 V3.2).
    # The last file of the second card has a time that no reading confirms, so it closes nothing.
    arrange_register(module_files)
    for card, visit in ((OTHER_CARD, REVISION), (CARD, RETRIEVAL)):
        module_files.arrange(Module.MEDIA, "card", _card_row(card, visit, Interval(PLACED, None)))
    noon = dt.datetime(2029, 3, 8, 12, 0, tzinfo=dt.UTC)
    module_files.arrange(
        Module.MEDIA,
        "card_medium",
        _clock_medium(OTHER_CARD, 1, noon),
        _clock_medium(OTHER_CARD, 2, noon + dt.timedelta(days=7), deployment=OTHER_DEPLOYMENT),
        _clock_medium(OTHER_CARD, 3, FALLEN, unrecoverable=True, deployment=OTHER_DEPLOYMENT),
        _clock_medium(CARD, 1, FALLEN, unrecoverable=True),
        _clock_medium(CARD, 2, noon + dt.timedelta(days=14)) | {"time_confirmed": False},
    )

    found = media_view(module_files).unrecoverable_spans(DEPLOYMENT, None)

    assert found == [Period(start=dt.date(2029, 3, 8), end=dt.date(2029, 4, 12))]
