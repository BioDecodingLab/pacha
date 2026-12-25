"""Tests of which media files leave in a package, and of their copy without tags (UC-11 main.4)."""

import dataclasses
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.publication.gps import holds_gps
from pacha.publication.package import (
    FilePlan,
    OrganisationChoices,
    Withheld,
    plan_files,
    stage_files,
)
from pacha.publication.rows import DeploymentRow, MediumRow, PackageSources
from pacha.shared_kernel.dtos import ExportRequest
from pacha.shared_kernel.enumerations import ExportPurpose, FileState, MediaContent, MediaKind
from tests.support import media_samples as samples
from tests.support.package_sources import deployment, medium, request, sources

INTERNAL = request()
PUBLICATION = request(purpose=ExportPurpose.PUBLICATION)
PEOPLE = request(people_files=True, password="invented-password")  # noqa: S106  # A made-up value.
ALLOWED = OrganisationChoices(people_media=True, clip_sound=True)
NOTHING_ALLOWED = OrganisationChoices()


def _answered(**changes: Any) -> MediumRow:  # noqa: ANN401  # Each field of the row has its own type.
    """Make a medium that a person answered, whose file every rule lets leave."""
    return dataclasses.replace(medium(), answered=True, **changes)


def _protected_deployment() -> DeploymentRow:
    base = deployment()
    return dataclasses.replace(
        base, station=dataclasses.replace(base.station, protected=True, random_code="X7Q2")
    )


def _plan(
    row: MediumRow,
    asked: ExportRequest,
    choices: OrganisationChoices = NOTHING_ALLOWED,
    package: tuple[DeploymentRow, ...] | None = None,
) -> FilePlan:
    return plan_files(sources(package, (row,)), asked, choices)


def _reason(row: MediumRow, asked: ExportRequest, **choices: bool) -> Withheld | None:
    plan = _plan(row, asked, OrganisationChoices(**choices))
    return plan.withheld.get(row.id)


def test_a_still_that_a_person_answered_leaves_every_kind_of_package() -> None:
    row = _answered()

    assert _plan(row, PUBLICATION).leaving == {row.id}
    assert _plan(row, INTERNAL).leaving == {row.id}


def test_a_request_for_references_only_takes_no_file_and_names_no_reason() -> None:
    plan = _plan(
        _answered(marked_not_public=True), request(media_content=MediaContent.REFERENCES_ONLY)
    )

    assert plan == FilePlan(frozenset(), {}, public=False)


@pytest.mark.parametrize(
    ("asked", "choices", "reason"),
    [
        (request(), {}, Withheld.PERSON_OR_VEHICLE),
        (INTERNAL, {"people_media": True}, Withheld.PERSON_OR_VEHICLE),
        (
            request(purpose=ExportPurpose.PUBLICATION, people_files=True),
            {"people_media": True},
            Withheld.PERSON_OR_VEHICLE,
        ),
        (PEOPLE, {}, Withheld.PERSON_OR_VEHICLE),
        (PEOPLE, {"people_media": True}, None),
    ],
    ids=[
        "no choice",
        "organisation allows but she did not choose them",
        "publication never takes them",
        "she chose them but the organisation does not allow them",
        "internal, chosen and allowed",
    ],
)
def test_the_file_of_a_medium_showing_people_leaves_only_a_chosen_and_allowed_internal_package(
    asked: ExportRequest, choices: dict[str, bool], reason: Withheld | None
) -> None:
    assert _reason(_answered(marked_not_public=True), asked, **choices) is reason


def test_a_publication_keeps_out_the_files_of_a_protected_station_but_an_internal_one_not() -> None:
    row = _answered()
    package = (_protected_deployment(),)

    assert _plan(row, PUBLICATION, package=package).withheld == {row.id: Withheld.PROTECTED_STATION}
    assert _plan(row, INTERNAL, package=package).leaving == {row.id}


def test_a_publication_keeps_out_the_files_of_a_sequence_that_no_person_answered() -> None:
    row = dataclasses.replace(medium(), answered=False)

    assert _plan(row, PUBLICATION).withheld == {row.id: Withheld.NO_PERSON_ANSWER}
    assert _plan(row, INTERNAL).leaving == {row.id}


@pytest.mark.parametrize(
    ("asked", "choices", "silenced"),
    [
        (PUBLICATION, {}, True),
        (PUBLICATION, {"clip_sound": True}, False),
        (request(), {}, False),
    ],
    ids=["publication, sound not allowed", "publication, sound allowed", "internal"],
)
def test_a_clip_leaves_without_its_sound_only_in_a_publication_that_may_not_carry_it(
    asked: ExportRequest, choices: dict[str, bool], *, silenced: bool
) -> None:
    clip = _answered(kind=MediaKind.CLIP)

    plan = plan_files(sources(None, (clip,)), asked, OrganisationChoices(**choices))

    assert plan.leaving == {clip.id}
    assert plan.silenced == ({clip.id} if silenced else set())


@given(st.lists(st.tuples(st.sampled_from(MediaKind), st.booleans(), st.booleans()), max_size=6))
def test_a_publication_without_the_choice_silences_each_clip_that_leaves_and_nothing_else(
    drawn: list[tuple[MediaKind, bool, bool]],
) -> None:
    media = tuple(
        dataclasses.replace(medium(number), kind=kind, answered=answered, marked_not_public=marked)
        for number, (kind, answered, marked) in enumerate(drawn)
    )

    plan = plan_files(sources(None, media), PUBLICATION, OrganisationChoices())

    clips = {item.id for item in media if item.kind is MediaKind.CLIP}
    assert plan.silenced == plan.leaving & clips


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"file_name": "IMG_0001.JPG"}, None),
        ({"file_name": "IMG_0001.jpeg"}, None),
        ({"file_name": "IMG_0001.HEIC"}, None),
        ({"file_name": "IMG_0001.heif"}, None),
        ({"file_name": "IMG_0001.PNG"}, Withheld.CARRIES_GPS),
        ({"file_name": "IMG_0001.tif"}, Withheld.CARRIES_GPS),
        ({"file_name": "CLIP_0001.MP4", "kind": MediaKind.CLIP}, None),
        ({"file_name": "CLIP_0001.AVI", "kind": MediaKind.CLIP}, None),
    ],
)
def test_a_file_that_carries_gps_leaves_only_where_its_tags_can_be_cut(
    changes: dict[str, object], reason: Withheld | None
) -> None:
    row = _answered(carries_gps=True, **changes)

    assert _reason(row, INTERNAL) is reason


@pytest.mark.parametrize(
    ("state", "reason"),
    [
        (FileState.AVAILABLE, None),
        (FileState.UNVERIFIED, None),
        (FileState.UNREADABLE, Withheld.NO_FILE),
        (FileState.LOST, Withheld.NO_FILE),
        (FileState.RETAINED, Withheld.NO_FILE),
    ],
)
def test_only_a_file_in_a_usable_state_leaves(state: FileState, reason: Withheld | None) -> None:
    assert _reason(_answered(file_state=state), INTERNAL) is reason


def test_a_file_that_breaks_two_rules_takes_the_first_reason_and_the_counts_follow() -> None:
    first = dataclasses.replace(medium(1), answered=False, marked_not_public=True)
    second = dataclasses.replace(medium(2), answered=False)
    third = dataclasses.replace(medium(3), answered=True)

    plan = plan_files(sources(None, (first, second, third)), PUBLICATION, OrganisationChoices())

    assert plan.withheld == {
        first.id: Withheld.PERSON_OR_VEHICLE,
        second.id: Withheld.NO_PERSON_ANSWER,
    }
    assert plan.leaving == {third.id}
    assert [plan.count(reason) for reason in Withheld] == [1, 0, 1, 0, 0]
    assert plan.public


_ORDER = (
    Withheld.NO_FILE,
    Withheld.PERSON_OR_VEHICLE,
    Withheld.PROTECTED_STATION,
    Withheld.NO_PERSON_ANSWER,
    Withheld.CARRIES_GPS,
)


@pytest.mark.parametrize("first", range(len(_ORDER)), ids=[reason.value for reason in _ORDER])
def test_a_file_that_breaks_every_rule_from_one_on_takes_the_reason_of_that_rule(
    first: int,
) -> None:
    row = dataclasses.replace(
        medium(),
        file_name="IMG_0001.PNG",
        file_state=FileState.LOST
        if first <= _ORDER.index(Withheld.NO_FILE)
        else FileState.AVAILABLE,
        marked_not_public=first <= _ORDER.index(Withheld.PERSON_OR_VEHICLE),
        answered=first > _ORDER.index(Withheld.NO_PERSON_ANSWER),
        carries_gps=True,
    )
    protected = first <= _ORDER.index(Withheld.PROTECTED_STATION)

    plan = plan_files(
        sources((_protected_deployment(),) if protected else None, (row,)),
        PUBLICATION,
        OrganisationChoices(),
    )

    assert plan.withheld == {row.id: _ORDER[first]}


def _store(tmp_path: Path, name: str, content: bytes) -> Path:
    path = tmp_path / "store" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return tmp_path / "store"


def _stage(
    tmp_path: Path, rows: tuple[MediumRow, ...], asked: ExportRequest = INTERNAL
) -> tuple[PackageSources, FilePlan, Path]:
    package = sources(None, rows)
    folder = tmp_path / "package"
    folder.mkdir()
    plan = plan_files(package, asked, ALLOWED)
    staged = stage_files(package, plan, tmp_path / "store", folder)
    return staged.sources, staged.plan, folder


def test_a_still_is_copied_without_its_tags_under_its_identifier(tmp_path: Path) -> None:
    photo = samples.photo("JPEG", tags=samples.exif(position=samples.INVENTED_POSITION))
    _store(tmp_path, "IMG_0001.JPG", photo)
    row = _answered(store_path="IMG_0001.JPG", carries_gps=True)

    staged, plan, folder = _stage(tmp_path, (row,))

    (placed,) = staged.media
    assert placed.package_path == f"media/{row.id}.jpg"
    assert not holds_gps((folder / placed.package_path).read_bytes())
    assert plan.leaving == {row.id}


def test_a_file_of_a_publication_that_leaves_is_public_and_one_that_stays_is_not(
    tmp_path: Path,
) -> None:
    _store(tmp_path, "IMG_0001.JPG", samples.photo("JPEG"))
    leaves = _answered(store_path="IMG_0001.JPG", file_public=False)
    stays = dataclasses.replace(medium(2), answered=False, file_public=True)

    staged, _, _ = _stage(tmp_path, (leaves, stays), PUBLICATION)

    assert [(item.file_public, item.package_path is not None) for item in staged.media] == [
        (True, True),
        (False, False),
    ]


def test_a_file_of_an_internal_package_keeps_the_public_mark_that_media_gave_it(
    tmp_path: Path,
) -> None:
    _store(tmp_path, "IMG_0001.JPG", samples.photo("JPEG"))
    row = _answered(store_path="IMG_0001.JPG", file_public=False)

    staged, _, _ = _stage(tmp_path, (row,))

    assert staged.media[0].file_public is False
    assert staged.media[0].package_path is not None


def test_a_file_that_the_store_lacks_becomes_a_reference_and_is_named(tmp_path: Path) -> None:
    (tmp_path / "store").mkdir()
    row = _answered(store_path="IMG_0001.JPG")
    package = sources(None, (row,))
    folder = tmp_path / "package"
    folder.mkdir()

    staged = stage_files(
        package, plan_files(package, request(), ALLOWED), tmp_path / "store", folder
    )

    assert staged.missing == (row.id,)
    assert staged.plan.leaving == frozenset()
    assert (staged.sources.media[0].package_path, staged.sources.media[0].file_public) == (
        None,
        False,
    )


def test_a_path_that_leaves_the_store_names_no_file(tmp_path: Path) -> None:
    (tmp_path / "outside.jpg").write_bytes(samples.photo("JPEG"))
    (tmp_path / "store").mkdir()
    row = _answered(store_path="../outside.jpg")
    package = sources(None, (row,))
    folder = tmp_path / "package"
    folder.mkdir()

    staged = stage_files(
        package, plan_files(package, request(), ALLOWED), tmp_path / "store", folder
    )

    assert staged.missing == (row.id,)
    assert not (folder / "media").exists()


def test_a_still_that_keeps_a_position_after_the_cut_stays_out_of_the_package(
    tmp_path: Path,
) -> None:
    png = samples.photo("PNG", tags=samples.exif(position=samples.INVENTED_POSITION))
    _store(tmp_path, "IMG_0001.PNG", png)
    row = _answered(store_path="IMG_0001.PNG", file_name="IMG_0001.PNG", carries_gps=False)

    staged, plan, folder = _stage(tmp_path, (row,))

    assert plan.withheld == {row.id: Withheld.CARRIES_GPS}
    assert plan.leaving == frozenset()
    assert staged.media[0].package_path is None
    assert not (folder / "media").exists() or not list((folder / "media").iterdir())


def test_a_still_that_nobody_can_open_stays_out_of_the_package(tmp_path: Path) -> None:
    _store(tmp_path, "IMG_0001.JPG", b"not a photo")
    row = _answered(store_path="IMG_0001.JPG")

    _, plan, _ = _stage(tmp_path, (row,))

    assert plan.withheld == {row.id: Withheld.NO_FILE}


def test_two_files_with_one_name_land_under_two_paths(tmp_path: Path) -> None:
    store = tmp_path / "store"
    for card in ("card1", "card2"):
        _store(tmp_path, f"{card}/IMG_0001.JPG", samples.photo("JPEG"))
    first = _answered(store_path="card1/IMG_0001.JPG")
    second = dataclasses.replace(
        medium(2), answered=True, file_name="IMG_0001.JPG", store_path="card2/IMG_0001.JPG"
    )

    staged, _, folder = _stage(tmp_path, (first, second))

    paths = {item.package_path for item in staged.media}
    assert len(paths) == 2
    assert all((folder / str(path)).is_file() for path in paths)
    assert store.is_dir()


@pytest.mark.parametrize(
    ("name", "suffix"),
    [
        ("IMG_0001.JPG", ".jpg"),
        ("IMG_0001.Jpeg", ".jpeg"),
        ("IMG_0001", ""),
        ("IMG.a-b", ""),
        ("IMG.toolongsuffix", ""),
    ],
)
def test_the_path_of_a_file_keeps_a_plain_suffix_and_drops_any_other(
    tmp_path: Path, name: str, suffix: str
) -> None:
    _store(tmp_path, "file", samples.photo("JPEG"))
    row = _answered(store_path="file", file_name=name)

    staged, _, _ = _stage(tmp_path, (row,))

    assert staged.media[0].package_path == f"media/{row.id}{suffix}"
