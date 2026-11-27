//! The digests of a media file, which Media computes at import (D-1046).
//!
//! Media fingerprints each medium with SHA-256 at import. After an upload it compares a
//! digest with the storage provider's own hash: Google Drive reports MD5, SHA-1 and SHA-256,
//! and OneDrive reports only QuickXorHash (D-584). The loop therefore returns all four
//! digests from one call. The check of a local copy needs the fingerprint alone:
//! `fingerprint_media` computes SHA-256 alone, `digest_media` takes its SHA-256 from it, and
//! the binding calls either. The crates sha2, sha1 and md-5 compute the first three, and PACHA
//! computes QuickXorHash in its own code, because the Python library for it has had no release
//! since 2022 (D-1051). rayon runs the four computations at once, so a file costs the time of
//! its slowest digest and not the sum of the four (D-1046).

use md5::Md5;
use sha1::Sha1;
use sha2::{Digest, Sha256};

/// The width of QuickXorHash's state, in bits, as OneDrive defines it.
const QUICK_XOR_WIDTH_BITS: usize = 160;
/// The width of QuickXorHash's state, in bytes, which is also the length of its digest.
const QUICK_XOR_WIDTH_BYTES: usize = QUICK_XOR_WIDTH_BITS / 8;
/// The bits by which QuickXorHash moves its write position after each byte of the file.
const QUICK_XOR_SHIFT_BITS: usize = 11;
/// The size of the file's length in QuickXorHash, written in the last bytes of the digest.
const QUICK_XOR_LENGTH_BYTES: usize = u64::BITS as usize / 8;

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
/// The four digests run at once on rayon's threads, each reading the same bytes, so the call
/// costs about the time of the slowest digest. The function allocates nothing for the file and
/// opens no file or database: the caller hands it the bytes (D-1046).
///
/// # Examples
///
/// ```
/// use pacha_loops::digests::digest_media;
///
/// let digests = digest_media(b"abc");
///
/// // The published MD5 of "abc" starts with 0x90, 0x01, 0x50 and 0x98 (RFC 1321).
/// assert_eq!(digests.md5[..4], [0x90, 0x01, 0x50, 0x98]);
/// ```
#[must_use]
pub fn digest_media(content: &[u8]) -> MediaDigests {
    let ((sha256, sha1), (md5, quick_xor_hash)) = rayon::join(
        || {
            rayon::join(
                || fingerprint_media(content),
                || Sha1::digest(content).into(),
            )
        },
        || rayon::join(|| Md5::digest(content).into(), || quick_xor_hash(content)),
    );
    MediaDigests {
        sha256,
        sha1,
        md5,
        quick_xor_hash,
    }
}

/// Compute the SHA-256 of one media file's bytes, the medium's fingerprint (D-584).
///
/// The import checks the local copy of each file by its fingerprint alone, and the other three
/// digests would cost it three times the work. [`digest_media`] takes its SHA-256 from this
/// function, so the fingerprint has one rule (D-1046).
///
/// # Examples
///
/// ```
/// use pacha_loops::digests::fingerprint_media;
///
/// // FIPS 180-4 publishes the SHA-256 of "abc", which starts with 0xba, 0x78, 0x16 and 0xbf.
/// assert_eq!(fingerprint_media(b"abc")[..4], [0xba, 0x78, 0x16, 0xbf]);
/// ```
#[must_use]
pub fn fingerprint_media(content: &[u8]) -> [u8; 32] {
    Sha256::digest(content).into()
}

/// Compute the QuickXorHash of a file's bytes, the hash that OneDrive reports (D-584).
///
/// OneDrive's definition writes each byte of the file into a circular vector of 160 bits: the
/// first byte starts at bit 0, and each next byte starts 11 bits after the previous one, wrapped
/// at 160. A byte that reaches the end of the vector continues at its start, and every write
/// combines with what is there by exclusive or. The digest is the vector's bytes, lowest bit
/// first, with the file's length as a 64-bit little-endian number combined into the last 8
/// bytes.
fn quick_xor_hash(content: &[u8]) -> [u8; QUICK_XOR_WIDTH_BYTES] {
    // Each byte moves 11 bits, so 160 bytes make 11 whole turns of the 160-bit vector, and
    // byte i + 160 lands where byte i does, for any shift. Bytes that share a position within
    // their row of 160 therefore land on the same bits, and the exclusive or is associative
    // and commutative, so each position first folds its bytes together. The 160 folds replace
    // one write per byte, which keeps the digest as fast as reading the file.
    let mut folded = [0_u8; QUICK_XOR_WIDTH_BITS];
    for row in content.chunks(QUICK_XOR_WIDTH_BITS) {
        for (cell, byte) in folded.iter_mut().zip(row) {
            *cell ^= byte;
        }
    }

    let mut digest = [0_u8; QUICK_XOR_WIDTH_BYTES];
    for (position, byte) in folded.iter().enumerate() {
        let start = position * QUICK_XOR_SHIFT_BITS % QUICK_XOR_WIDTH_BITS;
        // A byte moved to a start inside a digest byte covers two digest bytes: the low half
        // stays, and the high half goes to the next byte, wrapped to the first after the last.
        let [low, high] = (u16::from(*byte) << (start % 8)).to_le_bytes();
        let index = start / 8;
        digest[index] ^= low;
        digest[(index + 1) % QUICK_XOR_WIDTH_BYTES] ^= high;
    }

    // OneDrive combines the length into the digest's last bytes, so two files that differ only
    // in trailing zero bytes still differ.
    let length = (content.len() as u64).to_le_bytes();
    let length_start = QUICK_XOR_WIDTH_BYTES - QUICK_XOR_LENGTH_BYTES;
    for (cell, byte) in digest[length_start..].iter_mut().zip(length) {
        *cell ^= byte;
    }
    digest
}

#[cfg(test)]
mod tests {
    use md5::Md5;
    use proptest::prelude::*;
    use sha1::Sha1;
    use sha2::{Digest, Sha256};

    use super::{MediaDigests, digest_media, fingerprint_media, quick_xor_hash};

    /// Read a digest written in hexadecimal.
    fn hex<const N: usize>(text: &str) -> [u8; N] {
        let mut bytes = [0_u8; N];
        assert_eq!(text.len(), 2 * N, "{text} has the wrong length");
        for (byte, pair) in bytes.iter_mut().zip(text.as_bytes().chunks(2)) {
            let pair = std::str::from_utf8(pair).expect("hexadecimal text is ASCII");
            *byte = u8::from_str_radix(pair, 16).expect("the text is hexadecimal");
        }
        bytes
    }

    /// The invented file of the rclone vectors: byte `i` is `(7 * i + 3) mod 256`.
    fn patterned(length: usize) -> Vec<u8> {
        (0..length)
            .map(|i| u8::try_from((i * 7 + 3) % 256).expect("a remainder of 256 fits a byte"))
            .collect()
    }

    /// OneDrive's definition, written bit by bit so that it shares no code with the folded loop.
    fn reference_quick_xor_hash(content: &[u8]) -> [u8; 20] {
        let mut bits = [false; 160];
        for (index, byte) in content.iter().enumerate() {
            for bit in 0..8 {
                if (byte >> bit) & 1 == 1 {
                    bits[(index * 11 + bit) % 160] ^= true;
                }
            }
        }
        let mut digest = [0_u8; 20];
        for (position, bit) in bits.iter().enumerate() {
            digest[position / 8] |= u8::from(*bit) << (position % 8);
        }
        for (cell, byte) in digest[12..]
            .iter_mut()
            .zip((content.len() as u64).to_le_bytes())
        {
            *cell ^= byte;
        }
        digest
    }

    #[test]
    fn the_digests_of_no_bytes_are_the_published_ones() {
        let digests = digest_media(b"");

        assert_eq!(
            digests,
            MediaDigests {
                // FIPS 180-4, RFC 3174 and RFC 1321 give the digests of the empty message.
                sha256: hex("e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"),
                sha1: hex("da39a3ee5e6b4b0d3255bfef95601890afd80709"),
                md5: hex("d41d8cd98f00b204e9800998ecf8427e"),
                // No byte and a length of zero leave the vector empty.
                quick_xor_hash: [0; 20],
            }
        );
    }

    #[test]
    fn the_digests_of_abc_are_the_published_ones() {
        let digests = digest_media(b"abc");

        assert_eq!(
            digests,
            MediaDigests {
                sha256: hex("ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"),
                sha1: hex("a9993e364706816aba3e25717850c26c9cd0d89d"),
                md5: hex("900150983cd24fb0d6963f7d28e17f72"),
                // «a» fills byte 0, «b» starts at bit 11 and «c» at bit 22, and the length 3
                // sits at byte 12. rclone's `hashsum quickxor` prints the same digest.
                quick_xor_hash: hex("6110c31800000000000000000300000000000000"),
            }
        );
    }

    #[test]
    fn the_fingerprint_alone_of_no_bytes_and_of_abc_is_the_published_sha256() {
        // FIPS 180-4 publishes both digests.
        assert_eq!(
            fingerprint_media(b""),
            hex("e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855")
        );
        assert_eq!(
            fingerprint_media(b"abc"),
            hex("ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")
        );
    }

    #[test]
    fn the_quick_xor_hash_matches_what_rclone_prints_for_each_length_around_the_row() {
        // Each digest comes from `rclone hashsum quickxor` on a file of the patterned bytes.
        // The lengths 159, 160 and 161 sit at the end of the 160-byte row, where the write
        // position wraps, and 1,000 spans six rows.
        let cases = [
            (1, "0300000000000000000000000100000000000000"),
            (2, "0350000000000000000000000200000000000000"),
            (159, "ee08bb4a84d9311c7981f74e33bb219ff90743a1"),
            (160, "ee08bb4a84d9311c7981f74e0cbb219ff907c3aa"),
            (161, "8d08bb4a84d9311c7981f74e0dbb219ff907c3aa"),
            (320, "5036b3f98495ad0c3e6211ebc38c6c44fa64271b"),
            (1000, "7600fc8f49fcb0cd1a3c4e42509f2daa68a55ff1"),
        ];

        for (length, expected) in cases {
            assert_eq!(
                quick_xor_hash(&patterned(length)),
                hex::<20>(expected),
                "a file of {length} bytes"
            );
        }
    }

    #[test]
    fn the_digests_of_a_large_file_keep_each_digest_in_its_own_field() {
        let content = patterned(3 * 1024 * 1024 + 5);

        let digests = digest_media(&content);

        assert_eq!(digests.sha256, <[u8; 32]>::from(Sha256::digest(&content)));
        assert_eq!(digests.sha1, <[u8; 20]>::from(Sha1::digest(&content)));
        assert_eq!(digests.md5, <[u8; 16]>::from(Md5::digest(&content)));
        assert_eq!(digests.quick_xor_hash, quick_xor_hash(&content));
    }

    #[test]
    fn the_core_s_threads_digest_different_files_at_once_without_mixing_them() {
        // Python's thread pool calls the loop from several threads while the interpreter
        // lock is released, so rayon's one pool serves every caller at once.
        let files: Vec<Vec<u8>> = (0..8).map(|n| patterned(1000 * (n + 1) + n)).collect();
        let alone: Vec<MediaDigests> = files.iter().map(|file| digest_media(file)).collect();

        let together: Vec<MediaDigests> = std::thread::scope(|scope| {
            let handles: Vec<_> = files
                .iter()
                .map(|file| scope.spawn(|| digest_media(file)))
                .collect();
            handles
                .into_iter()
                .map(|handle| handle.join().expect("a digest thread never panics"))
                .collect()
        });

        assert_eq!(together, alone);
    }

    proptest! {
        #[test]
        fn the_three_standard_digests_equal_the_reference_crates_fed_in_pieces(
            content in prop::collection::vec(any::<u8>(), 0..2048),
            piece in 1_usize..64,
        ) {
            // The reference crates read the file piece by piece, a path that differs from
            // the one-shot call of the loop, so a result that depends on the chunking fails.
            let mut sha256 = Sha256::new();
            let mut sha1 = Sha1::new();
            let mut md5 = Md5::new();
            for part in content.chunks(piece) {
                sha256.update(part);
                sha1.update(part);
                md5.update(part);
            }

            let digests = digest_media(&content);

            prop_assert_eq!(digests.sha256, <[u8; 32]>::from(sha256.finalize()));
            prop_assert_eq!(digests.sha1, <[u8; 20]>::from(sha1.finalize()));
            prop_assert_eq!(digests.md5, <[u8; 16]>::from(md5.finalize()));
        }

        #[test]
        fn the_fingerprint_alone_equals_the_sha256_of_the_four_digests(
            content in prop::collection::vec(any::<u8>(), 0..2048),
        ) {
            // The copy's check compares this fingerprint with the one that the reading of the
            // card took from the four digests, so the two must never differ.
            prop_assert_eq!(fingerprint_media(&content), digest_media(&content).sha256);
        }

        #[test]
        fn the_quick_xor_hash_equals_the_definition_written_bit_by_bit(
            content in prop::collection::vec(any::<u8>(), 0..2048),
        ) {
            prop_assert_eq!(
                digest_media(&content).quick_xor_hash,
                reference_quick_xor_hash(&content)
            );
        }

        #[test]
        fn flipping_one_bit_of_the_file_changes_the_quick_xor_hash(
            content in prop::collection::vec(any::<u8>(), 1..2048),
            place in any::<prop::sample::Index>(),
            bit in 0_u32..8,
        ) {
            let mut changed = content.clone();
            changed[place.index(content.len())] ^= 1 << bit;

            prop_assert_ne!(quick_xor_hash(&content), quick_xor_hash(&changed));
        }

        #[test]
        fn a_trailing_zero_byte_changes_the_quick_xor_hash(
            content in prop::collection::vec(any::<u8>(), 0..2048),
        ) {
            let mut longer = content.clone();
            longer.push(0);

            prop_assert_ne!(quick_xor_hash(&content), quick_xor_hash(&longer));
        }
    }
}
