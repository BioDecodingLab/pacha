"""in_der_order puts the certificates of a notary's answer in DER order and changes nothing else.

Four notaries of PACHA's list send their certificates out of the ascending order that DER asks
of a SET OF (X.690, 11.6), and rfc3161-client refuses such an answer. These tests build answers
byte by byte, with invented contents in place of real certificates, so each case shows which
bytes move and which stay.
"""

import hypothesis.strategies as st
from hypothesis import given

from pacha.synchronisation.adapters.notaries import in_der_order

SIGNED_DATA: bytes = bytes.fromhex("2a864886f70d010702")
"""The object identifier of a SignedData, which a TimeStampToken holds (RFC 5652, 5.1)."""

# Four invented members whose lengths take one, two and three bytes, so DER orders them empty,
# short, medium and long, whatever their contents.
EMPTY = bytes([0x30, 0x00])
SHORT = bytes([0x30, 0x03]) + b"zzz"
MEDIUM = bytes([0x30, 0x81, 0xC8]) + b"m" * 200
LONG = bytes([0x30, 0x82, 0x01, 0x2C]) + b"a" * 300


def _tlv(tag: int, content: bytes) -> bytes:
    size = len(content)
    if size < 0x80:  # DER writes a length under 128 in one byte.
        return bytes([tag, size]) + content
    length = size.to_bytes((size.bit_length() + 7) // 8, "big")
    return bytes([tag, 0x80 | len(length)]) + length + content


SIGNER_INFO: bytes = _tlv(0x30, b"signer info")
"""An invented signer info, the set's one member, since a token carries one signature only.

RFC 3161, 2.4.2, forbids a token any signature but its notary's.
"""


def _answer(
    certificates: bytes | None,
    *,
    crls: bytes | None = None,
    signer_infos: bytes = SIGNER_INFO,
) -> bytes:
    """Build a TimeStampResp whose SignedData carries the given certificate set's content."""
    fields = [
        _tlv(0x02, b"\x03"),
        # An empty SET of digest algorithms takes two bytes, the shortest element there is.
        _tlv(0x31, b""),
        _tlv(0x30, _tlv(0x06, b"\x2a\x03") + _tlv(0xA0, _tlv(0x04, b"tst info"))),
    ]
    if certificates is not None:
        fields.append(_tlv(0xA0, certificates))
    if crls is not None:
        fields.append(_tlv(0xA1, crls))
    fields.append(_tlv(0x31, signer_infos))
    token = _tlv(0x30, _tlv(0x06, SIGNED_DATA) + _tlv(0xA0, _tlv(0x30, b"".join(fields))))
    status = _tlv(0x30, _tlv(0x02, b"\x00"))
    return _tlv(0x30, status + token)


def test_certificates_out_of_der_order_come_back_in_der_order() -> None:
    answer = _answer(LONG + SHORT + MEDIUM + EMPTY)

    assert in_der_order(answer) == _answer(EMPTY + SHORT + MEDIUM + LONG)


def test_members_of_one_length_come_back_in_the_order_of_their_bytes() -> None:
    later = bytes([0x30, 0x03]) + b"abd"
    earlier = bytes([0x30, 0x03]) + b"abc"

    assert in_der_order(_answer(later + earlier)) == _answer(earlier + later)


def test_an_answer_in_der_order_comes_back_unchanged() -> None:
    answer = _answer(SHORT + MEDIUM + LONG)

    assert in_der_order(answer) == answer


def test_an_answer_without_certificates_comes_back_unchanged() -> None:
    # The SignedData's fourth field is then the set of signer infos, or the CRLs.
    for answer in (_answer(None), _answer(None, crls=LONG + SHORT)):
        assert in_der_order(answer) == answer


def test_signer_infos_out_of_der_order_come_back_unchanged() -> None:
    # Without certificates, the SignedData's fourth field is its set of signer infos. in_der_order
    # moves only certificates, so these two invented members keep their order for rfc3161-client.
    answer = _answer(None, signer_infos=LONG + SHORT)

    assert in_der_order(answer) == answer


def test_a_refusal_without_a_token_comes_back_unchanged() -> None:
    # A TimeStampResp that holds only its PKIStatusInfo, status «rejection» (RFC 3161, 2.4.2).
    refusal = bytes([0x30, 0x05, 0x30, 0x03, 0x02, 0x01, 0x02])

    assert in_der_order(refusal) == refusal


def test_a_certificate_set_that_does_not_split_comes_back_unchanged() -> None:
    # The last member says it holds five bytes, and the set ends after one.
    answer = _answer(LONG + SHORT + bytes([0x30, 0x05]) + b"z")

    assert in_der_order(answer) == answer


def test_a_stray_byte_after_the_last_certificate_leaves_the_answer_unchanged() -> None:
    # One byte cannot hold both a tag and a length, so the set does not split, and the stray
    # byte stays for rfc3161-client to refuse.
    answer = _answer(LONG + SHORT + b"z")

    assert in_der_order(answer) == answer


def test_a_certificate_of_indefinite_length_leaves_the_answer_unchanged() -> None:
    # BER's indefinite length, 0x80, ends at two zero bytes; DER forbids it (X.690, 10.1). Read
    # as a length of 128, the 128 bytes after it would split.
    answer = _answer(bytes([0x30, 0x80]) + _tlv(0x04, b"i" * 126) + bytes([0x00, 0x00]))

    assert in_der_order(answer) == answer


def test_a_certificate_with_65_length_bytes_leaves_the_answer_unchanged() -> None:
    # The length byte 0xC1 counts its length bytes in all seven low bits (X.690, 8.1.3.5), here
    # 65, so the certificate claims more bytes than the answer holds. Read with six bits, the
    # same byte would count one length byte, and the set would split into two members.
    answer = _answer(bytes([0x30, 0xC1, 0x01]) + b"z" + SHORT)

    assert in_der_order(answer) == answer


def test_answers_of_one_or_no_byte_come_back_unchanged() -> None:
    assert in_der_order(b"") == b""
    assert in_der_order(b"\x30") == b"\x30"


@given(cut=st.integers(min_value=0, max_value=len(_answer(LONG + SHORT + MEDIUM)) - 1))
def test_a_cut_answer_comes_back_unchanged(cut: int) -> None:
    answer = _answer(LONG + SHORT + MEDIUM)[:cut]

    assert in_der_order(answer) == answer


@given(order=st.permutations([SHORT, MEDIUM, LONG]))
def test_every_order_of_the_certificates_gives_the_same_answer(order: list[bytes]) -> None:
    assert in_der_order(_answer(b"".join(order))) == _answer(SHORT + MEDIUM + LONG)


@given(answer=st.binary(max_size=600))
def test_any_bytes_come_back_as_the_same_bytes_in_some_order(answer: bytes) -> None:
    ordered = in_der_order(answer)

    assert sorted(ordered) == sorted(answer)
    assert in_der_order(ordered) == ordered
