//! The check of a record file, which Synchronisation and membership runs on every file that
//! arrives (ADR-0010, D-1046).
//!
//! A record file is JSON Lines with three parts (D-581):
//!
//! 1. a signed first line: the format version, the organisation, the folder, the computer's
//!    key, the file's number in that computer's series and the fingerprint of its previous
//!    file;
//! 2. one line per record, as the writer saved it;
//! 3. a last line with the fingerprint of each record, the computer's Ed25519 signature and
//!    the notaries' time stamps.
//!
//! The signature covers the first line as written, then the fingerprint of each record, with a
//! line feed between the parts. The SHA-256 of the same bytes is the file's fingerprint, which
//! the next file of the series names. A record's fingerprint is the SHA-256 of its line as
//! written, without the line end (ADR-0031, D-1092), so the check hashes the bytes it reads and
//! never serialises a record again: every computer computes the same fingerprint.
//!
//! The check gives a verdict for the file and one for each record. A file is rejected as a
//! whole when its form, key, signature or place in its series fails. A record whose line no
//! longer matches its fingerprint does not reject the file, because a coordinator may blank an
//! answer and keep its fingerprint, which leaves the author's signature valid (D-953). The
//! caller counts such a record only when a signed blanking explains it, since the check never
//! reads what a record says.
//!
//! The check reads the time stamps only as a field of the last line, outside the signature,
//! and Python verifies them against the notaries' certificates (D-371, D-597).

use std::error::Error;
use std::fmt;
use std::iter::once;

use ed25519_dalek::{Signature, VerifyingKey};
use serde::Deserialize;
use serde::de::IgnoredAny;
use sha2::{Digest, Sha256};

/// The length of an Ed25519 public key, in bytes.
pub const PUBLIC_KEY_LENGTH: usize = 32;

/// The length of a SHA-256 fingerprint, in bytes.
pub const FINGERPRINT_LENGTH: usize = 32;

/// The length of an Ed25519 signature, in bytes.
const SIGNATURE_LENGTH: usize = 64;

/// The only form of the record file that this crate reads (D-581). A file of another form
/// belongs to the adapter that Synchronisation and membership keeps for it (D-1093).
pub const FORMAT_VERSION: u64 = 1;

/// The byte that ends each line of a record file, the last one included.
const LINE_END: u8 = b'\n';

/// The entry code of an accepted file, the first byte of the file's entry in [`to_entries`].
const ACCEPTED: u8 = 0;

/// The Ed25519 public key of the computer that signed a record file.
///
/// The type holds exactly 32 bytes, so the check never meets a key of another length.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct PublicKey([u8; PUBLIC_KEY_LENGTH]);

impl PublicKey {
    /// The key's 32 bytes.
    #[must_use]
    pub fn as_bytes(&self) -> &[u8; PUBLIC_KEY_LENGTH] {
        &self.0
    }
}

impl TryFrom<&[u8]> for PublicKey {
    type Error = KeyLengthError;

    fn try_from(bytes: &[u8]) -> Result<Self, Self::Error> {
        <[u8; PUBLIC_KEY_LENGTH]>::try_from(bytes)
            .map(Self)
            .map_err(|_| KeyLengthError { found: bytes.len() })
    }
}

/// The error of a public key that does not hold 32 bytes.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct KeyLengthError {
    /// The number of bytes the caller gave.
    pub found: usize,
}

impl fmt::Display for KeyLengthError {
    fn fmt(&self, formatter: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(
            formatter,
            "an Ed25519 public key holds {PUBLIC_KEY_LENGTH} bytes, not {}",
            self.found
        )
    }
}

impl Error for KeyLengthError {}

/// A SHA-256 fingerprint: of a record's line as written, or of a record file's signed part
/// (D-1092, D-581).
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Fingerprint(pub [u8; FINGERPRINT_LENGTH]);

impl Fingerprint {
    /// The fingerprint of some bytes: their SHA-256.
    #[must_use]
    pub fn of(bytes: &[u8]) -> Self {
        Self(Sha256::digest(bytes).into())
    }
}

impl TryFrom<&[u8]> for Fingerprint {
    type Error = FingerprintLengthError;

    fn try_from(bytes: &[u8]) -> Result<Self, Self::Error> {
        <[u8; FINGERPRINT_LENGTH]>::try_from(bytes)
            .map(Self)
            .map_err(|_| FingerprintLengthError { found: bytes.len() })
    }
}

/// The error of a fingerprint that does not hold 32 bytes.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct FingerprintLengthError {
    /// The number of bytes the caller gave.
    pub found: usize,
}

impl fmt::Display for FingerprintLengthError {
    fn fmt(&self, formatter: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(
            formatter,
            "a fingerprint holds {FINGERPRINT_LENGTH} bytes, not {}",
            self.found
        )
    }
}

impl Error for FingerprintLengthError {}

/// Why the check rejected a whole file. Each reason names the exception of UC-10 that it
/// answers, so that Synchronisation and membership can tell the coordinators which one it was.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Rejection {
    /// The file breaks the form of D-581 (UC-10 E13, E21):
    ///
    /// - a line is missing or has no line end;
    /// - a line is not the JSON object that D-581 gives it;
    /// - a field is missing, unknown or of another type, the organisation or the folder is
    ///   empty, or the number is 0;
    /// - a key, fingerprint or signature is not written in lower-case hexadecimal;
    /// - the first line breaks the rule of the series: only file number 1 names no predecessor.
    Malformed,
    /// The first line names another format version than 1, so the adapter of that format
    /// reads the file (D-1093).
    UnsupportedFormat,
    /// The last line lists a different number of fingerprints than the file has records, so a
    /// record was added or removed (UC-10 E13).
    RecordCountDiffers,
    /// The first line names a key that is not the SHA-256 of the public key the caller gave
    /// (UC-10 E15).
    KeyDiffers,
    /// The signature is not the one that the key gives to the first line and the list of
    /// fingerprints, or the key is no usable Ed25519 public key (UC-10 E13, E15, E21).
    SignatureInvalid,
    /// The first line names another previous file than the one the caller holds, so the series
    /// forked, or the caller holds a predecessor for the first file of a series (UC-10 E12, E14).
    PreviousDiffers,
}

impl Rejection {
    /// The number that names the reason in the entry of a rejected file (1 to 6).
    #[must_use]
    pub const fn code(self) -> u8 {
        match self {
            Self::Malformed => 1,
            Self::UnsupportedFormat => 2,
            Self::RecordCountDiffers => 3,
            Self::KeyDiffers => 4,
            Self::SignatureInvalid => 5,
            Self::PreviousDiffers => 6,
        }
    }
}

/// The verdict on one record of an accepted file.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum RecordVerdict {
    /// The record's line hashes to the fingerprint that the signed list holds.
    Matches,
    /// The line hashes to another fingerprint than the signed list holds: a coordinator's
    /// blanking (D-953), or an edit that the caller must reject (UC-10 E13).
    Differs,
}

impl RecordVerdict {
    /// The number that names the verdict in a record's entry: 0 for a match, 1 for a
    /// difference.
    #[must_use]
    pub const fn code(self) -> u8 {
        match self {
            Self::Matches => 0,
            Self::Differs => 1,
        }
    }
}

/// One record of an accepted file: its verdict and the fingerprint that the signed list gives
/// it, which the record keeps even when a coordinator blanks its line (D-953).
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct CheckedRecord {
    /// Whether the record's line still hashes to its fingerprint.
    pub verdict: RecordVerdict,
    /// The fingerprint from the signed list.
    pub fingerprint: Fingerprint,
}

/// A file that passed the checks of its form, key, signature and place in its series.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct CheckedFile {
    /// The file's own fingerprint, the SHA-256 of its signed part, which the next file of the
    /// series names as its previous file (D-581).
    pub fingerprint: Fingerprint,
    /// The records in file order, each with its verdict.
    pub records: Vec<CheckedRecord>,
}

/// The format version, which the check reads before the rest of the first line, because a file
/// of another format may hold other fields (D-1093).
#[derive(Deserialize)]
struct FormatOnly {
    format: u64,
}

/// The first line of a file of format 1.
///
/// An unknown field is refused, as the core's model refuses it, so a line with an extra field
/// passes neither reading. The check takes any non-empty text as the organisation, while the
/// core's model requires an organisation identifier: the caller reads the first line before the
/// check, and treats the model's refusal as a malformed file.
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct FirstLine {
    // FormatOnly read the version before this struct; the field stays so that the refusal of
    // unknown fields knows it.
    #[serde(rename = "format")]
    _format: IgnoredAny,
    organisation: String,
    folder: String,
    key: String,
    number: u64,
    // An Option alone takes a missing field for null, and the first file of a series writes
    // null on purpose. This attribute keeps the field required, so a line without it is
    // malformed as in Python's model.
    #[serde(deserialize_with = "Option::deserialize")]
    previous: Option<String>,
}

/// The last line of a file of format 1.
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct LastLine {
    fingerprints: Vec<String>,
    signature: String,
    // The stamps sit outside the signature, because they stamp the file's fingerprint after the
    // signature exists. Python verifies them (D-371, D-597), so the check only requires the
    // field, as a list, in the last line.
    #[serde(rename = "stamps")]
    _stamps: Vec<IgnoredAny>,
}

/// What the check needs from the first line: the computer's key and the previous file.
struct Place {
    key: [u8; FINGERPRINT_LENGTH],
    previous: Option<Fingerprint>,
}

/// What the check needs from the last line: the fingerprints as written, decoded, and the
/// signature.
struct Listing {
    written: Vec<String>,
    fingerprints: Vec<Fingerprint>,
    signature: Signature,
}

/// Check one record file and give its verdict and one for each of its records.
///
/// The check applies these rules in order and stops at the first that fails:
///
/// 1. The first line reads as the form of D-581, and its format version is 1.
/// 2. The first line names the key `public_key` has, the SHA-256 of its 32 bytes.
/// 3. The file ends each line with a line feed, holds at least one record, and its last line
///    reads as the form of D-581.
/// 4. The last line lists one fingerprint for each record line.
/// 5. The Ed25519 signature of the last line verifies, strictly, over the signed part.
/// 6. When the caller holds the previous file of the series, the first line names its
///    fingerprint. The caller passes `None` for the first file of a series and for a file
///    whose predecessor has not arrived, and it checks that file again when the predecessor
///    arrives (UC-10 E14).
///
/// A file that passes gives each record the verdict of its line against its listed fingerprint.
///
/// # Errors
///
/// Returns the [`Rejection`] of the first rule that fails.
pub fn check_record_file(
    content: &[u8],
    public_key: &PublicKey,
    previous: Option<&Fingerprint>,
) -> Result<CheckedFile, Rejection> {
    let first_end = position_of_line_end(content).ok_or(Rejection::Malformed)?;
    let (first_line, rest) = (&content[..first_end], &content[first_end + 1..]);
    let place = read_first_line(first_line)?;
    if place.key != Sha256::digest(public_key.as_bytes()).as_slice() {
        return Err(Rejection::KeyDiffers);
    }
    // Every line ends with a line feed, so the text after the last one is empty. The last
    // line starts after the last line feed of what remains, and the records come before it.
    let body = rest.strip_suffix(&[LINE_END]).ok_or(Rejection::Malformed)?;
    let last_start = body
        .iter()
        .rposition(|&byte| byte == LINE_END)
        .ok_or(Rejection::Malformed)?;
    let listing = read_last_line(&body[last_start + 1..])?;
    let lines: Vec<&[u8]> = body[..last_start].split(|&byte| byte == LINE_END).collect();
    if lines.len() != listing.fingerprints.len() {
        return Err(Rejection::RecordCountDiffers);
    }
    let parts: Vec<&[u8]> = once(first_line)
        .chain(listing.written.iter().map(String::as_bytes))
        .collect();
    let signed = parts.join(&LINE_END);
    VerifyingKey::from_bytes(public_key.as_bytes())
        .and_then(|key| key.verify_strict(&signed, &listing.signature))
        .map_err(|_| Rejection::SignatureInvalid)?;
    if previous.is_some_and(|expected| place.previous.as_ref() != Some(expected)) {
        return Err(Rejection::PreviousDiffers);
    }
    let records = lines
        .iter()
        .zip(&listing.fingerprints)
        .map(|(line, listed)| CheckedRecord {
            verdict: if Sha256::digest(line).as_slice() == listed.0 {
                RecordVerdict::Matches
            } else {
                RecordVerdict::Differs
            },
            fingerprint: *listed,
        })
        .collect();
    Ok(CheckedFile {
        fingerprint: Fingerprint::of(&signed),
        records,
    })
}

/// Lay out the verdicts of a check as the list of byte strings that Python receives.
///
/// The first entry belongs to the file and the next ones to its records, in file order. Each
/// entry starts with one byte, the verdict's code, which is 0 for an accepted file and a
/// [`Rejection::code`] for a rejected one, and 0 or 1 for a record ([`RecordVerdict::code`]).
/// An accepted file's entry and each record's entry go on with the 32 bytes of a fingerprint.
/// A rejected file has the one entry of its code, since a rejected file has no fingerprint worth
/// naming and none of its records counts.
#[must_use]
pub fn to_entries(check: &Result<CheckedFile, Rejection>) -> Vec<Vec<u8>> {
    match check {
        Err(rejection) => vec![vec![rejection.code()]],
        Ok(file) => once(entry(ACCEPTED, &file.fingerprint))
            .chain(
                file.records
                    .iter()
                    .map(|record| entry(record.verdict.code(), &record.fingerprint)),
            )
            .collect(),
    }
}

fn entry(code: u8, fingerprint: &Fingerprint) -> Vec<u8> {
    let mut entry = vec![code];
    entry.extend_from_slice(&fingerprint.0);
    entry
}

fn position_of_line_end(bytes: &[u8]) -> Option<usize> {
    bytes.iter().position(|&byte| byte == LINE_END)
}

fn read_first_line(line: &[u8]) -> Result<Place, Rejection> {
    // serde reads a struct from a JSON list too, and from a line with leading blanks; the form
    // of D-581 is an object that starts at the first byte, as Python's model reads it.
    if !line.starts_with(b"{") {
        return Err(Rejection::Malformed);
    }
    let version: FormatOnly = serde_json::from_slice(line).map_err(|_| Rejection::Malformed)?;
    if version.format != FORMAT_VERSION {
        return Err(Rejection::UnsupportedFormat);
    }
    let first: FirstLine = serde_json::from_slice(line).map_err(|_| Rejection::Malformed)?;
    if first.organisation.is_empty() || first.folder.is_empty() || first.number == 0 {
        return Err(Rejection::Malformed);
    }
    let key = decode_hex(&first.key).ok_or(Rejection::Malformed)?;
    let previous = match first.previous {
        None => None,
        Some(text) => Some(Fingerprint(decode_hex(&text).ok_or(Rejection::Malformed)?)),
    };
    // Only the first file of a series names no previous file (D-581).
    if previous.is_none() != (first.number == 1) {
        return Err(Rejection::Malformed);
    }
    Ok(Place { key, previous })
}

fn read_last_line(line: &[u8]) -> Result<Listing, Rejection> {
    if !line.starts_with(b"{") {
        return Err(Rejection::Malformed);
    }
    let last: LastLine = serde_json::from_slice(line).map_err(|_| Rejection::Malformed)?;
    let fingerprints = last
        .fingerprints
        .iter()
        .map(|text| decode_hex(text).map(Fingerprint))
        .collect::<Option<Vec<_>>>()
        .ok_or(Rejection::Malformed)?;
    let signature = decode_hex::<SIGNATURE_LENGTH>(&last.signature).ok_or(Rejection::Malformed)?;
    Ok(Listing {
        written: last.fingerprints,
        fingerprints,
        signature: Signature::from_bytes(&signature),
    })
}

/// Decode exactly `N` bytes written as `2 * N` lower-case hexadecimal digits.
///
/// The record file has one written form for a fingerprint, key or signature (D-1092), so
/// upper-case digits and a leading «+» fail, which `u8::from_str_radix` would let through.
fn decode_hex<const N: usize>(text: &str) -> Option<[u8; N]> {
    let digits = text.as_bytes();
    if digits.len() != 2 * N {
        return None;
    }
    let (pairs, _) = digits.as_chunks::<2>();
    let mut bytes = [0_u8; N];
    for (byte, pair) in bytes.iter_mut().zip(pairs) {
        *byte = nibble(pair[0])? * 16 + nibble(pair[1])?;
    }
    Some(bytes)
}

fn nibble(digit: u8) -> Option<u8> {
    match digit {
        b'0'..=b'9' => Some(digit - b'0'),
        b'a'..=b'f' => Some(digit - b'a' + 10),
        _ => None,
    }
}

#[cfg(test)]
mod tests {
    use proptest::prelude::*;

    use super::{
        CheckedFile, CheckedRecord, Fingerprint, FingerprintLengthError, KeyLengthError,
        PUBLIC_KEY_LENGTH, PublicKey, RecordVerdict, Rejection, decode_hex, nibble, to_entries,
    };

    #[test]
    fn a_key_of_32_bytes_keeps_its_bytes() {
        let bytes: Vec<u8> = (0..32).collect();

        let key = PublicKey::try_from(bytes.as_slice()).expect("32 bytes make a key");

        assert_eq!(key.as_bytes().as_slice(), bytes.as_slice());
    }

    #[test]
    fn a_key_of_0_31_or_33_bytes_is_refused() {
        for length in [0, PUBLIC_KEY_LENGTH - 1, PUBLIC_KEY_LENGTH + 1] {
            let bytes = vec![7_u8; length];

            let refusal = PublicKey::try_from(bytes.as_slice());

            assert_eq!(refusal, Err(KeyLengthError { found: length }));
        }
    }

    #[test]
    fn the_refusal_of_a_key_names_the_length_found() {
        let refusal = KeyLengthError { found: 31 };

        assert_eq!(
            refusal.to_string(),
            "an Ed25519 public key holds 32 bytes, not 31"
        );
    }

    #[test]
    fn a_fingerprint_of_32_bytes_keeps_its_bytes() {
        let bytes: Vec<u8> = (0..32).collect();

        let fingerprint = Fingerprint::try_from(bytes.as_slice()).expect("32 bytes make one");

        assert_eq!(fingerprint.0.as_slice(), bytes.as_slice());
    }

    #[test]
    fn a_fingerprint_of_0_31_or_33_bytes_is_refused() {
        for length in [0, 31, 33] {
            let bytes = vec![7_u8; length];

            let refusal = Fingerprint::try_from(bytes.as_slice());

            assert_eq!(refusal, Err(FingerprintLengthError { found: length }));
        }
    }

    #[test]
    fn the_refusal_of_a_fingerprint_names_the_length_found() {
        let refusal = FingerprintLengthError { found: 33 };

        assert_eq!(refusal.to_string(), "a fingerprint holds 32 bytes, not 33");
    }

    #[test]
    fn the_fingerprint_of_abc_is_its_sha256() {
        // The example of FIPS 180-4 for SHA-256.
        let expected: [u8; 32] = [
            0xba, 0x78, 0x16, 0xbf, 0x8f, 0x01, 0xcf, 0xea, 0x41, 0x41, 0x40, 0xde, 0x5d, 0xae,
            0x22, 0x23, 0xb0, 0x03, 0x61, 0xa3, 0x96, 0x17, 0x7a, 0x9c, 0xb4, 0x10, 0xff, 0x61,
            0xf2, 0x00, 0x15, 0xad,
        ];

        assert_eq!(Fingerprint::of(b"abc"), Fingerprint(expected));
    }

    #[test]
    fn each_rejection_has_the_code_that_the_binding_documents() {
        let codes = [
            (Rejection::Malformed, 1),
            (Rejection::UnsupportedFormat, 2),
            (Rejection::RecordCountDiffers, 3),
            (Rejection::KeyDiffers, 4),
            (Rejection::SignatureInvalid, 5),
            (Rejection::PreviousDiffers, 6),
        ];

        for (rejection, code) in codes {
            assert_eq!(rejection.code(), code, "{rejection:?}");
        }
    }

    #[test]
    fn a_record_has_code_0_when_it_matches_and_1_when_it_differs() {
        assert_eq!(RecordVerdict::Matches.code(), 0);
        assert_eq!(RecordVerdict::Differs.code(), 1);
    }

    #[test]
    fn a_rejected_file_has_one_entry_holding_only_its_code() {
        for rejection in [Rejection::Malformed, Rejection::PreviousDiffers] {
            let entries = to_entries(&Err(rejection));

            assert_eq!(entries, vec![vec![rejection.code()]]);
        }
    }

    #[test]
    fn an_accepted_file_has_its_entry_then_one_entry_for_each_record() {
        let file = CheckedFile {
            fingerprint: Fingerprint([1; 32]),
            records: vec![
                CheckedRecord {
                    verdict: RecordVerdict::Matches,
                    fingerprint: Fingerprint([2; 32]),
                },
                CheckedRecord {
                    verdict: RecordVerdict::Differs,
                    fingerprint: Fingerprint([3; 32]),
                },
            ],
        };

        let entries = to_entries(&Ok(file));

        let expected: Vec<Vec<u8>> = [(0_u8, 1_u8), (0, 2), (1, 3)]
            .iter()
            .map(|&(code, fill)| [vec![code], vec![fill; 32]].concat())
            .collect();
        assert_eq!(entries, expected);
    }

    #[test]
    fn every_hexadecimal_digit_decodes_to_its_value() {
        assert_eq!(
            decode_hex::<8>("0123456789abcdef"),
            Some([0x01, 0x23, 0x45, 0x67, 0x89, 0xab, 0xcd, 0xef])
        );
        assert_eq!(decode_hex::<1>("ff"), Some([255]));
        assert_eq!(decode_hex::<1>("10"), Some([16]));
    }

    #[test]
    fn a_text_of_the_wrong_length_does_not_decode() {
        for text in ["", "0", "000", "00000"] {
            assert_eq!(decode_hex::<2>(text), None, "{text:?}");
        }
        assert_eq!(decode_hex::<0>(""), Some([]));
        assert_eq!(decode_hex::<0>("00"), None);
    }

    #[test]
    fn upper_case_signs_blanks_and_prefixes_do_not_decode() {
        for text in [
            "AB", "aB", "+f", "-f", " f", "f ", "0x", "g0", "0g", "\u{e9}a",
        ] {
            assert_eq!(decode_hex::<1>(text), None, "{text:?}");
        }
    }

    #[test]
    fn only_the_digits_0_to_9_and_the_letters_a_to_f_make_a_nibble() {
        let accepted: Vec<u8> = (0..=u8::MAX)
            .filter(|&byte| nibble(byte).is_some())
            .collect();

        assert_eq!(accepted, b"0123456789abcdef");
        for (digit, value) in b"0123456789abcdef".iter().zip(0_u8..) {
            assert_eq!(nibble(*digit), Some(value), "{}", char::from(*digit));
        }
    }

    proptest! {
        #[test]
        fn every_key_of_another_length_is_refused(
            bytes in prop::collection::vec(any::<u8>(), 0..100)
                .prop_filter("a key of 32 bytes is valid", |bytes| bytes.len() != PUBLIC_KEY_LENGTH),
        ) {
            prop_assert_eq!(
                PublicKey::try_from(bytes.as_slice()),
                Err(KeyLengthError { found: bytes.len() })
            );
        }

        #[test]
        fn lower_case_hexadecimal_decodes_to_the_bytes_it_writes(bytes in any::<[u8; 32]>()) {
            let text: String = bytes
                .iter()
                .flat_map(|byte| [byte >> 4, byte & 15])
                .map(|nibble| char::from_digit(u32::from(nibble), 16).expect("a nibble is a digit"))
                .collect();

            prop_assert_eq!(decode_hex::<32>(&text), Some(bytes));
        }
    }
}
