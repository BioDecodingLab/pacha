"""The import of a card holds the rate of QA-6 on invented files: 13.5 files and 139 MB a second.

A season of 4 TB in 390,000 files must import in under 8 hours, which is at least 13.5 files and
139 MB each second (QA-6, TC-8). The test imports a card of invented files through the real
adapters, the real SQLite file and the real kernel outbox, on the files of an average season:
about 10 MB each. pytest-benchmark times the import, and the test reads both rates from its mean.
The node approximates the reference laptop, so the release gate repeats the budget on one
(TC-4, D-1119).

The strategy measures this budget in the nightly run, so the test carries the marker `nightly`
and the pull-request checks leave it out (D-1119). A check runs beside a dozen agents: on 18
November 2026, at a load of about 120 on the node's 16 cores, the same code imported 10 to 14
files a second on four pinned cores, so the timing measured the other work and not the import.
"""

import dataclasses
import random
from pathlib import Path, PurePosixPath

import pytest
from pytest_benchmark.fixture import BenchmarkFixture

from pacha.media.adapters import CardFolder, LocalMediaStore
from pacha.media.service import MediaService
from pacha.media.tables import CardMediumRow
from pacha.shared_kernel.identifiers import MediaId
from tests.support.media_world import FIRST_PHOTO, MediaWorld, jpeg

pytestmark = pytest.mark.nightly

FILES_PER_SECOND = 13.5
BYTES_PER_SECOND = 139 * 1000**2
FILES = 24
FILE_BYTES = 10 * 1000**2
"""The average file of a season: 4 TB over 390,000 files is about 10 MB."""


def _card(root: Path) -> Path:
    """Write a card of photos whose tags are real and whose bytes after the image are noise.

    A reader reads the tags at the start of the file, and the digests cover every byte, so the
    padding makes the file as big as an average season's without the cost of encoding 10 MB of
    image; each file differs, so each has a fingerprint of its own.
    """
    card = root / "CAM03_R4" / "DCIM" / "100MEDIA"
    card.mkdir(parents=True)
    generator = random.Random(2025)  # noqa: S311  # Invented padding, never a secret.
    for number in range(FILES):
        photo = jpeg(FIRST_PHOTO.replace(second=number % 60, minute=number // 60))
        card.joinpath(f"IMG_{number:04d}.JPG").write_bytes(photo + generator.randbytes(FILE_BYTES))
    return root / "CAM03_R4"


def test_the_import_holds_the_rate_of_a_season(benchmark: BenchmarkFixture, tmp_path: Path) -> None:
    card = _card(tmp_path / "cards")
    rounds = iter(range(1000))

    def import_once() -> None:
        with MediaWorld.open(tmp_path / f"round-{next(rounds)}", real_outbox=True) as world:
            store_root = world.folder / "store"

            def path_of(medium: MediaId) -> PurePosixPath | None:
                with world.own.bound():
                    row = CardMediumRow.get_or_none(CardMediumRow.id == str(medium))
                return None if row is None else PurePosixPath(str(row.store_path))

            ports = dataclasses.replace(
                world.ports, source=CardFolder(), store=LocalMediaStore(store_root, path_of)
            )
            MediaService(world.own, ports).import_card(
                world.coordinator, world.confirmation(str(card))
            )
            assert len(world.card_media()) == FILES

    benchmark.pedantic(  # type: ignore[no-untyped-call]  # pytest-benchmark gives no types.
        import_once, rounds=3, iterations=1, warmup_rounds=0
    )

    # The fixture keeps no statistics when pytest-benchmark is disabled, so a run without them
    # fails here and never passes unmeasured.
    assert benchmark.stats is not None
    mean = benchmark.stats["mean"]
    assert FILES / mean >= FILES_PER_SECOND, f"{FILES / mean:.1f} files a second"
    assert FILES * (FILE_BYTES) / mean >= BYTES_PER_SECOND, (
        f"{FILES * FILE_BYTES / mean / 1e6:.0f} MB a second"
    )
