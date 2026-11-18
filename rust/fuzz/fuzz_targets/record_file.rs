//! Feed broken record files to the record-file check, which must never panic and must never pass
//! a changed file untouched, with every record matching (D-1046, D-1119).
//!
//! The first byte of each input picks one of three ways to break a file, and the rest of the
//! input feeds it:
//!
//! - The rest is a file of its own, which tests the parser against any bytes.
//! - The rest is a list of edits to the golden file, each of three bytes: two for the place and
//!   one for the new byte. The golden file comes from the core's writer, so most edited files
//!   still look like record files, which takes the fuzzer past the parser to the signature and
//!   the fingerprints. The edited file must not pass untouched.
//! - The rest is added after the golden file's last line, and the longer file must not pass.

#![no_main]

use libfuzzer_sys::fuzz_target;
use pacha_loops::record_file::{PublicKey, RecordVerdict, check_record_file};

const GOLDEN_FILE: &[u8] = include_bytes!("../../tests/fixtures/k1_record_file.jsonl");
const GOLDEN_PUBLIC_KEY: &[u8] = include_bytes!("../../tests/fixtures/k1_record_file.public_key");
const EDIT_LENGTH: usize = 3;

/// Whether the check accepts the file with every record matching its fingerprint, which only
/// the file as its signer wrote it may do.
fn passes_untouched(content: &[u8], key: &PublicKey) -> bool {
    check_record_file(content, key, None).is_ok_and(|file| {
        file.records
            .iter()
            .all(|record| record.verdict == RecordVerdict::Matches)
    })
}

fuzz_target!(|data: &[u8]| {
    let key = PublicKey::try_from(GOLDEN_PUBLIC_KEY).expect("the fixture holds 32 bytes");
    let Some((way, rest)) = data.split_first() else {
        return;
    };
    match way % 3 {
        0 => {
            // Any verdict passes; only a panic or a crash fails the target.
            let _ = check_record_file(rest, &key, None);
        }
        1 => {
            let mut content = GOLDEN_FILE.to_vec();
            let (edits, _) = rest.as_chunks::<EDIT_LENGTH>();
            for edit in edits {
                let place = usize::from(u16::from_be_bytes([edit[0], edit[1]])) % content.len();
                content[place] = edit[2];
            }
            assert!(
                content == GOLDEN_FILE || !passes_untouched(&content, &key),
                "an edited file passed untouched"
            );
        }
        _ => {
            let content = [GOLDEN_FILE, rest].concat();
            assert!(
                rest.is_empty() || !passes_untouched(&content, &key),
                "a longer file passed untouched"
            );
        }
    }
});
