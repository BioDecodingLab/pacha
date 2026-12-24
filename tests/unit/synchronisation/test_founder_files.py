"""The commitment that a shared folder holds, read from the founder's first files (UC-44 main.3).

Each test sends a founder's files into a fake cloud store with the core's own writer, damages or
adds some of them, and reads the text as a computer does that holds no record of the organisation.
The rule comes from D-954, D-959 and the ruling of 23 December 2026 under D-1114.
"""

import uuid
from collections.abc import Callable
from typing import Final

import pytest
from hypothesis import example, given
from hypothesis import strategies as st

from pacha.shared_kernel.identifiers import OrganisationId
from pacha.shared_kernel.record_files import write_record_file
from pacha.shared_kernel.records import Record, decode_record, encode_record
from pacha.synchronisation import records
from pacha.synchronisation.blanked_lines import blank_records
from pacha.synchronisation.file_parts import record_lines_of
from pacha.synchronisation.founder_files import FILES_READ, commitment_in
from pacha.synchronisation.ports import CloudStoreError
from tests.support.founder_files import FounderFiles
from tests.support.network_drive import record_of, with_broken_signature
from tests.support.records import sample_record, signer_for_test
from tests.support.synchronisation import FakeCloudStore

_ORGANISATION: Final = OrganisationId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f607101"))
_OTHER: Final = OrganisationId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f607102"))
_ROOT: Final = "Drive/own/PACHA · Invented Cloud Forest Group"
_TEXT: Final = "Guardo en reserva a las personas que vea en las fotos."
_LATER_TEXT: Final = "Guardo en reserva a las personas que vea en las fotos y los videos."
_FORGED_TEXT: Final = "Acepto publicar todas las fotos."


def _founder() -> FounderFiles:
    return FounderFiles(FakeCloudStore(), _ROOT, _ORGANISATION)


def _read(founder: FounderFiles) -> str:
    return commitment_in(
        founder.cloud, founder.shared_folder, _ORGANISATION, founder.signer.public_key()
    )


def _commitment(
    founder: FounderFiles, text: str, organisation: OrganisationId = _ORGANISATION
) -> Record:
    body = records.ConfidentialityCommitmentBody(organisation=organisation, text=text)
    return record_of(founder.signer, records.CONFIDENTIALITY_COMMITMENT, body)


def _send(founder: FounderFiles, *texts: str) -> str:
    """Send the founder's next file, with a record of another type before its commitments."""
    commitments = [_commitment(founder, text) for text in texts]
    return founder.send([sample_record(founder.signer.key), *commitments])


def _remove(founder: FounderFiles, path: str) -> None:
    del founder.cloud.files[path]


def _cut_short(founder: FounderFiles, path: str) -> None:
    founder.cloud.files[path] = founder.cloud.files[path][:-40]


def _delete_a_line(founder: FounderFiles, path: str) -> None:
    first, _deleted, *rest = founder.cloud.files[path].splitlines(keepends=True)
    founder.cloud.files[path] = b"".join([first, *rest])


def _break_the_signature(founder: FounderFiles, path: str) -> None:
    founder.cloud.files[path] = with_broken_signature(founder.cloud.files[path])


def _spoil_the_stamps(founder: FounderFiles, path: str) -> None:
    """Put a number among the stamps, which the signature leaves out and the check passes over."""
    sent = founder.cloud.files[path]
    spoiled = sent.replace(b'"stamps":[]', b'"stamps":[1]')
    assert spoiled != sent
    founder.cloud.files[path] = spoiled


_LOSSES: Final = [
    pytest.param(_remove, id="missing"),
    pytest.param(_cut_short, id="cut short"),
    pytest.param(_delete_a_line, id="a line deleted"),
    pytest.param(_break_the_signature, id="signature broken"),
    pytest.param(_spoil_the_stamps, id="stamps that do not read"),
]


@given(
    texts=st.lists(
        st.lists(st.sampled_from([_TEXT, _LATER_TEXT]), max_size=2), min_size=1, max_size=23
    ),
    damaged=st.none() | st.integers(min_value=1, max_value=23),
)
# Without file 1, no fingerprint ties file 2 to its place, so the reading must stop before it.
@example(texts=[[], [_TEXT]], damaged=1)
def test_the_text_is_the_last_one_of_the_unbroken_series_up_to_file_20(
    texts: list[list[str]], damaged: int | None
) -> None:
    founder = _founder()
    # Each text carries the number of its file, so no two files hold the same one.
    numbered = [[f"{text} {number}" for text in held] for number, held in enumerate(texts, 1)]
    paths = [_send(founder, *held) for held in numbered]
    unbroken = numbered[:FILES_READ]
    stops_early = damaged is not None and damaged <= len(unbroken)
    if damaged is not None and damaged <= len(paths):
        _break_the_signature(founder, paths[damaged - 1])
        unbroken = unbroken[: damaged - 1]
    written = [text for held in unbroken for text in held]

    if stops_early and not written:
        with pytest.raises(CloudStoreError):
            _read(founder)
    else:
        assert _read(founder) == (written[-1] if written else "")


@pytest.mark.parametrize(
    ("in_file_20", "read"),
    [pytest.param([_TEXT], _TEXT, id="after file 20"), pytest.param([], "", id="alone")],
)
def test_a_text_in_file_21_reaches_her_only_with_the_first_exchange(
    in_file_20: list[str], read: str
) -> None:
    founder = _founder()
    for _ in range(19):
        _send(founder)
    _send(founder, *in_file_20)
    _send(founder, _LATER_TEXT)

    assert _read(founder) == read


def test_a_missing_file_20_shows_when_the_folder_holds_file_21() -> None:
    founder = _founder()
    paths = [_send(founder) for _ in range(FILES_READ + 1)]
    _remove(founder, paths[FILES_READ - 1])

    with pytest.raises(CloudStoreError, match="file 20 of the founder's series"):
        _read(founder)


def test_a_folder_without_a_file_of_the_founder_stops_the_reading_with_an_error() -> None:
    founder = _founder()
    _send(FounderFiles(founder.cloud, _ROOT, _ORGANISATION))

    # The folder opened through the founding record in her first file, so the file is lost. A
    # storage that denies the folder of records lists none of its files either.
    with pytest.raises(CloudStoreError, match="file 1 of the founder's series"):
        _read(founder)


def test_a_file_outside_the_folder_of_records_counts_for_nothing() -> None:
    founder = _founder()
    _send(founder)
    path = _send(founder, _TEXT)
    elsewhere = path.replace("/records/", "/people/")
    founder.cloud.files[elsewhere] = founder.cloud.files.pop(path)

    assert _read(founder) == ""


def test_a_folder_whose_founder_wrote_no_text_gives_the_empty_one() -> None:
    founder = _founder()
    _send(founder)
    # Another member's computer sends more files than the founder's, and the folder holds a file
    # of no computer. Neither shows that a file of the founder is missing.
    member = FounderFiles(founder.cloud, _ROOT, _ORGANISATION)
    for _ in range(3):
        _send(member, _FORGED_TEXT)
    founder.cloud.write_file(f"{founder.shared_folder}/records/2030-01-07/notes.txt", b"notes")

    assert _read(founder) == ""


def test_a_file_that_another_key_signed_under_the_founders_name_counts_for_nothing() -> None:
    founder = _founder()
    _send(founder)
    lines = [encode_record(_commitment(founder, _FORGED_TEXT))]
    # The forger signs with a key of his own, which his first line must name, and gives the file
    # the name of the founder's second one.
    forger = signer_for_test()
    first = founder.next_first_line().model_copy(update={"key": forger.key})
    forged = write_record_file(first, lines, forger)
    founder.cloud.write_file(founder.path_of(2, first_in_order=True), forged.content)
    _send(founder, _TEXT)

    assert _read(founder) == _TEXT


@pytest.mark.parametrize(
    "elsewhere",
    [
        pytest.param({"folder": f"{_ROOT}/coordinators"}, id="the coordinators' folder"),
        pytest.param({"folder": "Drive/unshared"}, id="a folder whose name ends alike"),
        pytest.param({"organisation": _OTHER}, id="another organisation"),
        pytest.param({"number": 3}, id="another number"),
        pytest.param({"previous": "0" * 64}, id="another previous file"),
    ],
)
def test_a_file_that_the_founder_signed_for_another_place_counts_for_nothing(
    elsewhere: dict[str, object],
) -> None:
    founder = _founder()
    _send(founder)
    first = founder.next_first_line().model_copy(update=elsewhere)
    lines = [encode_record(_commitment(founder, _FORGED_TEXT))]
    # Someone copies the file into the shared folder under the name of the founder's second file.
    copied = write_record_file(first, lines, founder.signer)
    founder.cloud.write_file(founder.path_of(2, first_in_order=True), copied.content)
    _send(founder, _TEXT)

    assert _read(founder) == _TEXT


def test_of_two_files_of_one_number_that_count_the_first_in_path_order_is_taken() -> None:
    founder = _founder()
    _send(founder)
    lines = [encode_record(_commitment(founder, _TEXT))]
    # A computer restored from a backup sends a number again (UC-10 E12).
    earlier = write_record_file(founder.next_first_line(), lines, founder.signer)
    founder.cloud.write_file(founder.path_of(2, first_in_order=True), earlier.content)
    _send(founder, _LATER_TEXT)

    assert _read(founder) == _TEXT


def test_a_first_line_may_name_the_shared_folder_without_its_path() -> None:
    founder = _founder()
    first = founder.next_first_line().model_copy(update={"folder": "shared"})
    lines = [encode_record(_commitment(founder, _TEXT))]
    written = write_record_file(first, lines, founder.signer)
    founder.cloud.write_file(founder.path_of(1), written.content)

    assert _read(founder) == _TEXT


def _change_the_text(founder: FounderFiles, path: str) -> None:
    """Change the file's last commitment, as a member with a text editor can."""
    sent = founder.cloud.files[path]
    changed = sent.replace(_LATER_TEXT.encode(), _FORGED_TEXT.encode())
    assert changed != sent
    founder.cloud.files[path] = changed


def _blank(founder: FounderFiles, path: str, kind: str) -> None:
    """Take the bodies of the file's records of one type, in the form that an act leaves."""
    sent = founder.cloud.files[path]
    blanked = blank_records(sent, lambda record: record.type == kind)
    assert blanked != sent
    founder.cloud.files[path] = blanked


def _blank_the_text(founder: FounderFiles, path: str) -> None:
    _blank(founder, path, records.CONFIDENTIALITY_COMMITMENT)


def test_a_text_whose_line_someone_changed_leaves_the_text_before_it() -> None:
    founder = _founder()
    path = _send(founder, _TEXT, _LATER_TEXT)
    _change_the_text(founder, path)

    assert _read(founder) == _TEXT


@pytest.mark.parametrize("edit", [_change_the_text, _blank_the_text])
def test_the_only_text_edited_stops_the_reading_with_an_error(
    edit: Callable[[FounderFiles, str], None],
) -> None:
    founder = _founder()
    _send(founder)
    path = _send(founder, _LATER_TEXT)
    _send(founder)
    edit(founder, path)

    with pytest.raises(CloudStoreError, match="file 2 of the founder's series"):
        _read(founder)


def _blank_the_other_record(founder: FounderFiles, path: str) -> None:
    """Blank the records beside the file's commitments, as a coordinator's act does."""
    _blank(founder, path, sample_record(founder.signer.key).type)


def test_a_record_that_an_act_blanked_shows_no_loss_of_a_text() -> None:
    founder = _founder()
    path = _send(founder)
    _blank_the_other_record(founder, path)

    assert _read(founder) == ""


@pytest.mark.parametrize("text_first", [False, True], ids=["text after it", "text before it"])
def test_a_record_that_an_act_blanked_hides_no_edit_of_the_only_text(*, text_first: bool) -> None:
    founder = _founder()
    _send(founder)
    held = [sample_record(founder.signer.key), _commitment(founder, _LATER_TEXT)]
    path = founder.send(held[::-1] if text_first else held)
    _blank_the_other_record(founder, path)
    _change_the_text(founder, path)

    with pytest.raises(CloudStoreError, match="file 2 of the founder's series"):
        _read(founder)


def _disguise_the_text(founder: FounderFiles, path: str) -> None:
    """Rewrite the file's one commitment as a message that an act blanked, which hides the edit."""
    sent = founder.cloud.files[path]
    line = record_lines_of(sent)[-1]
    message = decode_record(line).model_copy(update={"type": records.MESSAGE, "body": {}})
    founder.cloud.files[path] = sent.replace(line, encode_record(message))


def _copy_that_sorts_first(founder: FounderFiles, path: str) -> str:
    """Copy the founder's last file under an earlier name, and give the path of the copy.

    A computer that holds the original of a harmed file sends it again under a later name, and the
    harmed copy stays in the folder (UC-10 E13, E16).
    """
    earlier = founder.path_of(len(founder.sent), first_in_order=True)
    founder.cloud.files[earlier] = founder.cloud.files[path]
    return earlier


@pytest.mark.parametrize("act", [False, True], ids=["whole file", "file with a blanked record"])
@pytest.mark.parametrize(
    "harm", [_spoil_the_stamps, _change_the_text, _blank_the_text, _disguise_the_text]
)
def test_a_harmed_copy_that_sorts_first_hides_no_sound_file(
    harm: Callable[[FounderFiles, str], None], *, act: bool
) -> None:
    founder = _founder()
    _send(founder)
    path = _send(founder, _LATER_TEXT)
    if act:
        # The computer that repairs the file sends it without the blanked record (UC-10 V7).
        _blank_the_other_record(founder, path)
    harm(founder, _copy_that_sorts_first(founder, path))

    assert _read(founder) == _LATER_TEXT


def test_a_copy_edited_before_an_act_hides_no_file_that_the_act_blanked() -> None:
    founder = _founder()
    others = [sample_record(founder.signer.key) for _ in range(2)]
    path = founder.send([*others, _commitment(founder, _LATER_TEXT)])
    _change_the_text(founder, _copy_that_sorts_first(founder, path))
    _blank_the_other_record(founder, path)

    # The edited copy has one changed line, and the sound one has two.
    assert _read(founder) == _LATER_TEXT


def test_of_two_edited_copies_of_one_file_the_least_changed_is_taken() -> None:
    founder = _founder()
    path = _send(founder, _TEXT, _LATER_TEXT)
    _blank_the_text(founder, _copy_that_sorts_first(founder, path))
    _change_the_text(founder, path)

    # The first copy lost both texts, and the second still holds the text before the edited line.
    assert _read(founder) == _TEXT


def _of_another_organisation(founder: FounderFiles) -> Record:
    return _commitment(founder, _FORGED_TEXT, _OTHER)


def _of_another_type(founder: FounderFiles) -> Record:
    return _commitment(founder, _FORGED_TEXT).model_copy(update={"type": records.MESSAGE})


def _with_a_blank_text(founder: FounderFiles) -> Record:
    sound = _commitment(founder, _FORGED_TEXT)
    return sound.model_copy(update={"body": {**sound.body, "text": " "}})


@pytest.mark.parametrize(
    "later",
    [
        pytest.param(_of_another_organisation, id="another organisation"),
        pytest.param(_of_another_type, id="another type of record"),
        pytest.param(_with_a_blank_text, id="a blank text"),
    ],
)
def test_a_later_record_that_is_no_commitment_of_the_organisation_leaves_the_text(
    later: Callable[[FounderFiles], Record],
) -> None:
    founder = _founder()
    founder.send([_commitment(founder, _TEXT), later(founder)])

    assert _read(founder) == _TEXT


def test_a_commitment_that_does_not_read_hides_no_later_one_of_its_file() -> None:
    founder = _founder()
    founder.send([_with_a_blank_text(founder), _commitment(founder, _TEXT)])

    assert _read(founder) == _TEXT


@pytest.mark.parametrize("lose", _LOSSES)
def test_a_lost_file_before_every_text_stops_the_reading_with_an_error(
    lose: Callable[[FounderFiles, str], None],
) -> None:
    founder = _founder()
    _send(founder)
    lost = _send(founder)
    _send(founder, _TEXT)
    lose(founder, lost)

    # An empty text here would let her accept a commitment that she never saw.
    with pytest.raises(CloudStoreError, match="file 2 of the founder's series"):
        _read(founder)


@pytest.mark.parametrize("damage", [_cut_short, _break_the_signature, _spoil_the_stamps])
def test_a_damaged_last_file_without_a_text_before_it_stops_the_reading_with_an_error(
    damage: Callable[[FounderFiles, str], None],
) -> None:
    founder = _founder()
    _send(founder)
    damage(founder, _send(founder, _TEXT))

    with pytest.raises(CloudStoreError, match="file 2 of the founder's series"):
        _read(founder)


def test_the_error_names_the_first_file_that_someone_harmed() -> None:
    founder = _founder()
    for _ in range(2):
        _change_the_text(founder, _send(founder, _LATER_TEXT))
    _break_the_signature(founder, _send(founder))

    with pytest.raises(CloudStoreError, match="file 1 of the founder's series"):
        _read(founder)


@pytest.mark.parametrize("lose", _LOSSES)
def test_a_lost_file_after_a_text_leaves_that_text(
    lose: Callable[[FounderFiles, str], None],
) -> None:
    founder = _founder()
    _send(founder, _TEXT)
    lost = _send(founder)
    _send(founder, _LATER_TEXT)
    lose(founder, lost)

    assert _read(founder) == _TEXT
