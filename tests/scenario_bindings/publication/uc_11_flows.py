"""The steps of the flows of UC-11 that this binding performs: V4, E1, E2, E3, E4, E5 and E6.

Each flow is a table from the text of a step to the function that performs it, so a flow that a
later task binds adds a table and a line in ``FLOWS`` (C13 of D-1066). A text that a table lacks
fails the scenario by name, which tells the QA agent that the scenario changed. A step that waits
for a task has a row that reports the scenario pending with the task's name, as the two examples
of the retry in E6 do.
"""

import re
import uuid
from collections.abc import Callable, Mapping, Sequence
from contextlib import closing
from dataclasses import dataclass
from typing import Final

import pytest

from pacha.local_api.publication_parts import STAGING_FOLDER
from pacha.publication.errors import PackageFailsValidation
from pacha.publication.staging import KEPT_FOLDER
from pacha.shared_kernel.dtos import ExportScope
from pacha.shared_kernel.enumerations import (
    CaptureMethod,
    ExportLeftOutReason,
    ExportProblemKind,
    ExportPurpose,
    MediaContent,
    PackageMark,
    SamplingDesign,
)
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import SurveyId
from pacha.shared_kernel.own_lock import open_file
from tests.acceptance.steps.scenario import PENDING, Step
from tests.scenario_bindings.publication.uc_11_world import ExportWorld
from tests.support.export_scope import PERSON_TRACK, WEST
from tests.support.publication_season import moment

PASSWORD: Final = "an invented password"  # noqa: S105  # A test value, never a secret.
_KIND = ExportProblemKind

type Action = Callable[[ExportWorld, re.Match[str]], None]
type Reading = Callable[[ExportWorld, re.Match[str]], bool]
type Table[T] = Sequence[tuple[re.Pattern[str], T]]


def _table[T](*rows: tuple[str, T]) -> Table[T]:
    return [(re.compile(text), act) for text, act in rows]


@dataclass(frozen=True)
class Flow:
    """The steps of one flow: the text of each Given, When and Then with what performs it.

    Attributes:
        given: The Given steps, which arrange.
        when: The When steps, which act through the service layer.
        then: The Then steps, which read through queries and hold or not.
    """

    given: Table[Action] = ()
    when: Table[Action] = ()
    then: Table[Reading] = ()


def find[T](table: Table[T], step: Step) -> tuple[re.Match[str], T] | None:
    """Find the row of a table whose text matches a step whole.

    Args:
        table: The rows of one kind of step.
        step: The step.

    Returns:
        The match and what performs the step, or None when no row has the step's text.
    """
    for pattern, act in table:
        if (found := pattern.fullmatch(step.text)) is not None:
            return found, act
    return None


# --- The steps that every flow leaves to the world: the people and the season already exist ------


def _nothing(world: ExportWorld, found: re.Match[str]) -> None:
    del world, found  # The season is arranged when the world opens.


# --- V4: the organisation's default licences ----------------------------------------------------


def _set_licences(world: ExportWorld, found: re.Match[str]) -> None:
    data, media = found["data"], found["media"]
    world.publication.service.set_default_licences(world.coordinator, data, media)
    world.saved = (data, media)


def _licences_saved(world: ExportWorld, found: re.Match[str]) -> bool:
    del found
    kept = world.publication.service.get_default_licences(world.coordinator)
    signed = world.publication.outbox.made[-1]
    return (
        kept.data_licence,
        kept.media_licence,
    ) == world.saved and signed.author == world.coordinator


def _licences_start_exports(world: ExportWorld, found: re.Match[str]) -> bool:
    del found
    kept = world.publication.service.get_default_licences(world.coordinator)
    return (kept.data_licence, kept.media_licence) == world.saved


def _licences_may_change(world: ExportWorld, found: re.Match[str]) -> bool:
    del found
    service = world.publication.service
    other = world.asked(data_licence="CC0", media_licence="CC BY 4.0")
    kept = service.get_default_licences(world.coordinator)
    return (
        service.list_export_problems(world.coordinator, other) == []
        and (
            kept.data_licence,
            kept.media_licence,
        )
        == world.saved
    )


V4_WHEN = _table(
    (
        (
            r"Greta, a coordinator, sets the organisation's default licences: (?P<data>.+) for "
            r"the data and (?P<media>.+) for the media"
        ),
        _set_licences,
    )
)
V4_THEN = _table(
    (r"PACHA shows the default licences saved, signed by Greta", _licences_saved),
    (r"Greta's next export starts with these licences", _licences_start_exports),
    (r"Greta may change them for a single package", _licences_may_change),
)


# --- E1: nothing in the scope reaches the evidence level ----------------------------------------


def _scope_without_final_fields(world: ExportWorld, found: re.Match[str]) -> None:
    del found
    # The west deployment holds the season's silent sequence, whose only field is still open.
    world.scope = ExportScope(surveys=frozenset(), deployments=frozenset({WEST}), period=None)


def _asks_at_final_fields(world: ExportWorld, found: re.Match[str]) -> None:
    del found
    world.asked()


def _nothing_reaches_the_level(world: ExportWorld, found: re.Match[str]) -> bool:
    del found
    assert world.request is not None  # The When step made it.
    return (
        world.publication.service.get_export_preview(world.coordinator, world.request).packages
        == ()
    )


def _no_package_written(world: ExportWorld, found: re.Match[str]) -> bool:
    del found
    return (
        world.publication.service.list_exported_packages(
            world.coordinator, str(world.publication.out)
        )
        == []
    )


def _back_to_the_scope(world: ExportWorld, found: re.Match[str]) -> bool:
    del found
    # The window returns to the scope when the preview holds no package, which the step before
    # read; the return itself keeps no state.
    assert world.request is not None  # The When step made it.
    preview = world.publication.service.get_export_preview(world.coordinator, world.request)
    return not preview.packages


E1_GIVEN = _table(
    (r"the first cards of «Survey 2026» were imported a week ago", _nothing),
    (r"none of its fields is Final yet", _scope_without_final_fields),
)
E1_WHEN = _table(
    (
        r"Greta, a coordinator, asks for a package of «Survey 2026» at Final fields only",
        _asks_at_final_fields,
    ),
)
E1_THEN = _table(
    (
        r"PACHA says that nothing in the scope reaches the evidence level",
        _nothing_reaches_the_level,
    ),
    (r"PACHA writes no package", _no_package_written),
    (r"PACHA takes Greta back to the scope and the evidence level", _back_to_the_scope),
)


# --- E2: the files of media showing people ------------------------------------------------------


def _organisation_allowed_people_files(world: ExportWorld, found: re.Match[str]) -> None:
    del found
    path = world.files.path(Module.SYNCHRONISATION)
    with closing(open_file(path)) as connection:
        connection.execute('UPDATE "organisation" SET "includes_people_media" = 1')
        connection.commit()


def _media_show_people(world: ExportWorld, found: re.Match[str]) -> None:
    # The season holds one medium of the person track, and the scenario holds more of them.
    more = int(found["number"]) - 1
    season = world.season
    for number in range(more):
        medium = uuid.UUID(int=500_000 + number)
        world.files.arrange(
            Module.MEDIA, "media", {"id": medium, "kind": "still", "file_state": "available"}
        )
        world.files.arrange(
            Module.MEDIA,
            "card_medium",
            {
                "id": medium,
                "file_name": f"PERSON_{number:04d}.JPG",
                "capture_method": CaptureMethod.ACTIVITY_DETECTION,
                "timestamp": moment(12, 10 + number % 40),
                "camera_timestamp": moment(12, 10 + number % 40),
                "deployment": season.east,
                "sequence": season.person,
                "store_path": f"cards/PERSON_{number:04d}.JPG",
            },
        )
        world.files.arrange(
            Module.ANNOTATION,
            "bounding_box",
            {"medium": medium, "track": PERSON_TRACK, "observation": uuid.uuid4()},
        )
        world.files.arrange(
            Module.ANNOTATION, "not_public_mark", {"medium": medium, "lifted": False}
        )
    world.notes["people"] = more + 1


def _exports_with_files(world: ExportWorld, found: re.Match[str]) -> None:
    del found
    world.asked(media_content=MediaContent.FILES)


def _chooses_people_files(world: ExportWorld, found: re.Match[str]) -> None:
    del found
    world.asked(media_content=MediaContent.FILES, people_files=True, password=PASSWORD)


def _says_how_many_show_people(world: ExportWorld, found: re.Match[str]) -> bool:
    counted = world.annotation_service.count_media_showing_people(world.coordinator, world.scope)
    return counted == int(found["number"])


def _confirms_people_files(world: ExportWorld, found: re.Match[str]) -> None:
    del found
    assert world.request is not None  # The When steps made it.
    world.publication.service.export_package(world.coordinator, world.request)


def _declines_people_files(world: ExportWorld, found: re.Match[str]) -> None:
    del found
    world.asked(media_content=MediaContent.FILES)


def _locked_and_marked(world: ExportWorld, found: re.Match[str]) -> bool:
    del found
    service = world.publication.service
    assert world.request is not None  # The When steps made it.
    preview = service.get_export_preview(world.coordinator, world.request)
    (package,) = service.list_exported_packages(world.coordinator, str(world.publication.out))
    return (
        preview.package_marks == {PackageMark.INTERNAL_PEOPLE}
        and package.locked
        and package.name.endswith("interno-personas")
    )


def _taken_back_to_the_choices(world: ExportWorld, found: re.Match[str]) -> bool:
    del found
    assert world.request is not None  # The When steps made it.
    preview = world.publication.service.get_export_preview(world.coordinator, world.request)
    left_out = {item.reason: item.count for item in preview.left_out}
    return (
        not preview.package_marks
        and left_out.get(ExportLeftOutReason.MEDIA_SHOWING_PEOPLE) == world.notes["people"]
        and not world.publication.out.exists()
    )


E2_GIVEN = _table(
    (
        (
            r"the organisation allowed, by a coordinator's signed choice, the files of media "
            r"showing people in its packages not for publication"
        ),
        _organisation_allowed_people_files,
    ),
    (r"(?P<number>\d+) media of «Survey 2025» show people", _media_show_people),
)
E2_WHEN = _table(
    (
        (
            r"Greta, a coordinator, exports «Survey 2025» with its media files as a package "
            r"not for publication"
        ),
        _exports_with_files,
    ),
    (
        (
            r"Greta chooses that the files of media showing people go in and gives the "
            r"password that will lock the package"
        ),
        _chooses_people_files,
    ),
    (r"Greta confirms that they go into this internal package", _confirms_people_files),
    (r"Greta declines", _declines_people_files),
)
E2_THEN = _table(
    (r"PACHA says that (?P<number>\d+) of its media show people", _says_how_many_show_people),
    (
        (
            r"PACHA locks the whole package with her password and marks it «interno: personas» "
            r"in its name and its metadata"
        ),
        _locked_and_marked,
    ),
    (
        r"PACHA takes her back to the export's choices, where she can leave those files out",
        _taken_back_to_the_choices,
    ),
)


# --- E3: the package fails the validation -------------------------------------------------------


def _tilt_typed_by_mistake(world: ExportWorld, found: re.Match[str]) -> None:
    world.publication.change(
        Module.FIELD_REGISTER, "deployment", world.season.east, camera_tilt=float(found["degrees"])
    )


def _export(world: ExportWorld) -> None:
    """Export the scenario's request, and keep the refusal that the validation raises."""
    request = world.asked()
    world.failure = None
    try:
        world.publication.service.export_package(world.coordinator, request)
    except PackageFailsValidation as error:
        world.failure = error


def _exports_the_survey(world: ExportWorld, found: re.Match[str]) -> None:
    del found
    _export(world)


def _corrects_the_tilt_and_exports(world: ExportWorld, found: re.Match[str]) -> None:
    del found
    world.publication.change(
        Module.FIELD_REGISTER, "deployment", world.season.east, camera_tilt=10.0
    )
    _export(world)


def _lists_the_tilt_error(world: ExportWorld, found: re.Match[str]) -> bool:
    del found
    assert world.request is not None  # The When step made it.
    listed = world.publication.service.list_export_problems(world.coordinator, world.request)
    return (
        isinstance(world.failure, PackageFailsValidation)
        and [(item.kind, item.file, item.field) for item in listed]
        == [(_KIND.VALIDATION_ERROR, "deployments.csv", "cameraTilt")]
        and "90" in listed[0].message
    )


def _nothing_leaves(world: ExportWorld, found: re.Match[str]) -> bool:
    del found
    return not world.publication.out.exists() or not any(world.publication.out.iterdir())


def _writes_the_package(world: ExportWorld, found: re.Match[str]) -> bool:
    del found
    assert world.request is not None  # The When step made it.
    service = world.publication.service
    (package,) = service.list_exported_packages(world.coordinator, str(world.publication.out))
    return world.failure is None and package.design is SamplingDesign.SIMPLE_RANDOM


E3_GIVEN = _table(
    (
        r"the deployment at CAM06 has a camera tilt of (?P<degrees>\d+) degrees, typed by mistake",
        _tilt_typed_by_mistake,
    ),
)
E3_WHEN = _table(
    (r"Greta, a coordinator, exports «Survey 2025»", _exports_the_survey),
    (
        r"Greta corrects the tilt in the deployment and exports again",
        _corrects_the_tilt_and_exports,
    ),
)
E3_THEN = _table(
    (
        r"PACHA lists the error: the tilt lies outside the \u221290 to 90 that Camtrap DP allows",
        _lists_the_tilt_error,
    ),
    (r"nothing leaves PACHA", _nothing_leaves),
    (r"PACHA writes the package", _writes_the_package),
)


# --- E4: the metadata are incomplete or wrong ---------------------------------------------------


def _carrion_survey_lists_no_contributors(world: ExportWorld, found: re.Match[str]) -> None:
    del found
    survey = uuid.UUID(int=2)
    world.files.arrange(
        Module.FIELD_REGISTER,
        "survey",
        {"id": survey, "name": "Carrion survey 2025", "sampling_design": "simpleRandom"},
    )
    world.notes["carrion"] = survey


def _chooses_a_licence(world: ExportWorld, found: re.Match[str]) -> None:
    world.notes["licence"] = found["licence"]


def _exports_the_carrion_survey(world: ExportWorld, found: re.Match[str]) -> None:
    del found
    survey = world.notes["carrion"]
    assert isinstance(survey, uuid.UUID)  # The Given step made it.
    scope_survey = SurveyId(survey)
    world.scope = ExportScope(
        surveys=frozenset({scope_survey}), deployments=frozenset(), period=None
    )
    world.asked()


def _exports_for_publication(world: ExportWorld, found: re.Match[str]) -> None:
    del found
    world.asked(purpose=ExportPurpose.PUBLICATION, data_licence=str(world.notes["licence"]))


def _names_the_missing_contributors(world: ExportWorld, found: re.Match[str]) -> bool:
    del found
    assert world.request is not None  # The When step made it.
    listed = world.publication.service.list_export_problems(world.coordinator, world.request)
    return [(item.kind, item.field) for item in listed] == [
        (_KIND.METADATA_INCOMPLETE, "contributors")
    ] and "Carrion survey 2025" in listed[0].message


def _names_the_licence(world: ExportWorld, found: re.Match[str]) -> bool:
    assert world.request is not None  # The When step made it.
    listed = world.publication.service.list_export_problems(world.coordinator, world.request)
    return [(item.kind, item.field) for item in listed] == [
        (_KIND.LICENCE_NOT_ACCEPTED, "data licence")
    ] and found["licence"] in listed[0].message


def _taken_back_to_the_export_choices(world: ExportWorld, found: re.Match[str]) -> bool:
    del found
    assert world.request is not None  # The When step made it.
    listed = world.publication.service.list_export_problems(world.coordinator, world.request)
    return bool(listed) and not world.publication.out.exists()


E4_GIVEN = _table(
    (
        r"the carrion survey of 2025 has no contributors listed yet",
        _carrion_survey_lists_no_contributors,
    ),
    (r"Greta chose (?P<licence>.+) as the data licence", _chooses_a_licence),
)
E4_WHEN = _table(
    (r"Greta, a coordinator, exports the carrion survey of 2025", _exports_the_carrion_survey),
    (
        r"Greta, a coordinator, exports «Survey 2025» as a package for publication",
        _exports_for_publication,
    ),
)
E4_THEN = _table(
    (r"PACHA names the missing contributors of that survey", _names_the_missing_contributors),
    (r"PACHA names (?P<licence>.+) as a licence GBIF does not accept", _names_the_licence),
    (r"PACHA takes Greta back to the export's choices", _taken_back_to_the_export_choices),
)


# --- E5: some files are not on this computer ----------------------------------------------------


def _photos_missing(world: ExportWorld, found: re.Match[str]) -> None:
    season = world.season
    missing = int(found["number"])
    for number in range(missing):
        medium = uuid.UUID(int=600_000 + number)
        world.files.arrange(
            Module.MEDIA, "media", {"id": medium, "kind": "still", "file_state": "available"}
        )
        world.files.arrange(
            Module.MEDIA,
            "card_medium",
            {
                "id": medium,
                "file_name": f"CAM07_{number:04d}.JPG",
                "capture_method": CaptureMethod.ACTIVITY_DETECTION,
                "timestamp": moment(14, number % 50),
                "camera_timestamp": moment(14, number % 50),
                "deployment": season.east,
                "sequence": season.genus,
                "store_path": f"cards/CAM07_{number:04d}.JPG",
            },
        )
    world.notes["missing"] = missing


def _exports_with_its_files(world: ExportWorld, found: re.Match[str]) -> None:
    del found
    world.asked(media_content=MediaContent.FILES)


def _references_only(world: ExportWorld, found: re.Match[str]) -> None:
    del found
    world.asked(media_content=MediaContent.REFERENCES_ONLY)


def _keeps_the_choices(world: ExportWorld, found: re.Match[str]) -> None:
    del world, found  # A coordinator who declines leaves the request as it was.


def _names_the_missing_photos(world: ExportWorld, found: re.Match[str]) -> bool:
    lacking = world.media.service.list_media_not_on_this_computer(
        world.media.coordinator, world.scope
    )
    return len(lacking) == int(found["number"]) == world.notes["missing"]


def _references_of_the_missing_photos(world: ExportWorld, found: re.Match[str]) -> bool:
    del found
    assert world.request is not None  # The When step made it.
    preview = world.publication.service.get_export_preview(world.coordinator, world.request)
    (line,) = preview.packages
    missing = world.notes["missing"]
    assert isinstance(missing, int)  # The Given step made it.
    return world.request.media_content is MediaContent.REFERENCES_ONLY and line.media == 5 + missing


def _back_to_the_choices(world: ExportWorld, found: re.Match[str]) -> bool:
    del found
    assert world.request is not None  # The When step made it.
    preview = world.publication.service.get_export_preview(world.coordinator, world.request)
    return world.request.media_content is MediaContent.FILES and bool(preview.packages)


E5_GIVEN = _table(
    (r"Greta, a coordinator, works at a field station without a connection", _nothing),
    (
        (
            r"(?P<number>\d+) photos of CAM07 are not on this computer, and the Drive cannot "
            r"be reached"
        ),
        _photos_missing,
    ),
)
E5_WHEN = _table(
    (r"Greta exports «Survey 2026» with its files", _exports_with_its_files),
    (r"Greta confirms that only their references go in", _references_only),
    (r"Greta declines", _keeps_the_choices),
)
E5_THEN = _table(
    (r"PACHA names the (?P<number>\d+) missing photos", _names_the_missing_photos),
    (
        r"PACHA builds the package with the references of the (?P<number>\d+) photos",
        _references_of_the_missing_photos,
    ),
    (r"PACHA takes her back to the export's choices", _back_to_the_choices),
)


# --- E6: the destination lacks room, or the export stops ----------------------------------------

_GIGABYTE: Final = 1024**3
"""A gigabyte as a drive shows it, the unit that ``no_room_error`` reports (D-593)."""
_RETRY_WAITS: Final = (
    "the retry of a stopped export (UC-11 E6.2) and Follow background work (UC-50 V1)"
)


def _writes_to_the_drive(world: ExportWorld, found: re.Match[str]) -> None:
    world.notes["needed"] = int(found["size"]) * _GIGABYTE
    world.asked(media_content=MediaContent.FILES)


def _drive_has_room_for_less(world: ExportWorld, found: re.Match[str]) -> None:
    needed = world.notes["needed"]
    assert isinstance(needed, int)  # The Given step made it.
    assert world.request is not None  # The Given step made it.
    world.drive.full = True
    world.drive.room = (round(float(found["room"]) * _GIGABYTE), needed)
    world.failure = None
    try:
        world.publication.service.export_package(world.coordinator, world.request)
    except OSError as error:
        world.failure = error


def _the_retry_waits(world: ExportWorld, found: re.Match[str]) -> None:
    del world, found
    pytest.skip(f"{PENDING} UC-11 flow E6 waits for {_RETRY_WAITS}")


def _says_how_much_room_the_drive_has(world: ExportWorld, found: re.Match[str]) -> bool:
    assert world.request is not None  # The Given step made it.
    listed = world.publication.service.list_export_problems(world.coordinator, world.request)
    return (
        isinstance(world.failure, OSError)
        and [item.kind for item in listed] == [_KIND.DESTINATION_LACKS_ROOM]
        and f"{found['room']} GB free" in listed[0].message
    )


def _leaves_nothing_on_the_drive(world: ExportWorld, found: re.Match[str]) -> bool:
    # The fake drive raises before it records a name, so this step holds by construction. The
    # rule of the real folder is proven by ``test_a_destination_without_room_gets_nothing``
    # (UC-11 E6).
    del found
    return not world.drive.written and not world.drive.locked


def _another_drive_can_take_the_package(world: ExportWorld, found: re.Match[str]) -> bool:
    del found
    assert world.request is not None  # The Given step made it.
    other = world.request.model_copy(update={"destination": str(world.publication.out / "other")})
    kept = world.files.folder / STAGING_FOLDER / KEPT_FOLDER
    problems = world.publication.service.list_export_problems(world.coordinator, other)
    # The finished files wait on this computer, and a request for another drive meets no problem.
    return kept.is_dir() and any(kept.iterdir()) and problems == []


E6_GIVEN = _table(
    (
        (
            r"Greta, a coordinator, writes the package of «Survey 2025» with its files, about "
            r"(?P<size>\d+) GB, to the USB drive E:"
        ),
        _writes_to_the_drive,
    ),
)
E6_WHEN = _table(
    (r"the drive has (?P<room>\d+\.\d) GB free", _drive_has_room_for_less),
    (r"the export stops halfway", _the_retry_waits),
    (
        r"the export stops halfway and a station becomes protected before the retry",
        _the_retry_waits,
    ),
)
E6_THEN = _table(
    (r"PACHA says that the drive has (?P<room>\d+\.\d) GB free", _says_how_much_room_the_drive_has),
    (r"PACHA leaves nothing on E:", _leaves_nothing_on_the_drive),
    (r"Greta can write the package to another drive", _another_drive_can_take_the_package),
)


FLOWS: Final[Mapping[str, Flow]] = {
    "V4": Flow(when=V4_WHEN, then=V4_THEN),
    "E1": Flow(given=E1_GIVEN, when=E1_WHEN, then=E1_THEN),
    "E2": Flow(given=E2_GIVEN, when=E2_WHEN, then=E2_THEN),
    "E3": Flow(given=E3_GIVEN, when=E3_WHEN, then=E3_THEN),
    "E4": Flow(given=E4_GIVEN, when=E4_WHEN, then=E4_THEN),
    "E5": Flow(given=E5_GIVEN, when=E5_WHEN, then=E5_THEN),
    "E6": Flow(given=E6_GIVEN, when=E6_WHEN, then=E6_THEN),
}
"""The flows that this binding performs, by the flow of the scenario's tag."""
