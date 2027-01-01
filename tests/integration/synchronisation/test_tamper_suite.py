"""The tamper suite: no altered record file counts, and no untouched file is rejected (QA-4).

Hypothesis draws two kinds of altered file, and a second computer receives each one:

- A file of a computer's exchange with one byte changed in the store. The byte lies anywhere before
  the stamps, which the abuser tests of UC-10 E16 alter on their own.
- A file that a changed copy of PACHA wrote, with an act outside its author's role among other
  records. Its signature and its stamps are true, so only the role refuses the act (UC-10 E23).

The pull-request profile draws up to 100 files of each kind; the nightly profile draws 1,000
(D-605, D-1119).
"""

import tempfile
from pathlib import Path

from hypothesis import example, given
from hypothesis import strategies as st

from pacha.shared_kernel.enumerations import SynchronisationTrigger
from pacha.shared_kernel.records import Verdict
from pacha.synchronisation.exchange_store import FileState
from tests.support.exchange_world import HalfWritingStore, world_in
from tests.support.role_acts import (
    DrawnFile,
    files_with_an_act_outside_a_role,
    may_count,
    one_role_world,
)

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
# A body may hold any key, and the names of the helper's own parameters are keys like any other.
@example(bodies=[{"self": None, "record_type": 1}])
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


@given(file=files_with_an_act_outside_a_role())
def test_each_record_of_a_file_with_an_act_outside_a_role_is_judged_on_its_own(
    file: DrawnFile,
) -> None:
    with (
        tempfile.TemporaryDirectory() as folder,
        one_role_world(Path(folder), file.role) as org,
    ):
        sent = org.send(*file.acts)

        verdicts = org.verdicts()

    # A refused act takes no other record of its file with it (UC-10 E23.2).
    counted = [verdicts[record][0] is Verdict.COUNTS for record in sent]
    assert counted == [may_count(act, file.role) for act in file.acts]
    # The strategy promises an act outside the role, or this kind of file would test nothing.
    assert not all(counted)


def _only_file(store: HalfWritingStore) -> tuple[str, bytes]:
    ((path, content),) = store.files.items()
    return path, content
