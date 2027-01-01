"""Unit tests of the view of the card files that the upload sends (D-574, D-1038, D-1057).

Each test arranges rows in Media's file of its own data folder, as Media's import writes them,
and reads them back through MediaView. The upload names the cards to read, and the view reads
only those. An import finishes when its grouping writes the
sequences that the card's media name, so a card with a medium whose sequence has no row is
still importing, and none of its files leaves the computer.
"""

import hashlib
import uuid
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest

from pacha.media.adapters import MEDIA_STORE_FOLDER
from pacha.shared_kernel.enumerations import FileState
from pacha.shared_kernel.file_standing import NamedAct
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import CardId, MediaId, PersonId
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.views import (
    CARD_FILES,
    FINISHED_CARDS,
    BatchView,
    DeploymentView,
    MediaView,
)
from tests.support.module_files import ModuleFiles

COORDINATOR = PersonId(uuid.UUID(int=1))


@pytest.fixture
def files(tmp_path: Path) -> ModuleFiles:
    return ModuleFiles(tmp_path)


def _view(files: ModuleFiles) -> MediaView:
    return MediaView(
        files.owner_file(Module.MEDIA),
        BatchView(files.owner_file(Module.ANNOTATION)),
        DeploymentView(files.owner_file(Module.FIELD_REGISTER)),
        local_store=files.folder / MEDIA_STORE_FOLDER,
    )


def _card(files: ModuleFiles, label: str) -> CardId:
    [card] = files.arrange(Module.MEDIA, "card", {"label": label})
    return CardId(uuid.UUID(card))


def _medium(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # A test sets only what it checks.
    files: ModuleFiles,
    card: CardId,
    path: str,
    *,
    grouped: bool = True,
    importer: PersonId = COORDINATOR,
    state: FileState = FileState.AVAILABLE,
) -> MediaId:
    sequence = str(uuid.uuid4())
    if grouped:
        files.arrange(Module.MEDIA, "sequence", {"id": sequence})
    fingerprint = hashlib.sha256(path.encode()).hexdigest()
    row = {"fingerprint": fingerprint, "imported_by": importer, "file_state": state}
    [medium] = files.arrange(Module.MEDIA, "media", row)
    placed = {"id": medium, "card": card, "sequence": sequence, "store_path": path}
    files.arrange(Module.MEDIA, "card_medium", placed)
    return MediaId(uuid.UUID(medium))


def test_the_named_finished_cards_come_by_label_with_their_files_by_path(
    files: ModuleFiles,
) -> None:
    later, earlier = _card(files, "CAM09_R2"), _card(files, "CAM03_R1")
    second = _medium(files, earlier, "CAM03_R1/DCIM/05150002.JPG")
    first = _medium(files, earlier, "CAM03_R1/DCIM/05150001.JPG")
    third = _medium(files, later, "CAM09_R2/DCIM/05160001.JPG")

    found = _view(files).finished_cards(COORDINATOR, {earlier, later})

    assert [(card.card, [medium.medium for medium in card.files]) for card in found] == [
        (earlier, [first, second]),
        (later, [third]),
    ]
    assert (
        found[0].files[0].fingerprint == hashlib.sha256(b"CAM03_R1/DCIM/05150001.JPG").hexdigest()
    )


def test_a_card_that_the_upload_does_not_name_is_not_read(files: ModuleFiles) -> None:
    named, other = _card(files, "CAM03_R1"), _card(files, "CAM09_R2")
    _medium(files, named, "CAM03_R1/05150001.JPG")
    _medium(files, other, "CAM09_R2/05160001.JPG")

    found = _view(files).finished_cards(COORDINATOR, {named})

    assert [card.card for card in found] == [named]


def test_no_file_of_a_card_whose_import_has_not_grouped_it_leaves(files: ModuleFiles) -> None:
    card = _card(files, "CAM03_R1")
    _medium(files, card, "CAM03_R1/DCIM/05150001.JPG")
    _medium(files, card, "CAM03_R1/DCIM/05150002.JPG", grouped=False)

    assert _view(files).finished_cards(COORDINATOR, {card}) == []


def test_only_the_person_s_own_checked_imports_leave(files: ModuleFiles) -> None:
    card = _card(files, "CAM03_R1")
    own = _medium(files, card, "CAM03_R1/05150001.JPG")
    _medium(files, card, "CAM03_R1/05150002.JPG", importer=PersonId(uuid.uuid4()))
    _medium(files, card, "CAM03_R1/05150003.JPG", state=FileState.UNVERIFIED)

    [found] = _view(files).finished_cards(COORDINATOR, {card})

    assert [medium.medium for medium in found.files] == [own]


def _mark(
    files: ModuleFiles,
    medium: MediaId,
    *,
    state: FileState = FileState.RETAINED,
    counts: bool = True,
    act: NamedAct | None = None,
) -> None:
    """Arrange one change of a medium's file, as the handler of its record keeps it."""
    row = {"media": medium, "file_state": state, "counts": counts, "act": act}
    files.arrange(Module.MEDIA, "file_state_change", row)


def test_a_retained_file_comes_for_the_coordinators_folder_alone(files: ModuleFiles) -> None:
    card = _card(files, "CAM03_R1")
    available = _medium(files, card, "CAM03_R1/05150001.JPG")
    retained = _medium(files, card, "CAM03_R1/05150002.JPG", state=FileState.RETAINED)
    _mark(files, retained)

    [found] = _view(files).finished_cards(COORDINATOR, {card})

    assert [(m.medium, m.coordinators_only, m.held_back) for m in found.files] == [
        (available, False, False),
        (retained, True, False),
    ]


@pytest.mark.parametrize(
    "change",
    [
        {"counts": False},
        {"state": FileState.UNVERIFIED},
        {"act": NamedAct.SEQUENCE_TO_REPAIR},
    ],
    ids=["a mark that waits for its check", "another state", "a record of a repair"],
)
def test_a_retained_file_is_held_back_until_its_mark_counts(
    files: ModuleFiles, change: dict[str, Any]
) -> None:
    card = _card(files, "CAM03_R1")
    retained = _medium(files, card, "CAM03_R1/05150001.JPG", state=FileState.RETAINED)
    _mark(files, retained, **change)

    [found] = _view(files).finished_cards(COORDINATOR, {card})

    assert [(m.medium, m.held_back) for m in found.files] == [(retained, True)]


@pytest.mark.parametrize(
    ("other", "held"), [(FileState.AVAILABLE, True), (FileState.ERASED, False)]
)
def test_a_retained_file_is_held_back_while_a_medium_in_use_has_its_path(
    files: ModuleFiles, other: FileState, *, held: bool
) -> None:
    card = _card(files, "CAM03_R1")
    _medium(files, card, "CAM03_R1/05150001.JPG", state=other)
    retained = _medium(files, card, "CAM03_R1/05150001.JPG", state=FileState.RETAINED)
    _mark(files, retained)

    [found] = _view(files).finished_cards(COORDINATOR, {card})

    assert {m.medium: m.held_back for m in found.files}[retained] is held


def test_a_finished_card_of_another_person_comes_with_no_files(files: ModuleFiles) -> None:
    card = _card(files, "CAM03_R1")
    _medium(files, card, "CAM03_R1/05150001.JPG", importer=PersonId(uuid.uuid4()))

    [found] = _view(files).finished_cards(COORDINATOR, {card})

    assert (found.card, found.files) == (card, ())


def test_a_file_s_bytes_come_from_the_local_store_and_a_freed_file_gives_none(
    files: ModuleFiles,
) -> None:
    card = _card(files, "CAM03_R1")
    _medium(files, card, "CAM03_R1/05150001.JPG")
    _medium(files, card, "CAM03_R1/05150002.JPG")
    kept = files.folder / MEDIA_STORE_FOLDER / "CAM03_R1" / "05150001.JPG"
    kept.parent.mkdir(parents=True)
    kept.write_bytes(b"invented photo")
    view = _view(files)

    [found] = view.finished_cards(COORDINATOR, {card})
    here, freed = found.files

    assert view.local_content(here) == b"invented photo"
    assert view.local_content(freed) is None
    assert [view.holds_file(here), view.holds_file(freed)] == [True, False]
    assert view.holds_card_folder(freed)


def test_a_computer_without_the_card_s_folder_holds_none_of_its_files(files: ModuleFiles) -> None:
    card = _card(files, "CAM03_R1")
    _medium(files, card, "CAM03_R1/05150001.JPG")
    (files.folder / MEDIA_STORE_FOLDER / "CAM09_R2").mkdir(parents=True)

    [found] = _view(files).finished_cards(COORDINATOR, {card})

    assert not _view(files).holds_card_folder(found.files[0])


@pytest.mark.parametrize("query", [FINISHED_CARDS, CARD_FILES])
def test_each_query_reads_the_named_cards_through_the_index_by_card(
    files: ModuleFiles, query: str
) -> None:
    _medium(files, _card(files, "CAM03_R1"), "CAM03_R1/05150001.JPG")
    path = files.path(Module.MEDIA)
    parameters = ("[]",) * query.count("?")

    with closing(open_file(path, read_only=True)) as connection:
        plan = connection.execute(f"EXPLAIN QUERY PLAN {query}", parameters).fetchall()

    # A scan of every medium would cost each exchange the whole history of the person's
    # imports, 390,000 media for one season (QA-6), however few cards changed.
    steps = [str(detail) for *_, detail in plan]
    assert not [step for step in steps if step.startswith("SCAN") and "json_each" not in step], (
        steps
    )
