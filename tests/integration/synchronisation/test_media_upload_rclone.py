"""Integration tests of the upload of a card's files through rclone (D-263, D-584, D-227).

rclone treats a folder of the test as the remote, and its local backend computes every hash that
Google Drive and OneDrive report, so the check meets rclone's real forms of SHA-256, SHA-1, MD5
and QuickXorHash. Every card and photo is invented.
"""

import shutil
import uuid
from collections import Counter
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import CardId, PersonId
from pacha.synchronisation.adapters.provider_hashes import RcloneHashes
from pacha.synchronisation.adapters.rclone import RcloneControl, RcloneDaemon, RcloneStore
from pacha.synchronisation.media_upload import FileDigests, UploadedMedia
from pacha.synchronisation.ports import CloudStoreUnreachableError, HashKind
from pacha.synchronisation.tables import open_own_file
from tests.support.media_samples import photo
from tests.support.media_upload import FakeMediaFiles, UploadWork, medium_file, upload_over

PERSON = PersonId(uuid.UUID(int=3))


@pytest.fixture(scope="module")
def control(tmp_path_factory: pytest.TempPathFactory) -> Iterator[RcloneControl]:
    binary = shutil.which("rclone")
    assert binary is not None, "the upload's tests need rclone on the PATH (D-263)"
    with RcloneDaemon(Path(binary), tmp_path_factory.mktemp("rclone") / "rclone.conf") as daemon:
        yield daemon


@pytest.fixture
def own(tmp_path: Path) -> Iterator[OwnFile]:
    (tmp_path / "data").mkdir()
    with open_own_file(tmp_path / "data") as opened:
        yield opened


class _CutOnce(RcloneStore):
    """Counts each write by path, and loses the answer of one write after its bytes landed."""

    def __init__(self, control: RcloneControl, remote: str, cut_at: int) -> None:
        super().__init__(control, remote)
        self.writes: Counter[str] = Counter()
        self._cut_at = cut_at

    def write_file(self, path: str, content: bytes) -> None:
        super().write_file(path, content)
        self.writes[path] += 1
        if self.writes.total() == self._cut_at:
            message = "the connection dropped before the store answered"
            raise CloudStoreUnreachableError(message)


def _invented_card(media: FakeMediaFiles, count: int) -> dict[str, bytes]:
    card = CardId(uuid.uuid4())
    sent: dict[str, bytes] = {}
    for number in range(1, count + 1):
        content = photo("JPEG", size=(32 + number, 24))
        path = f"CAM03_R1/DCIM/100MEDIA/0515{number:04}.JPG"
        media.add(medium_file(card, path, content), content)
        sent[f"PACHA · Ridge Trust/compartida/media/{path}"] = content
    return sent


def test_an_upload_cut_once_resumes_and_sends_every_file_once(
    control: RcloneControl, own: OwnFile, tmp_path: Path
) -> None:
    remote = tmp_path / "store"
    remote.mkdir()
    media = FakeMediaFiles()
    sent = _invented_card(media, 5)
    cloud = _CutOnce(control, str(remote), cut_at=3)
    hashes = RcloneHashes(control, str(remote))
    first, second = UploadWork(), UploadWork()

    upload_over(own, media, cloud, hashes, first).upload_waiting(PERSON)
    upload_over(own, media, cloud, hashes, second).upload_waiting(PERSON)

    assert [task.state for task in first.tasks + second.tasks] == ["failed", "finished"]
    assert dict(cloud.writes) == dict.fromkeys(sent, 1)
    stored = {
        file.relative_to(remote).as_posix(): file.read_bytes()
        for file in remote.rglob("*")
        if file.is_file()
    }
    assert stored == sent
    assert UploadedMedia(own).uploaded() == {medium.medium for medium in media.files}


@pytest.mark.parametrize("kind", list(HashKind))
def test_rclone_reports_each_provider_hash_as_the_digest_of_the_bytes_sent(
    control: RcloneControl, tmp_path: Path, kind: HashKind
) -> None:
    content = photo("JPEG")
    store = RcloneStore(control, str(tmp_path))
    hashes = RcloneHashes(control, str(tmp_path))
    store.write_file("shared/media/CAM03_R1/05150001.JPG", content)
    expected = FileDigests.of(content).hex_of(kind)

    listed = hashes.hashes_under("shared/media/CAM03_R1", kind)
    single = hashes.hash_of("shared/media/CAM03_R1/05150001.JPG", kind)

    assert kind in hashes.offered("shared")
    assert listed == {"shared/media/CAM03_R1/05150001.JPG": expected}
    assert single == expected


def test_a_missing_file_or_folder_reports_no_hash(control: RcloneControl, tmp_path: Path) -> None:
    hashes = RcloneHashes(control, str(tmp_path))

    assert hashes.hashes_under("shared/media/CAM99_R1", HashKind.SHA256) == {}
    assert hashes.hash_of("shared/media/CAM99_R1/05150001.JPG", HashKind.SHA256) is None
