//! The digests of a media file, which Media computes at import (D-1046).
//!
//! Media fingerprints each medium with SHA-256 at import. After an upload it compares a
//! digest with the storage provider's own hash: Google Drive reports MD5, SHA-1 and SHA-256,
//! and OneDrive reports only QuickXorHash (D-584). The loop therefore returns all four
//! digests from one read of the file. PACHA computes QuickXorHash in its own code, because
//! the Python library for it has had no release since 2022 (D-1051).

use crate::NotImplemented;

/// The four digests of one media file.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct MediaDigests {
    /// The SHA-256 digest, the medium's fingerprint.
    pub sha256: [u8; 32],
    /// The SHA-1 digest, which Google Drive reports.
    pub sha1: [u8; 20],
    /// The MD5 digest, which Google Drive reports.
    pub md5: [u8; 16],
    /// The 160-bit QuickXorHash, the only hash that OneDrive reports.
    pub quick_xor_hash: [u8; 20],
}

/// Compute the four digests of one media file's bytes.
///
/// # Errors
///
/// Returns [`NotImplemented`] until the task of Media writes the digests.
pub fn digest_media(content: &[u8]) -> Result<MediaDigests, NotImplemented> {
    // The scaffold fixes the signature only; the module's own task writes the digests. That
    // task may take the bytes in chunks and return the digests after the last one, so a clip
    // of several gigabytes never sits whole in the 8 GB of the reference laptop (TC-4).
    let _ = content;
    Err(NotImplemented {
        loop_name: "the media digests",
    })
}

#[cfg(test)]
mod tests {
    use proptest::prelude::*;

    use super::digest_media;
    use crate::NotImplemented;

    proptest! {
        #[test]
        fn the_digests_have_no_body_yet(content in prop::collection::vec(any::<u8>(), 0..512)) {
            prop_assert_eq!(
                digest_media(&content),
                Err(NotImplemented { loop_name: "the media digests" })
            );
        }
    }
}
