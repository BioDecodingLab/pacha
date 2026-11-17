//! Feed random bytes to the media digests, which must digest every input without a panic and
//! with the same four digests each time (D-1046, D-1119).

#![no_main]

use libfuzzer_sys::fuzz_target;
use pacha_loops::digests::digest_media;

fuzz_target!(|content: &[u8]| {
    // The four digests run at once on rayon's threads, so a result that depends on their timing
    // differs between two calls on the same bytes, and the assertion catches it.
    assert_eq!(digest_media(content), digest_media(content));
});
