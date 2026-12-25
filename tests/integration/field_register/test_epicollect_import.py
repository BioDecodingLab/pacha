"""Integration tests of the Epicollect commands against the real SQLite file and record files."""

import re
from pathlib import Path

import pytest

from pacha.field_register.imports import NEEDED_MEANINGS
from pacha.field_register.ports import EpicollectAccessError
from pacha.field_register.tables import (
    CarcassRow,
    ControlPhotoRow,
    DeploymentRow,
    EpicollectConnectionRow,
    EpicollectEntryRow,
    KeptAnswerRow,
    MappedQuestionRow,
    PurposeVisitsRow,
    VisitRow,
)
from pacha.shared_kernel.dtos import QuestionMatch
from pacha.shared_kernel.enumerations import EpicollectConnectionState, VisitAnswerKind
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.records import Verdict
from pacha.shared_kernel.views import OwnerFile
from tests.contract_bindings.field_register.epicollect import (
    CLIENT,
    MAPPING,
    PROJECT,
    confirm_all,
    connected,
    connections,
    season,
)
from tests.support.bus import arrival
from tests.support.derived_state import derived_digest
from tests.support.field_register import COORDINATOR, HERE, RegisterWorld, second_computer

_TABLES = (
    DeploymentRow,
    VisitRow,
    EpicollectEntryRow,
    PurposeVisitsRow,
    CarcassRow,
    KeptAnswerRow,
    ControlPhotoRow,
)


def _rows(world: RegisterWorld) -> dict[str, list[dict[str, object]]]:
    """Give every row of the import's tables, without the envelope's record columns."""
    found = {}
    for model in _TABLES:
        rows = [
            {k: v for k, v in row.__data__.items() if k not in {"record", "superseded_record"}}
            for row in world.rows(model)
        ]
        found[model.__name__] = sorted(rows, key=repr)
    return found


def test_a_second_computer_rebuilds_the_import_from_its_record_file(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path / "author") as author:
        season(author)
        author.service.confirm_import(
            COORDINATOR, confirm_all(author, frozenset({author.survey()}))
        )

        with second_computer(author, tmp_path / "reader") as (reader, _read_back):
            # The coordinators' folder carries the entries and the kept answers' text, so a
            # coordinator's computer holds the same rows as the author's (D-874).
            assert _rows(reader) == _rows(author)
            assert len(reader.rows(VisitRow)) == len(author.epicollect.entries)


def test_an_import_that_arrives_not_counted_leaves_its_author_as_a_computer_that_never_showed_it(
    tmp_path: Path,
) -> None:
    # The placement of the season marks the purpose «Cebo», so the import links a visit to it.
    author_folder, reader_folder = tmp_path / "author", tmp_path / "reader"
    with (
        RegisterWorld.open(author_folder) as author,
        RegisterWorld.open(reader_folder) as reader,
    ):
        season(author)
        author.service.confirm_import(
            COORDINATOR, confirm_all(author, frozenset({author.survey()}))
        )
        links_while_it_waited = len(author.rows(PurposeVisitsRow))
        made = list(author.outbox.waiting.made)
        refused = [arrival(r, m, Verdict.NOT_COUNTED) for m, r in enumerate(made)]
        for world in (author, reader):
            world.outbox.waiting.history.land(*refused)
            world.outbox.bus.catch_up()

        module = Module.FIELD_REGISTER
        digests = {
            derived_digest(OwnerFile.of(folder, module), module)
            for folder in (author_folder, reader_folder)
        }

    assert links_while_it_waited == 1
    assert len(digests) == 1


def test_a_refused_client_app_records_and_keeps_nothing(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        world.epicollect.refusing = True
        before = world.snapshot()

        with pytest.raises(EpicollectAccessError):
            world.service.connect_epicollect_project(COORDINATOR, PROJECT, *CLIENT)

        assert world.snapshot() == before
        assert world.secrets.secret is None
        assert world.folder_secrets.secret is None


def test_a_refused_new_client_app_keeps_the_old_one(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        connected(world).epicollect.refusing = True

        with pytest.raises(EpicollectAccessError):
            world.service.replace_epicollect_client_app(COORDINATOR, "client-9", "secret-9")

        assert world.secrets.secret == CLIENT


def test_a_disconnected_project_connects_again_and_keeps_its_history(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        with pytest.raises(ValueError, match="has a connection already"):
            world.service.connect_epicollect_project(COORDINATOR, PROJECT, *CLIENT)
        world.service.disconnect_epicollect_project(COORDINATOR)

        connected(world)

        assert connections(world, EpicollectConnectionState.CONNECTED) == [PROJECT]
        assert len(world.rows(EpicollectConnectionRow)) == 2


def test_a_disconnected_project_has_no_connection_to_replace(tmp_path: Path) -> None:
    with (
        RegisterWorld.open(tmp_path) as world,
        pytest.raises(LookupError, match="no Epicollect connection"),
    ):
        world.service.disconnect_epicollect_project(COORDINATOR)


@pytest.mark.parametrize("missing", sorted(NEEDED_MEANINGS))
def test_a_mapping_without_a_needed_answer_is_refused(
    tmp_path: Path, missing: VisitAnswerKind
) -> None:
    matches = {m for m in MAPPING if m.meaning is not missing}
    lacking = f"lacks {re.escape(missing.value)}, which"
    with (
        RegisterWorld.open(tmp_path) as world,
        pytest.raises(InvalidInputError, match=lacking) as refused,
    ):
        world.service.save_form_mapping(COORDINATOR, matches)

    assert refused.value.location == "matches"


def test_the_private_values_of_each_visit_reach_the_coordinators_folder(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        entries = season(world)

        world.service.confirm_import(COORDINATOR, confirm_all(world, frozenset({world.survey()})))

        # Each visit sends its GPS reading, its station's name and altitude, the team's names
        # and the answers kept as written (UC-13 V9.4, D-650, D-874).
        assert world.folder_secrets.private_values == [
            (
                e.gps_reading,
                (e.station_name, e.altitude_metres),
                list(e.team_names),
                [a.text for a in e.kept_answers],
            )
            for e in entries
        ]
        assert world.folder_secrets.private_values[0][2:] == (
            ["Team member A"],
            ["Heavy rain all week"],
        )
        assert {values[0] for values in world.folder_secrets.private_values} == {HERE}


def test_a_second_mapping_replaces_the_first(tmp_path: Path) -> None:
    extra = QuestionMatch(question="9_Proposito", meaning=VisitAnswerKind.PURPOSES)
    with RegisterWorld.open(tmp_path) as world:
        world.service.save_form_mapping(COORDINATOR, set(MAPPING))

        world.service.save_form_mapping(COORDINATOR, {*MAPPING, extra})

        questions = sorted(row.question for row in world.rows(MappedQuestionRow))
        assert questions == sorted({m.question for m in MAPPING} | {extra.question})
