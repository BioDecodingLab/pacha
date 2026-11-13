"""Tests of the names check of D-1082, with invented names only."""

import io
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from tools.names_check import (
    BINARY_SNIFF_BYTES,
    NAMES_FILE_VARIABLE,
    Finding,
    NamesFileError,
    check_file,
    find_names,
    fold_words,
    load_digests,
    main,
    name_digest,
)

INVENTED = ("Fundación Ejemplo", "Ana Ficticia", "Zorroverde")


@pytest.fixture
def digests() -> frozenset[str]:
    return frozenset(name_digest(name) for name in INVENTED)


@pytest.fixture
def names_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "names.sha256"
    path.write_text("# invented names\n\n" + "\n".join(name_digest(n) for n in INVENTED) + "\n")
    monkeypatch.setenv(NAMES_FILE_VARIABLE, str(path))
    return path


def test_folding_drops_accents_case_and_separators() -> None:
    words = [word.text for word in fold_words("FundaciónEjemplo, fundacion_ejemplo; HTMLParser 42")]

    assert words == ["fundacion", "ejemplo", "fundacion", "ejemplo", "html", "parser", "42"]


def test_folding_keeps_letters_and_digits_together(digests: frozenset[str]) -> None:
    words = [word.text for word in fold_words("sha256:9fca095e Zorroverde2")]

    assert words == ["sha256", "9fca095e", "zorroverde2"]
    assert not find_names("hash = 'a1zorroverde9'", digests, "uv.lock")


def test_folding_counts_lines() -> None:
    words = fold_words("one\n\ntwo three\nfour")

    assert [word.line for word in words] == [1, 3, 3, 4]


@pytest.mark.parametrize(
    "text",
    [
        "Built with the Fundación Ejemplo.",
        "built with the FUNDACION   ejemplo",
        "owner = 'fundacion_ejemplo'",
        "class FundacionEjemplo: ...",
        "Fundación\nEjemplo",
    ],
)
def test_a_forbidden_name_is_found_in_every_spelling(text: str, digests: frozenset[str]) -> None:
    findings = find_names(text, digests, "page.md")

    assert [finding.words for finding in findings] == [2]


def test_one_word_of_a_longer_name_is_not_forbidden(digests: frozenset[str]) -> None:
    assert not find_names("an example of a fundación", digests, "page.md")


def test_a_finding_names_its_place_without_the_name() -> None:
    line = Finding("docs/page.md", 12, 2).describe()

    assert line == "docs/page.md:12: a forbidden name of 2 words (D-1082)"
    assert "Ejemplo" not in line


def test_a_name_in_a_path_is_found(tmp_path: Path, digests: frozenset[str]) -> None:
    path = tmp_path / "zorroverde_notes.txt"
    path.write_text("nothing here\n")

    findings = check_file(path, digests)

    assert findings == [Finding(str(path), 0, 1)]
    assert findings[0].describe().endswith("(its path): a forbidden name of 1 word (D-1082)")


def test_a_file_that_is_not_utf8_is_still_searched(tmp_path: Path, digests: frozenset[str]) -> None:
    path = tmp_path / "legacy.txt"
    path.write_bytes(b"\xff\xfe Ana Ficticia\n")

    assert [finding.line for finding in check_file(path, digests)] == [1]


def test_the_contents_of_a_binary_file_are_skipped(tmp_path: Path, digests: frozenset[str]) -> None:
    path = tmp_path / "logo.png"
    path.write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR Ana Ficticia\n")

    assert check_file(path, digests) == []


def test_the_path_of_a_binary_file_is_still_searched(
    tmp_path: Path, digests: frozenset[str]
) -> None:
    path = tmp_path / "zorroverde.png"
    path.write_bytes(b"\x00\x01\x02")

    assert check_file(path, digests) == [Finding(str(path), 0, 1)]


@pytest.mark.parametrize(
    ("nul_at", "lines"), [(BINARY_SNIFF_BYTES - 1, []), (BINARY_SNIFF_BYTES, [2])]
)
def test_a_file_is_binary_only_when_its_first_bytes_hold_a_nul(
    tmp_path: Path, digests: frozenset[str], nul_at: int, lines: list[int]
) -> None:
    path = tmp_path / "notes.txt"
    path.write_bytes(b"a" * nul_at + b"\x00\nAna Ficticia\n")

    assert [finding.line for finding in check_file(path, digests)] == lines


def test_load_digests_skips_comments_and_blank_lines(names_file: Path) -> None:
    assert len(load_digests(names_file)) == len(INVENTED)


def test_load_digests_refuses_a_line_that_is_no_digest(tmp_path: Path) -> None:
    path = tmp_path / "names.sha256"
    path.write_text("Ana Ficticia\n")

    with pytest.raises(NamesFileError, match=r"names\.sha256:1 is not a SHA-256 digest"):
        load_digests(path)


def test_a_name_without_letters_has_no_digest() -> None:
    with pytest.raises(ValueError, match="at least one letter"):
        name_digest(" -- ")


def test_main_fails_on_a_file_with_a_name(
    tmp_path: Path, names_file: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clean = tmp_path / "clean.md"
    clean.write_text("The organisation keeps its cameras.\n")
    named = tmp_path / "named.md"
    named.write_text("Line one.\nAna Ficticia answers.\n")

    assert main([str(clean)]) == 0
    assert main([str(clean), str(named)]) == 1
    assert (
        capsys.readouterr().out.splitlines()[-1]
        == f"{named}:2: a forbidden name of 2 words (D-1082)"
    )
    assert names_file.exists()


def test_main_stops_when_the_file_of_digests_is_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv(NAMES_FILE_VARIABLE, str(tmp_path / "absent.sha256"))

    assert main([]) == 2
    assert NAMES_FILE_VARIABLE in capsys.readouterr().out


def test_main_prints_the_digest_of_each_name(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO("Ana Ficticia\n\nZorroverde\n"))

    assert main(["--digest"]) == 0
    assert capsys.readouterr().out.split() == [
        name_digest("Ana Ficticia"),
        name_digest("Zorroverde"),
    ]


_LETTERS = st.text(alphabet="abcdefghijklmnopqrstuvwxyzáéíóúñ", min_size=2, max_size=8)
_SEPARATORS = st.sampled_from([" ", "_", "-", ", ", "\n", " (", ") "])


@given(
    name=st.lists(_LETTERS, min_size=1, max_size=4),
    before=st.lists(_LETTERS, max_size=6),
    after=st.lists(_LETTERS, max_size=6),
    separator=_SEPARATORS,
    upper=st.booleans(),
)
def test_a_name_is_found_wherever_it_sits(
    name: list[str], before: list[str], after: list[str], separator: str, *, upper: bool
) -> None:
    spelled = separator.join(name)
    text = " ".join([*before, spelled.upper() if upper else spelled, *after])

    findings = find_names(text, frozenset({name_digest(" ".join(name))}), "text")

    assert any(finding.words == len(name) for finding in findings)


@given(text=st.text(alphabet="bcdfghjklmnpqrstvwxz .,\n", max_size=200))
def test_a_text_without_vowels_never_holds_an_invented_name(text: str) -> None:
    digests = frozenset(name_digest(name) for name in INVENTED)

    assert not find_names(text, digests, "text")
