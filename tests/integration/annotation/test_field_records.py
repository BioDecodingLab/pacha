"""The observation fields' records against the real SQLite file, the bus and the record files.

Two worlds stand for two computers of one organisation. Each lands the other's records as the
exchange does, so the tests check what arrival decides: the field whose record arrived first
holds the name on both computers and the other stays in the history marked not counted
(UC-43 E1.1, I-72, D-370). The tests then check that a replay of the arrived records, and every
order in which a computer may receive them, rebuilds the live file (C52 of D-1079, D-694), and
that an act leaves in a signed file that the Rust check accepts (D-581).
"""

from pathlib import Path

from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.records import Record
from tests.support.annotation_founding import founding_record
from tests.support.annotation_records import check_every_landing, replayed_digest, write_and_check
from tests.support.clock import FakeClock
from tests.support.fields import (
    COORDINATOR,
    EXPERT,
    FieldScene,
    draft,
    number_draft,
    value_row,
)
from tests.support.record_check import FileVerdict
from tests.support.records import signer_for_test

_FOUNDING = founding_record(FakeClock())


def _shown_names(scene: FieldScene) -> tuple[list[str], list[str]]:
    return scene.names_of("observation_field"), scene.names_of("field_value")


def _two_acts_of_one_name(
    first: FieldScene, second: FieldScene
) -> tuple[list[Record], list[Record]]:
    # Neither computer has seen the other's act, so each author saved the name without a refusal.
    first.create(draft("Altura de la vegetación", values=(value_row("Baja"), value_row("Alta"))))
    second.create(draft("ALTURA DE LA VEGETACIÓN", values=(value_row("Rala"),)), member=COORDINATOR)
    return first.acts_from(), second.acts_from()


def test_the_field_that_arrived_first_holds_the_name_on_both_computers(tmp_path: Path) -> None:
    with (
        FieldScene.open(tmp_path / "first", founding=_FOUNDING) as first,
        FieldScene.open(tmp_path / "second", founding=_FOUNDING) as second,
    ):
        losing, winning = _two_acts_of_one_name(first, second)
        shown_while_waiting = first.names_of("observation_field")

        for scene in (first, second):
            scene.world.arrive(*winning, *losing)

        assert "Altura de la vegetación" in shown_while_waiting
        for scene in (first, second):
            names, values = _shown_names(scene)
            assert "ALTURA DE LA VEGETACIÓN" in names
            assert "Altura de la vegetación" not in names
            assert [name for name in values if name in {"Baja", "Alta", "Rala"}] == ["Rala"]
            assert scene.world.rows(
                "SELECT counts FROM field_version WHERE entity = ?", str(losing[0].identifier)
            ) == [(0,)]
        assert database_digest(first.world.own.connection) == database_digest(
            second.world.own.connection
        )


def test_the_order_of_arrival_decides_whatever_the_order_of_writing(tmp_path: Path) -> None:
    with (
        FieldScene.open(tmp_path / "first", founding=_FOUNDING) as first,
        FieldScene.open(tmp_path / "second", founding=_FOUNDING) as second,
    ):
        written_first, written_second = _two_acts_of_one_name(first, second)

        for scene in (first, second):
            scene.world.arrive(*written_first, *written_second)

        names, _ = _shown_names(second)
        assert "Altura de la vegetación" in names
        assert "ALTURA DE LA VEGETACIÓN" not in names


def test_a_replay_of_the_arrived_records_rebuilds_the_live_fields(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path / "live", founding=_FOUNDING) as scene:
        scene.create(number_draft("Largo de la cola"), member=COORDINATOR)
        scene.create(
            draft("Altura", values=(value_row("Baja", english="Low"), value_row("Alta"))),
            member=EXPERT,
        )
        records = scene.acts_from()
        scene.world.arrive(*records)
        live = database_digest(scene.world.own.connection)

        replayed = replayed_digest(tmp_path / "replayed", [_FOUNDING, *records])

    assert replayed == live


def test_every_order_in_which_a_computer_receives_the_records_gives_the_live_fields(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path / "live", founding=_FOUNDING) as scene:
        scene.create(number_draft("Largo de la cola"))
        scene.create(draft("Altura", values=(value_row("Baja"), value_row("Alta"))))
        records = scene.acts_from()
        scene.world.arrive(*records)

        check_every_landing(tmp_path, [_FOUNDING, *records], scene.world)


def test_a_field_leaves_in_a_signed_file_that_the_rust_check_accepts(tmp_path: Path) -> None:
    signer = signer_for_test()
    with FieldScene.open(tmp_path / "world", founding=_FOUNDING, key=signer.key) as scene:
        scene.create(number_draft("Largo de la cola"))
        scene.create(draft("Altura", values=(value_row("Baja"),)))
        (tmp_path / "files").mkdir()

        checked = write_and_check(scene.world, signer, tmp_path / "files" / "fields.jsonl")

    assert checked.verdict is FileVerdict.ACCEPTED
    assert checked.lines == checked.waiting
    assert sorted(record.type for record in checked.waiting) == [
        "FieldValue",
        "NumberFieldSetting",
        "ObservationField",
        "ObservationField",
    ]
