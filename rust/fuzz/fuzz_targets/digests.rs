//! Feed random bytes to the media digests, which must digest every input without a panic
//! (D-1046, D-1119).

#![no_main]

use libfuzzer_sys::fuzz_target;
use pacha_loops::digests::digest_media;

fuzz_target!(|content: &[u8]| {
    // Any result passes; only a panic or a crash fails the target.
    let _ = digest_media(content);
});
