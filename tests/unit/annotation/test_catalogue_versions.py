"""The rules of pacha.annotation.versions: which version counts, and when two wordings agree."""

import datetime as dt
import random
import unicodedata
import uuid

from hypothesis import given
from hypothesis import strategies as st

from pacha.annotation.versions import CatalogueVersion, chain_of, holds_wording, normal_wording
from pacha.shared_kernel.enumerations import InterfaceLanguage
from pacha.shared_kernel.identifiers import RecordId
from pacha.shared_kernel.values import ArrivalKey, MultilingualText

_START = dt.datetime(2030, 1, 1, tzinfo=dt.UTC)


def _record(number: int) -> RecordId:
    return RecordId(uuid.UUID(int=number))


def _version(
    record: int, supersedes: int | None, *, minute: int | None, counts: bool = True
) -> CatalogueVersion:
    arrival = (
        None
        if minute is None
        else ArrivalKey(_START + dt.timedelta(minutes=minute), _record(record))
    )
    return CatalogueVersion(
        _record(record),
        1,
        None if supersedes is None else _record(supersedes),
        arrival,
        counts=counts,
    )


def _records(chain: tuple[CatalogueVersion, ...]) -> list[int]:
    return [version.record.int for version in chain]


def test_of_two_changes_of_one_version_the_one_that_arrived_first_counts() -> None:
    versions = [
        _version(1, None, minute=1),
        _version(2, 1, minute=5),
        _version(3, 1, minute=3),
    ]

    assert _records(chain_of(versions)) == [1, 3]


def test_a_waiting_change_shows_on_top_of_the_version_that_arrived_last() -> None:
    versions = [_version(1, None, minute=1), _version(2, 1, minute=2), _version(3, 2, minute=None)]

    assert _records(chain_of(versions)) == [1, 2, 3]


def test_a_waiting_change_of_an_overtaken_version_stays_out() -> None:
    versions = [
        _version(1, None, minute=1),
        _version(2, 1, minute=2),
        _version(3, 1, minute=None),
    ]

    assert _records(chain_of(versions)) == [1, 2]


def test_a_version_judged_not_to_count_leaves_the_one_it_replaced_in_place() -> None:
    versions = [_version(1, None, minute=1), _version(2, 1, minute=2, counts=False)]

    assert _records(chain_of(versions)) == [1]


def test_no_chain_starts_without_a_creation_that_counts() -> None:
    assert not chain_of([_version(2, 1, minute=2), _version(1, None, minute=1, counts=False)])


def test_a_version_that_names_itself_as_replaced_ends_the_chain() -> None:
    versions = [_version(1, None, minute=1), _version(2, 1, minute=2), _version(1, 2, minute=3)]

    assert _records(chain_of(versions)) == [1, 2]


@given(
    minutes=st.lists(st.integers(min_value=2, max_value=50), min_size=1, max_size=6, unique=True),
    order=st.randoms(use_true_random=False),
)
def test_the_chain_is_the_same_whatever_order_the_file_reads_the_versions(
    minutes: list[int], order: random.Random
) -> None:
    rivals = [_version(10 + i, 1, minute=m) for i, m in enumerate(minutes)]
    versions = [_version(1, None, minute=1), *rivals]
    shuffled = list(versions)
    order.shuffle(shuffled)

    chain = chain_of(shuffled)

    first = min(rivals, key=lambda v: v.arrival or ArrivalKey(_START, v.record))
    assert chain == chain_of(versions)
    assert _records(chain) == [1, first.record.int]


def _spanish(text: str, english: str | None = None) -> MultilingualText:
    translations = {} if english is None else {InterfaceLanguage.ENGLISH: english}
    return MultilingualText(text, InterfaceLanguage.SPANISH, translations)


def test_a_wording_holds_a_text_that_differs_only_in_case_and_spaces() -> None:
    assert holds_wording(_spanish("pale spectacle marks"), "  Pale   SPECTACLE marks ")


def test_a_wording_holds_the_text_of_its_translation() -> None:
    assert holds_wording(_spanish("marcas de anteojos", "spectacle marks"), "Spectacle marks")


def test_a_wording_holds_a_text_whose_accent_is_written_as_a_separate_mark() -> None:
    # «é» as one character and as «e» followed by the combining acute accent, U+0301.
    assert holds_wording(_spanish("oreja rasgada \u00e9"), "oreja rasgada e\u0301")


@given(st.text(alphabet="aeinouAEINOUáéíñóúÁÉÍÑÓÚüÜ ", min_size=1, max_size=12))
def test_the_compared_form_ignores_the_unicode_form_of_accents(text: str) -> None:
    decomposed = unicodedata.normalize("NFD", text)

    assert normal_wording(decomposed) == normal_wording(unicodedata.normalize("NFC", text))


def test_a_wording_does_not_hold_a_text_with_another_word() -> None:
    assert not holds_wording(_spanish("pale spectacle marks"), "pale spectacle mark")


@given(
    words=st.lists(
        st.text(alphabet="abcxyzéÄßÑ", min_size=1, max_size=8),
        min_size=1,
        max_size=4,
    ),
    gaps=st.lists(st.sampled_from([" ", "  ", "\t"]), min_size=4, max_size=4),
)
def test_the_compared_form_ignores_spacing_and_letter_case(
    words: list[str], gaps: list[str]
) -> None:
    spaced = f"{gaps[0]}{gaps[1].join(words)}{gaps[2]}"

    assert normal_wording(spaced.upper()) == normal_wording(" ".join(words).upper())
    assert normal_wording(normal_wording(spaced)) == normal_wording(spaced)
