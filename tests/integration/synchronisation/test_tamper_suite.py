"""The tamper suite: no altered record file counts, and no untouched file is rejected (QA-4).

Hypothesis writes a record file through a computer's exchange, changes one byte of it in the
store, and lets a second computer receive it. The changed byte lies anywhere before the stamps,
which the abuser tests of UC-10 E16 alter on their own. The pull-request profile draws a few
dozen files; the nightly profile draws 1,000 (D-605, D-1119).
"""

import tempfile
from pathlib import Path

from hypothesis import given
from hypothesis import strategies as st

from pacha.shared_kernel.enumerations import SynchronisationTrigger
from pacha.synchronisation.exchange_store import FileState
from tests.support.exchange_world import HalfWritingStore, world_in

REQUEST = SynchronisationTrigger.REQUEST
_STAMPS_KEY = b',"stamps":'


@given(
    count=st.integers(min_value=1, max_value=4),
    share=st.floats(min_value=0, max_value=1, exclude_max=True),
    change=st.integers(min_value=1, max_value=255),
)
def test_no_file_with_one_changed_byte_before_its_stamps_counts(
    count: int, share: float, change: int
) -> None:
    with tempfile.TemporaryDirectory() as folder, world_in(Path(folder)) as world:
        writer, reader = world.computer("writer"), world.computer("reader")
        writer.append(count)
        writer.synchronise(REQUEST)
        path, sent = _only_file(world.store)
        content = bytearray(sent)
        position = int(share * content.rindex(_STAMPS_KEY))
        content[position] = (content[position] + change) % 256
        world.store.write_file(path, bytes(content))

        world.advance()
        reader.synchronise(REQUEST)

        # A file that stops early counts as not yet arrived and keeps no row (D-590), and one
        # whose format number grew stays unread (UC-10 E6). Any other change leaves the file
        # rejected. In every case no record arrives (UC-10 E13, E15).
        assert not reader.arrived()
        assert not reader.store.files_in(FileState.ACCEPTED)


@given(
    bodies=st.lists(
        st.dictionaries(
            st.text(min_size=1, max_size=8),
            st.integers() | st.text(max_size=12) | st.booleans() | st.none(),
            max_size=3,
        ),
        min_size=1,
        max_size=4,
    )
)
def test_no_untouched_file_is_rejected(bodies: list[dict[str, int | str | bool | None]]) -> None:
    with tempfile.TemporaryDirectory() as folder, world_in(Path(folder)) as world:
        writer, reader = world.computer("writer"), world.computer("reader")
        made = [writer.record("Answer", **body) for body in bodies]
        writer.outbox.append(*made)
        writer.synchronise(REQUEST)

        world.advance()
        reader.synchronise(REQUEST)

        assert not reader.store.files_in(FileState.REJECTED)
        assert [arrival.record.identifier for arrival in reader.arrived()] == sorted(
            record.identifier for record in made
        )


def _only_file(store: HalfWritingStore) -> tuple[str, bytes]:
    ((path, content),) = store.files.items()
    return path, content
