"""The handlers keep one row for each package record and for each release record (C52 of D-1079).

A record that waits already offers the next version number, a second handing of it changes
nothing, and a record that the arrival check refuses takes its row away (D-370, D-1056).
"""

from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.shared_kernel.enumerations import ExportPurpose
from pacha.shared_kernel.records import Verdict
from tests.support.publication import PublicationWorld


@pytest.fixture
def world(tmp_path: Path) -> Iterator[PublicationWorld]:
    """A season that one publication was exported from, whose records still wait."""
    with PublicationWorld.open(tmp_path / "data") as opened:
        opened.season()
        opened.arrange_export()
        opened.service.export_package(
            opened.coordinator, opened.request(purpose=ExportPurpose.PUBLICATION)
        )
        yield opened


def test_a_record_that_waits_already_keeps_its_rows(world: PublicationWorld) -> None:
    assert len(world.packages()) == 1
    assert len(world.releases()) == 1


def test_a_record_that_arrives_and_counts_keeps_one_row_however_often_it_is_handed(
    world: PublicationWorld,
) -> None:
    world.arrive()
    world.founding.bus.catch_up()

    assert len(world.packages()) == 1
    assert len(world.releases()) == 1


def test_a_record_that_the_arrival_check_refuses_loses_its_rows(world: PublicationWorld) -> None:
    world.arrive(Verdict.NOT_COUNTED)

    assert world.packages() == []
    assert world.releases() == []
