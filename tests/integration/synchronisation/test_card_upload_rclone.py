"""A card's record travels through rclone once its photos are up, and another computer counts it.

rclone treats a folder of the test as the remote, so the upload, the record files and their
checks meet rclone's real hashes and listings without the network (D-263, D-1119). The founder's
computer uploads an invented card, writes the card's ``CardUpload`` record (UC-10 V3.2) and sends
it in its next record file. A second computer runs the arrival check of acts on that file
(D-370). Every card and photo is invented.
"""

import shutil
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.shared_kernel.identifiers import CardId
from pacha.shared_kernel.records import Verdict, decode_record
from pacha.synchronisation.act_check import MembershipCheck
from pacha.synchronisation.adapters.provider_hashes import RcloneHashes
from pacha.synchronisation.adapters.rclone import RcloneControl, RcloneDaemon, RcloneStore
from pacha.synchronisation.file_parts import record_lines_of
from pacha.synchronisation.media_upload import OutboxCardUploads
from pacha.synchronisation.records import CARD_UPLOAD, CardUploadBody, RecordMaker, read_body
from tests.support.exchange_world import Computer, World, world_in
from tests.support.media_samples import photo
from tests.support.media_upload import FakeMediaFiles, UploadWork, medium_file, upload_over
from tests.support.membership import found, person_of


@pytest.fixture(scope="module")
def control(tmp_path_factory: pytest.TempPathFactory) -> Iterator[RcloneControl]:
    binary = shutil.which("rclone")
    assert binary is not None, "the upload's tests need rclone on the PATH (D-263)"
    with RcloneDaemon(Path(binary), tmp_path_factory.mktemp("rclone") / "rclone.conf") as daemon:
        yield daemon


def _founder_with_an_uploaded_card(
    world: World, control: RcloneControl, remote: Path
) -> tuple[Computer, CardId]:
    """Found the organisation, send the founding, then upload a card of three photos."""
    founder = world.computer("founder", author=person_of("founder"))
    found(founder)
    founder.synchronise()
    # A request sends at most once a minute (D-589).
    world.advance()
    media = FakeMediaFiles()
    card = CardId(uuid.uuid4())
    for number in range(1, 4):
        content = photo("JPEG", size=(32 + number, 24))
        media.add(
            medium_file(card, f"CAM03_R1/DCIM/100MEDIA/0515{number:04}.JPG", content), content
        )
    records = OutboxCardUploads(RecordMaker(world.clock, founder.key), founder.outbox, founder.bus)
    upload_over(
        founder.own,
        media,
        world.cloud,
        RcloneHashes(control, str(remote)),
        UploadWork(),
        records=records,
    ).upload_waiting(founder.author)
    return founder, card


def _remote(tmp_path: Path, control: RcloneControl) -> tuple[Path, RcloneStore]:
    remote = tmp_path / "store"
    remote.mkdir()
    return remote, RcloneStore(control, str(remote))


def test_a_whole_card_s_upload_puts_one_record_in_the_next_record_file(
    control: RcloneControl, tmp_path: Path
) -> None:
    remote, cloud = _remote(tmp_path, control)
    with world_in(tmp_path / "world", cloud) as world:
        world.acts = MembershipCheck()
        founder, card = _founder_with_an_uploaded_card(world, control, remote)
        before = set(remote.rglob("*.jsonl"))

        founder.synchronise()

        new_files = sorted(set(remote.rglob("*.jsonl")) - before)

    carried = [
        (record.type, read_body(CardUploadBody, record).card, record.author)
        for path in new_files
        for record in map(decode_record, record_lines_of(path.read_bytes()))
    ]
    assert carried == [(CARD_UPLOAD, card, founder.author)]


def test_another_computer_s_arrival_check_counts_the_record(
    control: RcloneControl, tmp_path: Path
) -> None:
    remote, cloud = _remote(tmp_path, control)
    with world_in(tmp_path / "world", cloud) as world:
        # Both computers run the arrival check of acts, so the record counts only when its
        # author may write it at its arrival (D-370).
        world.acts = MembershipCheck()
        reader = world.computer("reader", author=person_of("reader"))
        founder, card = _founder_with_an_uploaded_card(world, control, remote)
        founder.synchronise()
        world.advance()

        reader.synchronise()

        arrived = [
            (read_body(CardUploadBody, arrival.record).card, arrival.record.verdict)
            for arrival in reader.arrived()
            if arrival.record.type == CARD_UPLOAD
        ]

    assert arrived == [(card, Verdict.COUNTS)]
