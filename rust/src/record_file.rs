//! The check of a record file, which Synchronisation and membership runs on every file that
//! arrives (D-1046).
//!
//! A record file is JSON Lines: a signed first line that describes the file, one line per
//! record, and a last line with the Ed25519 signature and two time stamps (D-581). The check
//! confirms the signature against the key of the computer that wrote the file and returns
//! each record's fingerprint, the SHA-256 of its line as written, without the line end
//! (D-1092). The check hashes the bytes it reads and never serialises a record again, so every
//! computer computes the same fingerprint.

use std::error::Error;
use std::fmt;

use crate::NotImplemented;

/// The length of an Ed25519 public key, in bytes.
pub const PUBLIC_KEY_LENGTH: usize = 32;

/// The length of a SHA-256 fingerprint, in bytes.
pub const FINGERPRINT_LENGTH: usize = 32;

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

/// The fingerprint of one record: the SHA-256 of its line as written in the record file
/// (D-1092).
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Fingerprint(pub [u8; FINGERPRINT_LENGTH]);

/// Check one record file and return the fingerprint of each of its records, in file order.
///
/// # Errors
///
/// Returns [`NotImplemented`] until the task of Synchronisation and membership writes the
/// check.
pub fn check_record_file(
    content: &[u8],
    public_key: &PublicKey,
) -> Result<Vec<Fingerprint>, NotImplemented> {
    // The scaffold fixes the signature only; the module's own task writes the check.
    let _ = (content, public_key);
    Err(NotImplemented {
        loop_name: "the record-file check",
    })
}

#[cfg(test)]
mod tests {
    use proptest::prelude::*;

    use super::{KeyLengthError, PUBLIC_KEY_LENGTH, PublicKey, check_record_file};
    use crate::NotImplemented;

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
    fn the_refusal_names_the_length_found() {
        let refusal = KeyLengthError { found: 31 };

        assert_eq!(
            refusal.to_string(),
            "an Ed25519 public key holds 32 bytes, not 31"
        );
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
        fn the_check_has_no_body_yet(
            content in prop::collection::vec(any::<u8>(), 0..512),
            key in any::<[u8; PUBLIC_KEY_LENGTH]>(),
        ) {
            let key = PublicKey::try_from(key.as_slice()).expect("32 bytes make a key");

            prop_assert_eq!(
                check_record_file(&content, &key),
                Err(NotImplemented { loop_name: "the record-file check" })
            );
        }
    }
}
