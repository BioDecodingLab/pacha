//! Tests of the record-file check through the crate's public interface (D-1046, D-1119).
//!
//! The golden file in `tests/fixtures` comes from the core's writer, so the check reads what the
//! writer writes. The tests build other files with `Draft`, a small writer of their own that one
//! test holds to the golden file byte for byte. Each rejection test changes the golden file in
//! one place and expects one reason, and the order of the rules is the order of the
//! documentation of `check_record_file`. Every test keeps its own bytes and shares nothing.

use ed25519_dalek::{Signer, SigningKey, Verifier, VerifyingKey};
use pacha_loops::record_file::{
    CheckedFile, Fingerprint, PublicKey, RecordVerdict, Rejection, check_record_file, to_entries,
};
use proptest::prelude::*;
use sha2::{Digest, Sha256};

const GOLDEN_FILE: &[u8] = include_bytes!("fixtures/k1_record_file.jsonl");
const GOLDEN_PUBLIC_KEY: &[u8] = include_bytes!("fixtures/k1_record_file.public_key");
// The fingerprint that the core's writer returned beside the golden bytes: the SHA-256 of the
// first line and the three listed fingerprints.
const GOLDEN_FINGERPRINT: &str = "65f1ff7bec87e4f691a2a2c753a45fadfc526605f59d745484663312f70bfd39";
// The golden key is made of one repeated byte, which exists for the tests.
const GOLDEN_SEED: [u8; 32] = [7; 32];
const GOLDEN_PREVIOUS: &str = "cdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcd";
const ORGANISATION: &str = "0b6e4f2a-9c1d-4e7b-8a5f-3d2c1b0a9e8f";
const FOLDER: &str = "shared-folder";
// The golden file has the first line, three records and the last line.
const FIRST_LINE: usize = 0;
const LAST_LINE: usize = 4;
// A point that does not lie on the curve, and the curve's identity, whose small order lets a
// lenient verification accept a forged signature.
const NOT_A_POINT: [u8; 32] = {
    let mut bytes = [0; 32];
    bytes[0] = 2;
    bytes
};
const IDENTITY: [u8; 32] = {
    let mut bytes = [0; 32];
    bytes[0] = 1;
    bytes
};

fn hex(bytes: &[u8]) -> String {
    bytes
        .iter()
        .flat_map(|byte| [byte >> 4, byte & 15])
        .map(|nibble| char::from_digit(u32::from(nibble), 16).expect("a nibble is a digit"))
        .collect()
}

fn sha256_hex(bytes: &[u8]) -> String {
    hex(Sha256::digest(bytes).as_slice())
}

fn fingerprint(text: &str) -> Fingerprint {
    let bytes: Vec<u8> = (0..text.len())
        .step_by(2)
        .map(|start| u8::from_str_radix(&text[start..start + 2], 16).expect("hexadecimal text"))
        .collect();
    Fingerprint::try_from(bytes.as_slice()).expect("32 bytes")
}

fn public_key(bytes: &[u8]) -> PublicKey {
    PublicKey::try_from(bytes).expect("32 bytes")
}

fn golden_key() -> PublicKey {
    public_key(GOLDEN_PUBLIC_KEY)
}

/// The lines of a file as bytes, without their line ends.
fn lines_of(content: &[u8]) -> Vec<Vec<u8>> {
    content
        .strip_suffix(b"\n")
        .expect("the file ends with a line feed")
        .split(|&byte| byte == b'\n')
        .map(<[u8]>::to_vec)
        .collect()
}

fn join_lines(lines: &[Vec<u8>]) -> Vec<u8> {
    lines
        .iter()
        .flat_map(|line| [line.as_slice(), b"\n"].concat())
        .collect()
}

/// The golden file with the first occurrence of some bytes replaced inside one line.
fn golden_with(line: usize, from: &[u8], to: &[u8]) -> Vec<u8> {
    let mut lines = lines_of(GOLDEN_FILE);
    let start = lines[line]
        .windows(from.len())
        .position(|window| window == from)
        .unwrap_or_else(|| panic!("line {line} holds no {from:?}"));
    lines[line].splice(start..start + from.len(), to.iter().copied());
    join_lines(&lines)
}

fn first_with(from: &str, to: &str) -> Vec<u8> {
    golden_with(FIRST_LINE, from.as_bytes(), to.as_bytes())
}

/// The golden file with several texts replaced inside its first line, one after the other.
fn first_with_all(replacements: &[(&str, &str)]) -> Vec<u8> {
    let mut text = String::from_utf8(lines_of(GOLDEN_FILE)[FIRST_LINE].clone())
        .expect("the golden lines are UTF-8");
    for (from, to) in replacements {
        assert!(text.contains(from), "the first line holds no {from:?}");
        text = text.replacen(from, to, 1);
    }
    let mut lines = lines_of(GOLDEN_FILE);
    lines[FIRST_LINE] = text.into_bytes();
    join_lines(&lines)
}

fn last_with(from: &str, to: &str) -> Vec<u8> {
    golden_with(LAST_LINE, from.as_bytes(), to.as_bytes())
}

/// The golden file with its last line replaced as a whole.
fn with_last_line(text: &str) -> Vec<u8> {
    let mut lines = lines_of(GOLDEN_FILE);
    lines[LAST_LINE] = text.as_bytes().to_vec();
    join_lines(&lines)
}

fn check_golden(content: &[u8]) -> Result<CheckedFile, Rejection> {
    check_record_file(content, &golden_key(), None)
}

fn assert_every_case_is_rejected_as(reason: Rejection, cases: Vec<(&str, Vec<u8>)>) {
    for (name, content) in cases {
        assert_eq!(check_golden(&content), Err(reason), "{name}");
    }
}

/// A record file as the core's writer writes it, with the parts that a test may break.
#[derive(Debug)]
struct Draft {
    signing: SigningKey,
    first_line: String,
    records: Vec<Vec<u8>>,
    listed: Vec<String>,
    signature: Option<String>,
}

impl Draft {
    fn new(
        signing: SigningKey,
        number: u64,
        previous: Option<&str>,
        records: Vec<Vec<u8>>,
    ) -> Self {
        let key = sha256_hex(signing.verifying_key().as_bytes());
        let previous = previous.map_or_else(|| "null".to_owned(), |text| format!("\"{text}\""));
        let first_line = format!(
            "{{\"format\":1,\"organisation\":\"{ORGANISATION}\",\"folder\":\"{FOLDER}\",\
             \"key\":\"{key}\",\"number\":{number},\"previous\":{previous}}}"
        );
        let listed = records.iter().map(|line| sha256_hex(line)).collect();
        Self {
            signing,
            first_line,
            records,
            listed,
            signature: None,
        }
    }

    fn signed_part(&self) -> Vec<u8> {
        let parts: Vec<&[u8]> = std::iter::once(self.first_line.as_bytes())
            .chain(self.listed.iter().map(String::as_bytes))
            .collect();
        parts.join(&b'\n')
    }

    fn last_line(&self) -> String {
        let signature = self
            .signature
            .clone()
            .unwrap_or_else(|| hex(&self.signing.sign(&self.signed_part()).to_bytes()));
        let listed: Vec<String> = self
            .listed
            .iter()
            .map(|text| format!("\"{text}\""))
            .collect();
        format!(
            "{{\"fingerprints\":[{}],\"signature\":\"{signature}\",\"stamps\":[]}}",
            listed.join(",")
        )
    }

    fn content(&self) -> Vec<u8> {
        let mut lines = vec![self.first_line.clone().into_bytes()];
        lines.extend(self.records.iter().cloned());
        lines.push(self.last_line().into_bytes());
        join_lines(&lines)
    }
}

fn golden_draft() -> Draft {
    let records = lines_of(GOLDEN_FILE)[1..4].to_vec();
    Draft::new(
        SigningKey::from_bytes(&GOLDEN_SEED),
        2,
        Some(GOLDEN_PREVIOUS),
        records,
    )
}

// The accepted files.

#[test]
fn the_golden_file_of_the_core_s_writer_passes_with_each_record_matching() {
    let file = check_golden(GOLDEN_FILE).expect("the core's writer made this file");

    let lines = lines_of(GOLDEN_FILE);
    let expected: Vec<(RecordVerdict, Fingerprint)> = lines[1..4]
        .iter()
        .map(|line| (RecordVerdict::Matches, fingerprint(&sha256_hex(line))))
        .collect();
    let found: Vec<(RecordVerdict, Fingerprint)> = file
        .records
        .iter()
        .map(|record| (record.verdict, record.fingerprint))
        .collect();
    assert_eq!(found, expected);
    assert_eq!(file.fingerprint, fingerprint(GOLDEN_FINGERPRINT));
}

#[test]
fn the_tests_own_writer_reproduces_the_golden_file_byte_for_byte() {
    assert_eq!(golden_draft().content(), GOLDEN_FILE);
}

#[test]
fn the_golden_public_key_belongs_to_the_golden_seed() {
    let signing = SigningKey::from_bytes(&GOLDEN_SEED);

    assert_eq!(
        GOLDEN_PUBLIC_KEY,
        signing.verifying_key().as_bytes().as_slice()
    );
}

#[test]
fn a_file_passes_when_the_caller_holds_its_predecessor_and_when_it_holds_none() {
    let held = fingerprint(GOLDEN_PREVIOUS);

    let with_predecessor = check_record_file(GOLDEN_FILE, &golden_key(), Some(&held));
    let without = check_record_file(GOLDEN_FILE, &golden_key(), None);

    assert!(with_predecessor.is_ok());
    assert_eq!(with_predecessor, without);
}

#[test]
fn the_first_file_of_a_series_passes_with_no_predecessor_and_fails_with_one() {
    let draft = Draft::new(
        SigningKey::from_bytes(&GOLDEN_SEED),
        1,
        None,
        vec![b"{}".to_vec()],
    );
    let content = draft.content();
    let predecessor = fingerprint(GOLDEN_PREVIOUS);

    let alone = check_record_file(&content, &golden_key(), None);
    let named = check_record_file(&content, &golden_key(), Some(&predecessor));

    assert!(alone.is_ok());
    assert_eq!(named, Err(Rejection::PreviousDiffers));
}

#[test]
fn the_largest_number_that_fits_64_bits_is_read() {
    let draft = Draft::new(
        SigningKey::from_bytes(&GOLDEN_SEED),
        u64::MAX,
        Some(GOLDEN_PREVIOUS),
        vec![b"{}".to_vec()],
    );

    assert!(check_golden(&draft.content()).is_ok());
}

#[test]
fn time_stamps_pass_whatever_they_hold_because_python_verifies_them() {
    for stamps in [
        r#"["first token"]"#,
        r#"["first","second"]"#,
        r#"[1,{"a":null}]"#,
    ] {
        let content = last_with(r#""stamps":[]"#, &format!(r#""stamps":{stamps}"#));

        assert!(check_golden(&content).is_ok(), "{stamps}");
    }
}

#[test]
fn a_record_whose_line_changed_is_flagged_and_keeps_its_listed_fingerprint() {
    // A coordinator blanks an answer and keeps its fingerprint, so the signature still holds
    // (D-953).
    let mut draft = golden_draft();
    let original = draft.records[1].clone();
    draft.records[1] = br#"{"blanked":true}"#.to_vec();

    let file = check_golden(&draft.content()).expect("the signature still holds");

    let verdicts: Vec<RecordVerdict> = file.records.iter().map(|record| record.verdict).collect();
    assert_eq!(
        verdicts,
        [
            RecordVerdict::Matches,
            RecordVerdict::Differs,
            RecordVerdict::Matches
        ]
    );
    assert_eq!(file.records[1].fingerprint, Fingerprint::of(&original));
}

#[test]
fn a_changed_line_of_the_golden_file_differs_while_its_neighbours_match() {
    let content = golden_with(2, br#""number":1"#, br#""number":9"#);

    let file = check_golden(&content).expect("the signed list is untouched");

    let verdicts: Vec<RecordVerdict> = file.records.iter().map(|record| record.verdict).collect();
    assert_eq!(
        verdicts,
        [
            RecordVerdict::Matches,
            RecordVerdict::Differs,
            RecordVerdict::Matches
        ]
    );
}

#[test]
fn an_empty_record_line_is_a_record_like_any_other() {
    let draft = Draft::new(
        SigningKey::from_bytes(&GOLDEN_SEED),
        1,
        None,
        vec![Vec::new(), b"{}".to_vec()],
    );

    let file = check_golden(&draft.content()).expect("two records");

    assert_eq!(file.records.len(), 2);
    assert_eq!(file.records[0].fingerprint, Fingerprint::of(b""));
    assert_eq!(file.records[0].verdict, RecordVerdict::Matches);
}

#[test]
fn the_entries_of_the_golden_file_hold_the_file_then_each_record() {
    let entries = to_entries(&check_golden(GOLDEN_FILE));

    let lines = lines_of(GOLDEN_FILE);
    let mut expected = vec![[vec![0], fingerprint(GOLDEN_FINGERPRINT).0.to_vec()].concat()];
    expected.extend(
        lines[1..4]
            .iter()
            .map(|line| [vec![0], Sha256::digest(line).to_vec()].concat()),
    );
    assert_eq!(entries, expected);
}

// The rejected files, in the order of the rules.

#[test]
fn a_file_with_no_first_line_or_no_final_line_end_is_malformed() {
    let no_final_line_end = GOLDEN_FILE[..GOLDEN_FILE.len() - 1].to_vec();

    assert_every_case_is_rejected_as(
        Rejection::Malformed,
        vec![
            ("nothing", Vec::new()),
            ("no line end at all", br#"{"format":1"#.to_vec()),
            ("no final line end", no_final_line_end),
            ("a lone line end", b"\n".to_vec()),
        ],
    );
}

#[test]
fn a_file_without_records_is_malformed() {
    let lines = lines_of(GOLDEN_FILE);

    assert_every_case_is_rejected_as(
        Rejection::Malformed,
        vec![
            ("the first line alone", join_lines(&lines[..1])),
            (
                "the first line and the last",
                join_lines(&[lines[FIRST_LINE].clone(), lines[LAST_LINE].clone()]),
            ),
            (
                "the first line and an empty line",
                join_lines(&[lines[FIRST_LINE].clone(), Vec::new()]),
            ),
        ],
    );
}

#[test]
fn a_first_line_that_is_no_json_object_is_malformed() {
    assert_every_case_is_rejected_as(
        Rejection::Malformed,
        vec![
            ("not JSON", first_with(r#"{"format":1,"#, "not json {")),
            (
                "a blank before the object",
                first_with(r#"{"format""#, r#" {"format""#),
            ),
            (
                "a list in place of the object",
                golden_with(
                    FIRST_LINE,
                    format!(r#"{{"format":1,"organisation":"{ORGANISATION}","#).as_bytes(),
                    format!(r#"[1,"{ORGANISATION}","#).as_bytes(),
                ),
            ),
            ("text after the object", first_with("cd\"}", "cd\"}x")),
            (
                "a repeated field",
                first_with(r#""number":2,"#, r#""number":2,"number":2,"#),
            ),
            (
                "a byte that is no UTF-8",
                golden_with(FIRST_LINE, b"shared-folder", b"shared\xff-folder"),
            ),
        ],
    );
}

#[test]
fn a_first_line_with_other_fields_than_the_form_holds_is_malformed() {
    assert_every_case_is_rejected_as(
        Rejection::Malformed,
        vec![
            (
                "an unknown field",
                first_with(
                    r#""folder":"shared-folder""#,
                    r#""folder":"shared-folder","extra":1"#,
                ),
            ),
            (
                "a missing folder",
                first_with(r#""folder":"shared-folder","#, ""),
            ),
            ("a missing number", first_with(r#""number":2,"#, "")),
        ],
    );
}

#[test]
fn a_signed_first_file_without_its_previous_field_is_malformed() {
    // The first file of a series writes "previous":null on purpose, and the form of D-581 keeps
    // the field required. The file is signed after the field is gone, so the missing field is the
    // only fault: file number 2 without it would fail the rule of the series instead.
    let mut draft = Draft::new(
        SigningKey::from_bytes(&GOLDEN_SEED),
        1,
        None,
        vec![b"{}".to_vec()],
    );
    let written = draft.first_line.clone();
    draft.first_line = written.replace(r#","previous":null"#, "");
    assert_ne!(
        draft.first_line, written,
        "the control: the line held the field"
    );
    let control = Draft::new(
        SigningKey::from_bytes(&GOLDEN_SEED),
        1,
        None,
        vec![b"{}".to_vec()],
    );

    let verdict = check_golden(&draft.content());

    assert!(check_golden(&control.content()).is_ok());
    assert_eq!(verdict, Err(Rejection::Malformed));
}

#[test]
fn a_first_line_with_a_value_of_another_kind_is_malformed() {
    assert_every_case_is_rejected_as(
        Rejection::Malformed,
        vec![
            (
                "a number written as text",
                first_with(r#""number":2"#, r#""number":"2""#),
            ),
            (
                "a number with a fraction",
                first_with(r#""number":2"#, r#""number":2.0"#),
            ),
            (
                "a number beyond 64 bits",
                first_with(r#""number":2"#, r#""number":18446744073709551616"#),
            ),
            (
                "a negative number",
                first_with(r#""number":2"#, r#""number":-2"#),
            ),
            (
                "a version written as text",
                first_with(r#""format":1"#, r#""format":"1""#),
            ),
            (
                "a folder that is a number",
                first_with(r#""folder":"shared-folder""#, r#""folder":7"#),
            ),
        ],
    );
}

#[test]
fn a_first_line_that_breaks_the_rule_of_its_series_is_malformed() {
    let previous = format!(r#""previous":"{GOLDEN_PREVIOUS}""#);

    assert_every_case_is_rejected_as(
        Rejection::Malformed,
        vec![
            (
                "number 0 with a previous file",
                first_with(r#""number":2"#, r#""number":0"#),
            ),
            (
                "number 0 with no previous file",
                first_with_all(&[
                    (r#""number":2"#, r#""number":0"#),
                    (&previous, r#""previous":null"#),
                ]),
            ),
            (
                "number 1 with a previous file",
                first_with(r#""number":2"#, r#""number":1"#),
            ),
            (
                "number 2 with no previous file",
                first_with(&previous, r#""previous":null"#),
            ),
        ],
    );
}

#[test]
fn a_first_line_with_an_empty_name_or_a_badly_written_fingerprint_is_malformed() {
    let organisation = format!(r#""organisation":"{ORGANISATION}""#);

    assert_every_case_is_rejected_as(
        Rejection::Malformed,
        vec![
            (
                "an empty folder",
                first_with(r#""folder":"shared-folder""#, r#""folder":"""#),
            ),
            (
                "an empty organisation",
                first_with(&organisation, r#""organisation":"""#),
            ),
            ("a key in upper case", first_with("fe812c12", "FE812C12")),
            (
                "a key of 62 digits",
                first_with("\"key\":\"fe", "\"key\":\""),
            ),
            (
                "a key of 66 digits",
                first_with("\"key\":\"fe", "\"key\":\"fefe"),
            ),
            (
                "a key with a sign",
                first_with("\"key\":\"fe812c12", "\"key\":\"+e812c12"),
            ),
            (
                "a previous file in upper case",
                first_with(GOLDEN_PREVIOUS, &"CD".repeat(32)),
            ),
            (
                "a previous file of 62 digits",
                first_with(GOLDEN_PREVIOUS, &"cd".repeat(31)),
            ),
            (
                "a previous file of 66 digits",
                first_with(GOLDEN_PREVIOUS, &"cd".repeat(33)),
            ),
            (
                "a previous file with a blank",
                first_with(GOLDEN_PREVIOUS, &format!(" {}", "cd".repeat(31))),
            ),
        ],
    );
}

#[test]
fn a_last_line_that_is_no_json_object_is_malformed() {
    let listed = r#""fingerprints":[]"#;

    assert_every_case_is_rejected_as(
        Rejection::Malformed,
        vec![
            ("not JSON", with_last_line("{broken")),
            ("an empty line", with_last_line("")),
            (
                "a list in place of the object",
                with_last_line(r#"[[],"00",[]]"#),
            ),
            (
                "a blank before the object",
                with_last_line(&format!(
                    r#" {{{listed},"signature":"{}","stamps":[]}}"#,
                    "00".repeat(64)
                )),
            ),
            (
                "text after the object",
                last_with(r#""stamps":[]}"#, r#""stamps":[]}x"#),
            ),
        ],
    );
}

#[test]
fn a_last_line_with_other_fields_than_the_form_holds_is_malformed() {
    assert_every_case_is_rejected_as(
        Rejection::Malformed,
        vec![
            (
                "an unknown field",
                last_with(r#""stamps":[]"#, r#""stamps":[],"extra":1"#),
            ),
            ("missing stamps", last_with(r#","stamps":[]"#, "")),
            (
                "null stamps",
                last_with(r#""stamps":[]"#, r#""stamps":null"#),
            ),
            (
                "stamps as an object",
                last_with(r#""stamps":[]"#, r#""stamps":{}"#),
            ),
            (
                "stamps as text",
                last_with(r#""stamps":[]"#, r#""stamps":"none""#),
            ),
            (
                "a missing signature",
                last_with(&format!(r#""signature":"{}","#, signature_text()), ""),
            ),
            (
                "missing fingerprints",
                with_last_line(&format!(
                    r#"{{"signature":"{}","stamps":[]}}"#,
                    signature_text()
                )),
            ),
        ],
    );
}

#[test]
fn a_last_line_with_a_badly_written_fingerprint_or_signature_is_malformed() {
    let signature = signature_text();
    let first_listed = Fingerprint::of(&lines_of(GOLDEN_FILE)[1]);
    let first_listed = hex(&first_listed.0);

    assert_every_case_is_rejected_as(
        Rejection::Malformed,
        vec![
            (
                "a fingerprint in upper case",
                last_with(&first_listed, &first_listed.to_uppercase()),
            ),
            (
                "a fingerprint of 63 digits",
                last_with(&first_listed, &first_listed[1..]),
            ),
            (
                "a fingerprint of 65 digits",
                last_with(&first_listed, &format!("{first_listed}0")),
            ),
            (
                "a fingerprint that is a number",
                last_with(&format!("\"{first_listed}\""), "7"),
            ),
            (
                "a signature of 127 digits",
                last_with(&signature, &signature[1..]),
            ),
            (
                "a signature of 129 digits",
                last_with(&signature, &format!("{signature}0")),
            ),
            (
                "a signature in upper case",
                last_with(&signature, &signature.to_uppercase()),
            ),
            (
                "a signature with a sign",
                last_with(&signature, &format!("+{}", &signature[1..])),
            ),
        ],
    );
}

fn signature_text() -> String {
    let last = String::from_utf8(lines_of(GOLDEN_FILE)[LAST_LINE].clone()).expect("UTF-8");
    let start = last.find("\"signature\":\"").expect("a signature") + "\"signature\":\"".len();
    last[start..start + 128].to_owned()
}

#[test]
fn a_format_other_than_1_is_unsupported_whatever_else_the_file_holds() {
    let version_2_alone = b"{\"format\":2}\n".to_vec();
    let version_2_with_other_fields =
        b"{\"format\":2,\"other\":[1,2]}\nnot a record file\n".to_vec();

    assert_every_case_is_rejected_as(
        Rejection::UnsupportedFormat,
        vec![
            ("format 2", first_with(r#""format":1"#, r#""format":2"#)),
            ("format 0", first_with(r#""format":1"#, r#""format":0"#)),
            (
                "format 2^64 - 1",
                first_with(r#""format":1"#, r#""format":18446744073709551615"#),
            ),
            ("format 2 and nothing else", version_2_alone),
            (
                "format 2 with other fields and lines",
                version_2_with_other_fields,
            ),
        ],
    );
}

#[test]
fn a_file_with_another_number_of_records_than_it_lists_is_rejected_for_it() {
    let lines = lines_of(GOLDEN_FILE);
    let with_an_extra_record = join_lines(&[
        lines[0].clone(),
        lines[1].clone(),
        lines[2].clone(),
        lines[3].clone(),
        lines[3].clone(),
        lines[4].clone(),
    ]);
    let without_the_last_record = join_lines(&[
        lines[0].clone(),
        lines[1].clone(),
        lines[2].clone(),
        lines[4].clone(),
    ]);
    let with_an_extra_empty_line = join_lines(&[
        lines[0].clone(),
        lines[1].clone(),
        Vec::new(),
        lines[2].clone(),
        lines[3].clone(),
        lines[4].clone(),
    ]);
    let first_listed = hex(&Fingerprint::of(&lines[1]).0);

    assert_every_case_is_rejected_as(
        Rejection::RecordCountDiffers,
        vec![
            ("one record too many", with_an_extra_record),
            ("one record too few", without_the_last_record),
            (
                "an empty line between two records",
                with_an_extra_empty_line,
            ),
            (
                "an empty list",
                with_last_line(&format!(
                    r#"{{"fingerprints":[],"signature":"{}","stamps":[]}}"#,
                    signature_text()
                )),
            ),
            (
                "one more fingerprint than records",
                last_with(
                    &format!("[\"{first_listed}\""),
                    &format!("[\"{first_listed}\",\"{first_listed}\""),
                ),
            ),
        ],
    );
}

#[test]
fn a_public_key_other_than_the_one_the_first_line_names_is_rejected() {
    let other = SigningKey::from_bytes(&[8; 32]);

    let verdict = check_record_file(
        GOLDEN_FILE,
        &public_key(other.verifying_key().as_bytes()),
        None,
    );

    assert_eq!(verdict, Err(Rejection::KeyDiffers));
}

#[test]
fn a_change_of_the_signed_first_line_or_list_breaks_the_signature() {
    let lines = lines_of(GOLDEN_FILE);
    let first_listed = hex(&Fingerprint::of(&lines[1]).0);
    let mut one_digit_off = first_listed.clone();
    one_digit_off.replace_range(
        ..1,
        if first_listed.starts_with('0') {
            "1"
        } else {
            "0"
        },
    );
    let signature = signature_text();
    let mut signature_off = signature.clone();
    signature_off.replace_range(..1, if signature.starts_with('0') { "1" } else { "0" });

    assert_every_case_is_rejected_as(
        Rejection::SignatureInvalid,
        vec![
            (
                "another number",
                first_with(r#""number":2"#, r#""number":3"#),
            ),
            ("another folder", first_with(FOLDER, "other-folder")),
            (
                "another organisation",
                first_with(ORGANISATION, "1b6e4f2a-9c1d-4e7b-8a5f-3d2c1b0a9e8f"),
            ),
            (
                "another previous file",
                first_with(GOLDEN_PREVIOUS, &"ce".repeat(32)),
            ),
            (
                "one digit of a listed fingerprint",
                last_with(&first_listed, &one_digit_off),
            ),
            (
                "one digit of the signature",
                last_with(&signature, &signature_off),
            ),
        ],
    );
}

#[test]
fn a_signature_of_another_key_is_rejected_even_when_the_first_line_names_the_right_key() {
    let mut draft = golden_draft();
    let forged = SigningKey::from_bytes(&[8; 32]).sign(&draft.signed_part());
    draft.signature = Some(hex(&forged.to_bytes()));

    assert_eq!(
        check_golden(&draft.content()),
        Err(Rejection::SignatureInvalid)
    );
}

#[test]
fn a_key_that_is_no_point_of_the_curve_has_no_valid_signature() {
    let mut draft = golden_draft();
    draft.first_line = draft
        .first_line
        .replace(&sha256_hex(GOLDEN_PUBLIC_KEY), &sha256_hex(&NOT_A_POINT));
    draft.signature = Some("00".repeat(64));

    let verdict = check_record_file(&draft.content(), &public_key(&NOT_A_POINT), None);

    assert_eq!(verdict, Err(Rejection::SignatureInvalid));
}

#[test]
fn a_key_of_small_order_cannot_sign_anything_because_the_verification_is_strict() {
    // With the identity as its key, the signature of the identity and a zero scalar passes a
    // lenient verification for every message, so anyone could write a file in that key's name.
    let mut identity_signature = [0_u8; 64];
    identity_signature[0] = 1;
    let key = VerifyingKey::from_bytes(&IDENTITY).expect("the identity is a point");
    let forged = ed25519_dalek::Signature::from_bytes(&identity_signature);
    let mut draft = golden_draft();
    draft.first_line = draft
        .first_line
        .replace(&sha256_hex(GOLDEN_PUBLIC_KEY), &sha256_hex(&IDENTITY));
    draft.signature = Some(hex(&identity_signature));
    assert!(
        key.verify(&draft.signed_part(), &forged).is_ok(),
        "the control: a lenient verification accepts this forgery"
    );

    let verdict = check_record_file(&draft.content(), &public_key(&IDENTITY), None);

    assert_eq!(verdict, Err(Rejection::SignatureInvalid));
}

#[test]
fn the_first_rule_that_fails_names_the_reason() {
    let other = public_key(SigningKey::from_bytes(&[8; 32]).verifying_key().as_bytes());
    let held = fingerprint(&"ab".repeat(32));
    let version_2_other_key = first_with(r#""format":1"#, r#""format":2"#);
    let other_key_and_broken_last_line = with_last_line("{broken");
    let signature = signature_text();
    let mut signature_off = signature.clone();
    signature_off.replace_range(..1, if signature.starts_with('0') { "1" } else { "0" });
    let count_off_and_signature_off = {
        let lines = lines_of(&last_with(&signature, &signature_off));
        join_lines(&[
            lines[0].clone(),
            lines[1].clone(),
            lines[2].clone(),
            lines[4].clone(),
        ])
    };
    let signature_off_content = last_with(&signature, &signature_off);

    assert_eq!(
        check_record_file(&version_2_other_key, &other, None),
        Err(Rejection::UnsupportedFormat)
    );
    assert_eq!(
        check_record_file(&other_key_and_broken_last_line, &other, None),
        Err(Rejection::KeyDiffers)
    );
    assert_eq!(
        check_record_file(&count_off_and_signature_off, &golden_key(), None),
        Err(Rejection::RecordCountDiffers)
    );
    assert_eq!(
        check_record_file(&signature_off_content, &golden_key(), Some(&held)),
        Err(Rejection::SignatureInvalid)
    );
}

#[test]
fn a_rejected_file_has_the_one_entry_of_its_code() {
    let entries = to_entries(&check_golden(b""));

    assert_eq!(entries, vec![vec![1]]);
}

// Properties.

fn lines_without_line_feed() -> impl Strategy<Value = Vec<Vec<u8>>> {
    prop::collection::vec(
        prop::collection::vec(
            any::<u8>().prop_map(|byte| if byte == b'\n' { b' ' } else { byte }),
            0..64,
        ),
        1..12,
    )
}

fn any_draft() -> impl Strategy<Value = (Draft, PublicKey, Option<String>)> {
    (
        any::<[u8; 32]>(),
        1_u64..1000,
        any::<[u8; 32]>(),
        lines_without_line_feed(),
    )
        .prop_map(|(seed, number, previous, records)| {
            let previous = (number > 1).then(|| hex(&previous));
            let signing = SigningKey::from_bytes(&seed);
            let key = public_key(signing.verifying_key().as_bytes());
            (
                Draft::new(signing, number, previous.as_deref(), records),
                key,
                previous,
            )
        })
}

proptest! {
    #[test]
    fn every_file_the_writer_writes_passes_with_the_fingerprints_of_its_lines(
        (draft, key, previous) in any_draft(),
    ) {
        let held = previous.as_deref().map(fingerprint);

        let file = check_record_file(&draft.content(), &key, held.as_ref())
            .expect("a file from the writer passes");

        prop_assert_eq!(file.fingerprint, Fingerprint::of(&draft.signed_part()));
        let found: Vec<(RecordVerdict, Fingerprint)> = file
            .records
            .iter()
            .map(|record| (record.verdict, record.fingerprint))
            .collect();
        let expected: Vec<(RecordVerdict, Fingerprint)> = draft
            .records
            .iter()
            .map(|line| (RecordVerdict::Matches, Fingerprint::of(line)))
            .collect();
        prop_assert_eq!(found, expected);
    }

    #[test]
    fn a_change_of_any_one_byte_stops_the_file_from_passing_untouched(
        (draft, key, previous) in any_draft(),
        position in any::<prop::sample::Index>(),
        offset in 1_u8..=255,
    ) {
        let held = previous.as_deref().map(fingerprint);
        let mut content = draft.content();
        let at = position.index(content.len());
        content[at] = content[at].wrapping_add(offset);

        let verdict = check_record_file(&content, &key, held.as_ref());

        let untouched = verdict.as_ref().is_ok_and(|file| {
            file.records.iter().all(|record| record.verdict == RecordVerdict::Matches)
        });
        prop_assert!(!untouched, "byte {} of {} changed by {}", at, content.len(), offset);
    }

    #[test]
    fn the_check_never_panics_on_any_bytes(content in prop::collection::vec(any::<u8>(), 0..400)) {
        let _ = check_golden(&content);
    }
}

#[test]
fn a_file_cut_short_at_any_length_is_rejected() {
    for length in 0..GOLDEN_FILE.len() {
        let verdict = check_golden(&GOLDEN_FILE[..length]);

        assert!(verdict.is_err(), "cut at {length} of {}", GOLDEN_FILE.len());
    }
}

#[test]
fn a_file_with_bytes_added_after_its_last_line_is_rejected() {
    for extra in [&b"\n"[..], b"x", b"x\n", b"{}\n", b"\n\n"] {
        let content = [GOLDEN_FILE, extra].concat();

        assert!(check_golden(&content).is_err(), "{extra:?}");
    }
}
