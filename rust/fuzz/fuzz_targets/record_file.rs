//! Feed malformed record files to the record-file check, which must refuse them without a
//! panic (D-1046, D-1119).
//!
//! The first 32 bytes of each input are the signer's public key, and the rest is the file.

#![no_main]

use libfuzzer_sys::fuzz_target;
use pacha_loops::record_file::{PUBLIC_KEY_LENGTH, PublicKey, check_record_file};

fuzz_target!(|data: &[u8]| {
    if let Some((key, content)) = data.split_at_checked(PUBLIC_KEY_LENGTH) {
        let key = PublicKey::try_from(key).expect("split_at_checked gives 32 bytes");
        // Any verdict passes; only a panic or a crash fails the target.
        let _ = check_record_file(content, &key);
    }
});
